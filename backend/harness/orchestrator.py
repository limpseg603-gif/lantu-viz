"""澜图 · 编排器

两条执行路径，同一套事件契约：

**自主路径（有模型时）**
    意图解析 → 模型自己选工具 → 执行 → 结果回灌 → 再选 … → 结论
    模型决定查什么、查几步、何时停，编排器只负责边界：
    调用次数 ≤ AGENT_MAX_TOOL_CALLS、墙钟 ≤ AGENT_BUDGET_SECONDS、
    写操作一律拦下等人工确认。

**规则路径（无模型时）**
    意图解析 → 固定计划 → 逐步执行 → 结论
    离线可跑，行为可复现，断网也能完整演示。

事件流（前端按 type 渲染）：
    intent_parsed → plan_created → decision → step_started → step_completed …
    → approval_required（需要授权时中止）→ answer → execution_completed
"""
from __future__ import annotations

import json
import time
from typing import Any, Iterator

from backend.config import AGENT_BUDGET_SECONDS, AGENT_MAX_TOOL_CALLS, short_province
from backend.dataset import load_latest
from backend.harness import decide
from backend.harness.contracts import ExecutionReport, Intent, PlanStep, new_id
from backend.harness.intent_parser import parse as parse_rule
from backend.harness.planner import build_plan
from backend.harness.skill_registry import skill_registry

AGENT_SYSTEM = """你是「澜图」水质分析智能体，负责把一句中文问句变成可追溯的分析链。

工作方式：
1. 先调用工具取得数据，不要凭常识推断水质状况；
2. 一次只调必要的工具，拿到结果后再决定下一步是否还需要别的维度；
3. 已有足够证据时，不再调用工具，直接输出一段不超过 60 字的中文「分析思路」，
   只说明你依据了哪几个维度，**不要复述任何数字、不要做大小比较**——
   数字与比较一律由结论环节按事实生成，你不要代劳；
4. 数字只能引用工具返回的结果，不得自行推算或补充；
5. 如果问句要求同步最新数据，同步工具会在人工确认后执行，你无需重复请求。

可用数据范围：{scope}

可用工具见 tools 定义。回答对象是中国地表水自动监测断面。"""


class Orchestrator:
    def __init__(self) -> None:
        self.registry = skill_registry
        self.tools = self.registry.to_agent_tools()

    # ══════════════════════════════════════════════════
    # 主流程
    # ══════════════════════════════════════════════════
    def run_stream(self, message: str, history: list[dict] | None = None) -> Iterator[dict]:
        report = ExecutionReport()
        ctx: dict[str, Any] = {"facts": {}, "message": message}

        # 权限标记只由规则判定：模型无权给自己签发写权限
        rule_intent = parse_rule(message, history)
        explicit_sync = bool(rule_intent.slots.get("explicit_sync"))
        ctx["explicit_sync"] = explicit_sync

        intent = self._parse(message, history, rule_intent, explicit_sync)
        yield {"type": "intent_parsed", "data": intent.to_dict()}

        if intent.name == "clarify":
            yield {
                "type": "answer",
                "text": ("我没能判断你想分析什么。可以这样说："
                         "「各省优良率对比」「浙江和江苏差多少」「氨氮和总磷是否同源」"
                         "「哪几个断面异常」「最近在变好吗」。"),
                "charts": [],
            }
            yield {"type": "execution_completed", "data": report.to_dict()}
            return

        try:
            ctx["df"] = load_latest()
        except FileNotFoundError as exc:
            yield {"type": "step_failed", "step": {"id": "load", "skill": "data.load"},
                   "error": str(exc)}
            yield {"type": "execution_completed", "data": report.to_dict()}
            return

        if decide.available():
            yield from self._run_agent(message, ctx, intent, report)
        else:
            yield from self._run_rule(message, ctx, intent, report)

    # ══════════════════════════════════════════════════
    # 意图：模型优先，规则兜底
    # ══════════════════════════════════════════════════
    def _parse(self, message: str, history, rule_intent: Intent,
               explicit_sync: bool) -> Intent:
        if not decide.available():
            return rule_intent
        try:
            out = decide.parse_intent(message, history)
        except decide.LLMError:
            # 模型不可用时必须仍然能跑：退回规则解析
            return rule_intent

        name = out["intent"]
        slots = dict(out.get("slots") or {})
        # 模型说「要同步」但规则没识别出同步要求 → 降级为普通分析，不给写权限
        if name == "sync_analysis" and not explicit_sync:
            name = self._downgrade_sync(rule_intent.name)
        slots["explicit_sync"] = explicit_sync
        return Intent(
            name=name,
            summary=out["summary"] or rule_intent.summary,
            confidence=out["confidence"],
            slots=slots,
            parser="llm",
        )

    @staticmethod
    def _downgrade_sync(fallback: str) -> str:
        return fallback if fallback not in ("clarify", "sync_analysis") else "overview"

    # ══════════════════════════════════════════════════
    # 自主路径
    # ══════════════════════════════════════════════════
    def _run_agent(self, message: str, ctx: dict, intent: Intent,
                   report: ExecutionReport) -> Iterator[dict]:
        yield {
            "type": "plan_created",
            "data": {
                "intent": intent.name,
                "mode": "dynamic",
                "steps": [],
                "note": f"由模型逐步决定，最多 {AGENT_MAX_TOOL_CALLS} 次工具调用",
            },
        }

        messages = [
            {"role": "system", "content": AGENT_SYSTEM.format(scope=self._scope(ctx["df"]))},
            {"role": "user", "content": message},
        ]

        started = time.time()
        calls = 0
        reason = ""
        nudged = False

        while calls < AGENT_MAX_TOOL_CALLS and time.time() - started < AGENT_BUDGET_SECONDS:
            try:
                msg = decide.decide(messages, self.tools)
            except decide.LLMError as exc:
                yield {"type": "step_failed",
                       "step": {"id": new_id("dec"), "skill": "llm.decide"},
                       "error": f"模型决策失败，改用已有事实出结论：{exc}"}
                break

            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                content = (msg.get("content") or "").strip()
                if not ctx["facts"] and not nudged:
                    # 模型想直接作答却没取数：提醒一次，仍不给它编数字的机会
                    nudged = True
                    messages.append({"role": "assistant", "content": content or "(空)"})
                    messages.append({"role": "user",
                                     "content": "请先调用工具取得实际数据，再给出结论。"})
                    continue
                reason = content
                break

            messages.append({"role": "assistant", "content": msg.get("content") or "",
                             "tool_calls": tool_calls})

            stop = False
            for call in tool_calls:
                fn = call.get("function") or {}
                tool_name = fn.get("name") or ""
                raw_args = fn.get("arguments") or "{}"
                skill_id = self.registry.resolve_tool_name(tool_name)

                if skill_id is None:
                    messages.append({"role": "tool", "tool_call_id": call.get("id"),
                                     "content": json.dumps(
                                         {"error": f"未注册的工具 {tool_name}"},
                                         ensure_ascii=False)})
                    continue

                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except ValueError:
                    args = {}

                skill = self.registry.get(skill_id)
                step = PlanStep(id=new_id("step"), skill=skill_id,
                                description=skill.name, args=args)

                # 审批门：模型无权放行写操作
                if skill.requires_approval and not ctx.get("explicit_sync"):
                    yield {"type": "step_started", "step": step.to_dict()}
                    yield {"type": "decision",
                           "data": {"skill": skill_id, "reason": "模型请求同步最新数据",
                                    "verified": True, "blocked": "approval"}}
                    yield {
                        "type": "approval_required",
                        "data": {
                            "step_id": step.id, "skill": skill_id,
                            "question": (f"「{skill.name}」会写入本地数据文件。"
                                         f"如果你确认，请回复「同步最新快照」；否则跳过这一步。"),
                        },
                    }
                    yield {"type": "answer",
                           "text": "同步属于写入动作，我先停在这里等你确认。其余分析可以直接问。",
                           "charts": []}
                    yield {"type": "execution_completed", "data": report.to_dict()}
                    return

                calls += 1
                yield {"type": "decision",
                       "data": {"skill": skill_id, "reason": self._why(skill_id, args),
                                "verified": True, "step": calls}}
                yield {"type": "step_started", "step": step.to_dict()}
                tick = time.time()

                try:
                    result = skill.handler(ctx, **args)
                except Exception as exc:  # noqa: BLE001 - 单步失败不拖垮整轮
                    report.steps_failed += 1
                    yield {"type": "step_failed",
                           "step": {**step.to_dict(), "id": step.id},
                           "error": f"{type(exc).__name__}: {exc}"}
                    messages.append({"role": "tool", "tool_call_id": call.get("id"),
                                     "content": json.dumps({"error": str(exc)},
                                                           ensure_ascii=False)})
                    continue

                report.steps_ok += 1
                self._absorb(ctx, result)
                yield {"type": "step_completed",
                       "step": {**step.to_dict(), "id": step.id},
                       "result": result.to_dict(),
                       "elapsed_ms": int((time.time() - tick) * 1000)}

                messages.append({"role": "tool", "tool_call_id": call.get("id"),
                                 "content": json.dumps({"summary": result.summary,
                                                        "facts": result.facts},
                                                       ensure_ascii=False, default=str)})

                if calls >= AGENT_MAX_TOOL_CALLS:
                    stop = True
                    break
            if stop:
                break

        # 模型自己写的那段思路：只有数字都能在事实里找到出处才展示。
        # 实测它会把结论重写一遍（还带 ** 标记与数字），与下方结论重复且容易走形，
        # 因此带数字或过长的思路一律替换成一句状态说明。
        if reason:
            clean = reason.replace("**", "").replace("##", "").strip()
            missing = decide.ungrounded_numbers(clean, ctx["facts"])
            if missing or len(clean) > 90 or any(ch.isdigit() for ch in clean):
                clean = "已取得足够事实，转入结论生成"
                missing = []
            yield {"type": "decision",
                   "data": {"skill": "finish", "reason": clean,
                            "verified": not missing,
                            "ungrounded": missing[:5]}}

        yield from self._conclude(ctx, report)

    # ══════════════════════════════════════════════════
    # 规则路径
    # ══════════════════════════════════════════════════
    def _run_rule(self, message: str, ctx: dict, intent: Intent,
                  report: ExecutionReport) -> Iterator[dict]:
        plan = build_plan(intent, message, ctx["df"])
        yield {"type": "plan_created", "data": {**plan.to_dict(), "mode": "rule"}}

        for step in plan.steps:
            skill = self.registry.get(step.skill)

            if skill.requires_approval and not ctx.get("explicit_sync"):
                yield {"type": "step_started", "step": step.to_dict()}
                yield {
                    "type": "approval_required",
                    "data": {
                        "step_id": step.id, "skill": step.skill,
                        "question": (f"「{step.description}」会写入本地数据文件。"
                                     f"如果你确认，请回复「同步最新快照」；否则跳过这一步。"),
                    },
                }
                yield {"type": "answer",
                       "text": "同步属于写入动作，我先停在这里等你确认。其余分析可以直接问。",
                       "charts": []}
                yield {"type": "execution_completed", "data": report.to_dict()}
                return

            yield {"type": "step_started", "step": step.to_dict()}
            tick = time.time()

            if skill.handler is None:
                report.steps_failed += 1
                yield {"type": "step_failed", "step": {**step.to_dict(), "id": step.id},
                       "error": f"技能 {step.skill} 未挂载实现"}
                continue

            try:
                result = skill.handler(ctx, **step.args)
            except Exception as exc:  # noqa: BLE001
                report.steps_failed += 1
                yield {"type": "step_failed",
                       "step": {**step.to_dict(), "id": step.id},
                       "error": f"{type(exc).__name__}: {exc}"}
                continue

            report.steps_ok += 1
            self._absorb(ctx, result)
            yield {
                "type": "step_completed",
                "step": {**step.to_dict(), "id": step.id},
                "result": result.to_dict(),
                "elapsed_ms": int((time.time() - tick) * 1000),
            }

            if step.skill == "insight.summarize":
                yield {"type": "answer", "text": result.facts.get("answer", ""),
                       "charts": result.facts.get("charts") or self._collect_charts(ctx)}

        yield {"type": "execution_completed", "data": report.to_dict()}

    # ══════════════════════════════════════════════════
    # 公共
    # ══════════════════════════════════════════════════
    def _conclude(self, ctx: dict, report: ExecutionReport) -> Iterator[dict]:
        if not ctx["facts"]:
            yield {"type": "answer", "text": "这轮没有取得可用数据，换个问法再试。", "charts": []}
            yield {"type": "execution_completed", "data": report.to_dict()}
            return

        skill = self.registry.get("insight.summarize")
        meta = {"id": "conclude", "skill": "insight.summarize",
                "description": "把已取得的事实组织成结论"}
        yield {"type": "step_started", "step": meta}
        tick = time.time()
        try:
            result = skill.handler(ctx)
            report.steps_ok += 1
            yield {"type": "step_completed", "step": meta, "result": result.to_dict(),
                   "elapsed_ms": int((time.time() - tick) * 1000)}
            yield {"type": "answer", "text": result.facts.get("answer", ""),
                   "charts": self._collect_charts(ctx)}
        except Exception as exc:  # noqa: BLE001
            report.steps_failed += 1
            yield {"type": "step_failed", "step": meta,
                   "error": f"{type(exc).__name__}: {exc}"}

        yield {"type": "execution_completed", "data": report.to_dict()}

    @staticmethod
    def _absorb(ctx: dict, result) -> None:
        """把一步产出并入累积事实；图单独去重收集。"""
        bucket = ctx["facts"].setdefault("charts", [])
        for c in result.charts or []:
            if all(c["url"] != x["url"] for x in bucket):
                bucket.append(c)
        ctx["facts"].update({k: v for k, v in (result.facts or {}).items()
                             if k != "charts"})

    @staticmethod
    def _collect_charts(ctx: dict) -> list[dict]:
        seen, out = set(), []
        for item in ctx.get("facts", {}).get("charts", []):
            if item["url"] not in seen:
                seen.add(item["url"])
                out.append(item)
        return out

    @staticmethod
    def _scope(df) -> str:
        provs = "、".join(short_province(p) for p in sorted(df["province"].dropna().unique()))
        basins = "、".join(sorted(df["basin"].dropna().unique()))
        stamp = df["fetched_at"].max() if "fetched_at" in df.columns else "—"
        return (f"{len(df)} 个断面，抓取于 {stamp}；"
                f"省级行政区：{provs}；流域：{basins}")

    @staticmethod
    def _why(skill_id: str, args: dict) -> str:
        """把参数翻成一句人话，作为这一步的决策理由。"""
        from backend.harness.handlers import METRIC_LABEL

        label = METRIC_LABEL.get(args.get("metric") or "", args.get("metric") or "")
        table = {
            "data.overview": "先取全国总体的类别构成与优良率",
            "data.province_rank": "按省级行政区排序，定位最好与最差",
            "data.basin_stats": "按流域汇总，看水系间差异",
            "data.station_extreme": f"按{label or '指定指标'}检索极值断面",
            "data.compare": f"{args.get('a', 'A')} 与 {args.get('b', 'B')} 直接对照",
            "data.cross_corr": "算指标间相关性，判断是否同源",
            "data.anomaly": "用稳健 z 分数找离群断面",
            "data.trend": "比较历次快照，判断走向",
            "viz.flint": "让 Flint 推荐图表规格",
            "viz.static_chart": "取用已生成的图表作为证据",
            "data.sync_snapshot": "同步平台最新快照",
        }
        return table.get(skill_id, skill_id)

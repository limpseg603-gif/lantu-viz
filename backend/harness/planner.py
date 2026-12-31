"""澜图 · 计划生成

把意图展开成有序步骤，每步绑定一个已注册技能。
计划是纯数据，不含执行逻辑，便于前端先展示"打算怎么做"再开始做。

这份规划只在无模型时使用（离线兜底）；有模型时由编排器走自主工具调用循环。
"""
from __future__ import annotations

from backend.harness.contracts import ExecutionPlan, Intent, PlanStep, new_id
from backend.harness.entities import (
    normalize_metric, parse_top, resolve_basin, resolve_province,
)
from backend.harness.intent_parser import extract_top
from backend.harness.skill_registry import skill_registry


def _step(skill: str, description: str, **args) -> PlanStep:
    return PlanStep(id=new_id("step"), skill=skill, description=description, args=args)


def build_plan(intent: Intent, message: str = "", df=None) -> ExecutionPlan:
    name = intent.name
    slots = intent.slots or {}
    columns = list(df.columns) if df is not None else []

    metric = (normalize_metric(slots.get("metric"), columns)
              or normalize_metric(str(slots.get("metric") or ""), columns)
              or "ammonia_n")
    steps: list[PlanStep] = []

    if name == "sync_analysis":
        steps = [
            _step("data.sync_snapshot", "同步国家水质监管平台的最新快照"),
            _step("data.overview", "统计全国断面的类别构成与优良率"),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "province_analysis":
        steps = [
            _step("data.province_rank", "计算各省级行政区的优良率并排序"),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "basin_analysis":
        steps = [
            _step("data.basin_stats", "统计各流域的断面数与类别构成"),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "station_analysis":
        steps = [
            _step("data.station_extreme", f"检索{metric}浓度最高的断面",
                  metric=metric, top=parse_top(message, extract_top(message))),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "compare":
        pair = _resolve_pair(message, df)
        steps = [
            _step("data.compare", f"对照 {pair['a']} 与 {pair['b']} 的优良率与类别构成",
                  dimension=pair["dimension"], a=pair["a"], b=pair["b"], metric=metric),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "correlation":
        steps = [
            _step("data.cross_corr", "计算指标间 Spearman 相关系数，找强相关指标对"),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "anomaly":
        steps = [
            _step("data.anomaly", "用中位数与 MAD 的稳健 z 分数检测离群断面",
                  top=parse_top(message, 8)),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "trend":
        steps = [
            _step("data.trend", "比较历次快照的优良率与指标中位数", metric=metric),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "chart_request":
        steps = [
            _step("data.overview", "先取得基础统计作为绘图输入"),
            _step("viz.flint", "交由 Flint 推理合适的图表规格", query=message),
            _step("insight.summarize", "汇总为结论"),
        ]

    elif name == "overview":
        steps = [
            _step("data.overview", "统计全国断面的类别构成与优良率"),
            _step("viz.flint", "让 Flint 按问句推荐一张图", query=message),
            _step("insight.summarize", "汇总为结论"),
        ]

    else:  # clarify
        steps = [_step("system.clarify", "请对方补充要分析的对象")]

    # 校验：计划里不能出现未注册技能
    for s in steps:
        if skill_registry.get(s.skill) is None:
            raise ValueError(f"计划引用了未注册技能 {s.skill}")

    return ExecutionPlan(intent=intent, steps=steps)


def _resolve_pair(message: str, df) -> dict:
    """从问句里取出待对照的两个对象；取不到就给出明确占位，让 compare 报错而非静默。"""
    provinces = sorted(df["province"].dropna().unique().tolist()) if df is not None else []
    basins = sorted(df["basin"].dropna().unique().tolist()) if df is not None else []

    from backend.config import PROVINCE_SHORT
    from backend.harness.entities import resolve_all_provinces

    if df is None:
        provinces = list(PROVINCE_SHORT)

    found = resolve_all_provinces(message, provinces)
    if len(found) >= 2:
        return {"dimension": "province", "a": found[0], "b": found[1]}

    b_names = [b for b in basins if b.replace("流域", "") in message or b in message]
    if len(b_names) >= 2:
        return {"dimension": "basin", "a": b_names[0], "b": b_names[1]}

    # 只找到一个或一个都没有：仍走 compare，由处理器明确回复「对不上」
    a = found[0] if found else resolve_province(message, provinces or []) or ""
    return {"dimension": "province", "a": a or "", "b": ""}


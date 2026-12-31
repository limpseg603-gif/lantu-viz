"""澜图 · 模型决策层

把 DeepSeek 用在三处需要「判断」的地方：

1. `parse_intent`  自然语言 → 意图与槽位（规则解析兜不住的说法）
2. `decide`        工具调用循环里的下一步动作（查什么、查几步、何时停）
3. 结论文案       见 llm.py，只允许复述事实清单里的数字

设计约束（这些都是可断言的）：
- `temperature=0`，同一问句两次解析结果必须一致；
- 任何失败都抛 `LLMError`，由调用方回退规则链，不允许静默降级；
- 推理模型（deepseek-flash 等）会先花 reasoning_tokens，正文可能为空，
  此时自动放大 max_tokens 重试一次，避免「配了模型却一直是模板答案」。
"""
from __future__ import annotations

import json
import re
from typing import Any

import requests

from backend.config import (
    LLM_API_KEY, LLM_BASE_URL, LLM_MAX_TOKENS, LLM_MODEL, LLM_TIMEOUT,
)


class LLMError(RuntimeError):
    """模型不可用或输出不可解析。调用方据此回退规则链。"""


def available() -> bool:
    return bool(LLM_API_KEY)


# ── 底层调用 ──────────────────────────────────────────
def _post(payload: dict, timeout: int | None = None) -> dict:
    if not available():
        raise LLMError("未配置 DEEPSEEK_API_KEY")
    try:
        resp = requests.post(
            f"{LLM_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {LLM_API_KEY}",
                     "Content-Type": "application/json"},
            json=payload, timeout=timeout or LLM_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise LLMError(f"请求失败：{type(exc).__name__}") from exc

    if resp.status_code != 200:
        raise LLMError(f"HTTP {resp.status_code}: {resp.text[:160]}")

    try:
        return resp.json()
    except ValueError as exc:
        raise LLMError("响应不是合法 JSON") from exc


def _message(payload: dict, timeout: int | None = None) -> dict:
    """取 message，并在「推理吃满预算导致正文为空」时放大预算重试一次。"""
    data = _post(payload, timeout)
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = (msg.get("content") or "").strip()
    usage = data.get("usage") or {}
    reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0

    if not content and not msg.get("tool_calls") and reasoning > 0:
        budget = min(int(payload.get("max_tokens", LLM_MAX_TOKENS)) * 3, 4000)
        retry = {**payload, "max_tokens": budget}
        data = _post(retry, timeout)
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        content = (msg.get("content") or "").strip()

    msg["content"] = content
    return msg


def chat_json(system: str, user: str, max_tokens: int = 400) -> dict:
    """强制 JSON 输出的单轮调用。"""
    payload = {
        "model": LLM_MODEL,
        "temperature": 0,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
    }
    msg = _message(payload, timeout=min(LLM_TIMEOUT, 45))
    text = msg.get("content") or ""
    try:
        return json.loads(text)
    except ValueError:
        # 模型偶尔会包一层 ```json，剥掉再试一次
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
        try:
            return json.loads(cleaned)
        except ValueError as exc:
            raise LLMError(f"JSON 解析失败：{text[:120]}") from exc


def decide(messages: list[dict], tools: list[dict]) -> dict:
    """工具调用循环的一步：返回 {"content": str, "tool_calls": [...]}。"""
    payload = {
        "model": LLM_MODEL,
        "temperature": 0,
        "max_tokens": min(LLM_MAX_TOKENS, 800),
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
    }
    return _message(payload)


# ── 意图解析 ──────────────────────────────────────────
INTENTS = {
    "overview": "全国总体状况：断面数、优良率、类别构成",
    "province_analysis": "省级横向比较或排名",
    "basin_analysis": "流域横向比较或某条流域的状况",
    "station_analysis": "按某个指标检索断面极值（最高/最低/超标）",
    "compare": "两个省份或两条流域的直接对照",
    "correlation": "指标之间是否相关、为什么同涨同落",
    "anomaly": "找出明显异常的断面",
    "trend": "随时间在变好还是变坏",
    "chart_request": "要求出图或推荐图表，本身不是分析",
    "sync_analysis": "要求先同步最新数据再分析",
    "clarify": "问句信息不足，无法判断要做什么",
}

_INTENT_SYSTEM = """你是水质分析助手的意图解析器。只输出 JSON，不要解释。

输出格式：
{"intent": "<意图名>", "summary": "<15字以内中文概述>", "confidence": <0~1>,
 "slots": {"metric": <列名或 null>, "provinces": [<省名>], "basins": [<流域名>],
           "top": <整数或 null>, "dimension": "province"|"basin"|null}}

指标列名只能是：ammonia_n, total_p, total_n, codmn, dissolved_oxygen, ph,
turbidity, conductivity, water_temp, chlorophyll_a, algae_density。
意图名只能取以下之一：
""" + "\n".join(f"- {k}：{v}" for k, v in INTENTS.items()) + """

判定要点：
- 出现「为什么」「是否相关」「同源」→ correlation
- 出现「异常」「不对劲」「离群」→ anomaly
- 出现「变好」「变差」「趋势」「走势」→ trend
- 明确给出两个地区名要比较 → compare
- 只问一个地区「怎么样」→ 按 province_analysis 或 basin_analysis
- 要求「出图」「画」但同时问了具体对象，按对象对应的分析意图，不要落到 chart_request
"""


def parse_intent(message: str, history: list[dict] | None = None) -> dict:
    """返回 {"intent","summary","confidence","slots"}；不合规即抛 LLMError。"""
    ctx = ""
    if history:
        tail = history[-3:]
        ctx = "\n最近对话：\n" + "\n".join(
            f"- {h.get('role','user')}: {str(h.get('content',''))[:60]}" for h in tail
        )
    out = chat_json(_INTENT_SYSTEM, f"问题：{message}{ctx}", max_tokens=300)

    name = out.get("intent")
    if name not in INTENTS:
        raise LLMError(f"未知意图 {name!r}")
    slots = out.get("slots") or {}
    if not isinstance(slots, dict):
        slots = {}
    conf = out.get("confidence")
    try:
        conf = max(0.0, min(float(conf), 1.0))
    except (TypeError, ValueError):
        conf = 0.5

    return {
        "intent": name,
        "summary": str(out.get("summary") or "")[:40],
        "confidence": conf,
        "slots": slots,
    }


# ── 数字落地校验 ──────────────────────────────────────
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def ungrounded_numbers(text: str, facts: Any) -> list[str]:
    """找出文案里「事实清单中不存在」的数字。

    模型可以组织语言，但不能引入没算过的统计量。这条用来事后审计：
    返回空列表表示这句话里的每个数字都能在 facts 里找到出处。
    """
    if not text:
        return []
    haystack = json.dumps(facts, ensure_ascii=False, default=str)
    pool = set(_NUM.findall(haystack))
    # 同时接受四舍五入后的写法：facts 里 91.34 应当认可文案里的 91.3
    expanded = set(pool)
    for token in pool:
        try:
            val = float(token)
        except ValueError:
            continue
        for digits in (0, 1, 2, 3):
            expanded.add(f"{round(val, digits):.{digits}f}")
            expanded.add(str(int(round(val))))
    missing = []
    for token in _NUM.findall(text):
        if token in pool or token in expanded:
            continue
        try:
            if f"{float(token):g}" in expanded:
                continue
        except ValueError:
            pass
        missing.append(token)
    return missing

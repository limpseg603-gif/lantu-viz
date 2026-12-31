"""澜图 · 结论生成

分工是硬性的：
- **数字与比较**由 `template_answer` 按事实清单生成，代码写死口径，绝不交给模型；
- **判断语气**由模型给一句不含数字的定性结论，校验通过才拼在前面。

为什么不让模型直接写完整结论：实测它会把 91.3% 复述成 91.9%、把「优良率」叫成
「氨氮达标率」——数字都在事实里出现过，比对式校验拦不住这种张冠李戴。
把数字从模型手里拿走，这类错误在结构上就不可能发生。
"""
from __future__ import annotations

import json
import re

import requests

from backend.config import LLM_API_KEY, LLM_BASE_URL, LLM_MAX_TOKENS, LLM_MODEL

JUDGE_PROMPT = (
    "你是「澜图」水质分析助手。你会收到一份事实清单与用户问题。"
    "请只输出 JSON：{\"judgment\": \"<好|差|持平|不足>\", "
    "\"reason\": \"<不超过 30 字的定性判断，说明依据哪个维度>\"}"
    "硬性要求：reason 里不得出现任何阿拉伯数字、百分号、小数，也不得做大小比较或引用具体数值；"
    "reason 只描述整体水质方向与依据的维度，禁止点名具体指标（如氨氮、总磷、浊度），"
    "因为事实清单不一定给出该指标自身的升降；"
    "judgment 必须与事实一致——走势为上升填「好」，下降填「差」，基本持平填「持平」，"
    "快照不足两条填「不足」。不要输出 JSON 以外的任何内容。"
)

_NUMERIC = re.compile(r"\d")

# 每个维度对应的说法。事实里没有这个维度，判断句就不许提它，
# 否则会出现「仅单次快照，无法判断走势」这种自造理由（事实里根本没查走势）。
_DIM_WORDS = {
    "overview": ("总体", "全国", "类别构成", "断面数"),
    "compare": ("两地", "对照", "省级", "差距"),
    "corr": ("相关", "同源"),
    "anomaly": ("异常", "离群", "偏离"),
    "trend": ("走势", "趋势", "快照", "时间"),
}


def template_answer(question: str, facts: dict) -> str:
    """确定性结论：所有数字都在这里产生，口径固定。"""
    parts: list[str] = []

    ov = facts.get("overview")
    if ov:
        parts.append(
            f"全国 {ov['total']} 个自动监测断面的优良水体占比为 {ov['rate']}%，"
            f"其中Ⅴ类及劣Ⅴ类 {ov['bad']} 个。"
        )

    cmpr = facts.get("compare")
    if cmpr and not cmpr.get("error"):
        a, b = cmpr["a"], cmpr["b"]
        seg = (f"{a['short']} 优良率 {a['rate']}%（{a['n']} 个断面），"
               f"{b['short']} {b['rate']}%（{b['n']} 个断面），"
               f"相差 {abs(cmpr['delta_rate'])} 个百分点")
        d = cmpr.get("delta_metric")
        if d is not None:
            higher = a["short"] if d > 0 else b["short"]
            seg += f"；{cmpr['metric']}中位数 {higher} 更高（差 {abs(d):.3f} mg/L）"
        parts.append(seg + "。")

    corr = facts.get("corr")
    if corr and corr.get("pairs"):
        seg = (f"{corr['metrics']} 个指标中有 {corr['count']} 对超过 {corr['threshold']} 的强相关"
               if corr.get("count") else
               f"{corr['metrics']} 个指标之间没有超过 {corr['threshold']} 的强相关")
        fp = corr.get("focus_pairs") or []
        if fp:
            seg += "；其中 " + "、".join(f"{p['a']}与{p['b']} r={p['r']}" for p in fp[:2])
        top = corr.get("strongest") or corr["pairs"][0]
        if not fp or top not in fp:
            seg += f"；全表最强的是 {top['a']} 与 {top['b']}（r={top['r']}）"
        parts.append(seg + "。")

    an = facts.get("anomaly")
    if an and an.get("rows"):
        first = an["rows"][0]
        parts.append(f"跨 {an['metrics']} 个指标取最大偏离，有 {an['n_over_3_5']} 个断面 "
                     f"|z|>3.5；最突出的是 {first['station']}（{first['province']}，"
                     f"{first['metric']} z={first['z']}）。")

    tr = facts.get("trend")
    if tr and tr.get("points") and tr.get("delta_rate") is not None:
        p = tr["points"]
        parts.append(f"{tr['snapshots']} 份快照之间，优良率由 {p[0]['rate']}% 变为 "
                     f"{p[-1]['rate']}%（{tr['direction']} {abs(tr['delta_rate'])} 个百分点）。")

    ext = facts.get("extreme")
    if ext and ext.get("rows"):
        r = ext["rows"][0]
        parts.append(
            f"{ext['metric']}最高的是 {r['station']}（{r['province']}），"
            f"实测 {r['value']} mg/L，水质类别为 {r['wq_name']}。"
        )

    b = facts.get("basin")
    if b:
        parts.append(f"流域层面，{b['best'][0]} 最优（{b['best'][1]:.1f}%），"
                     f"{b['worst'][0]} 最弱（{b['worst'][1]:.1f}%）。")

    p = facts.get("province")
    if p:
        best = p["best"][0] if p["best"] else None
        worst = p["worst"][0] if p["worst"] else None
        if best and worst:
            parts.append(
                f"省级看，{best[0]} 优良率最高（{best[1]:.0f}%），"
                f"{worst[0]} 最低（{worst[1]:.0f}%）。"
            )

    f = facts.get("flint")
    if f:
        parts.append(f"已按 Flint 的推荐生成 {f['chart_type']}。")

    if not parts:
        return "这次没有算出可用结论。可以换一种说法，例如指定流域、省份或某个指标。"

    parts.append("注意：平台综合水质类别按月度评价周期判定，此处比较的是断面瞬时实测值，两者口径不同。")
    return "".join(parts)


def _clean(text: str) -> str:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.S)
    return text.strip().replace("**", "")


def _judgment(question: str, facts: dict) -> str:
    """让模型给一句定性判断；任何不合规都返回空串，由模板单独成文。"""
    payload = {
        "model": LLM_MODEL,
        "temperature": 0,
        "max_tokens": 200,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": JUDGE_PROMPT},
            {"role": "user", "content": f"问题：{question}\n事实清单："
                                        f"{json.dumps(facts, ensure_ascii=False, default=str)}"},
        ],
    }
    try:
        resp = requests.post(
            f"{LLM_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {LLM_API_KEY}",
                     "Content-Type": "application/json"},
            json=payload, timeout=min(40, 40),
        )
        resp.raise_for_status()
        out = json.loads(_clean(resp.json()["choices"][0]["message"]["content"]))
    except Exception:  # noqa: BLE001 - 模型不可用时结论仍要出得来
        return ""

    reason = str(out.get("reason") or "").strip()
    judgment = str(out.get("judgment") or "").strip()

    # 一票否决：出现数字就整句丢弃。数字只能由代码生成。
    if not reason or _NUMERIC.search(reason):
        return ""

    # 点名具体指标也丢弃：事实清单里不一定有该指标自身的升降方向，
    # 模型很容易把「优良率下降」说成「氨氮下降」，语义正好相反。
    if any(w in reason for w in ("氨氮", "总磷", "总氮", "高锰酸盐", "溶解氧", "浊度", "电导率")):
        return ""

    # 不得描述未采集的维度
    for dim, words in _DIM_WORDS.items():
        if dim not in facts and any(w in reason for w in words):
            return ""

    # 走势判断必须与事实同极性，否则宁可不显示
    tr = facts.get("trend") or {}
    expected = {"上升": "好", "下降": "差", "基本持平": "持平", "样本不足": "不足"}
    if tr.get("direction") in expected and judgment and judgment != expected[tr["direction"]]:
        return ""

    suffix = "" if reason.endswith(("。", "！", "？")) else "。"
    return reason + suffix


def generate_answer(question: str, facts: dict) -> str:
    body = template_answer(question, facts)
    if not LLM_API_KEY:
        return body
    verdict = _judgment(question, facts)
    return f"{verdict}{body}" if verdict else body

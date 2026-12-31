"""澜图 · 意图解析

规则优先：水质领域的问法集中，规则能给出确定、可复现的判断，
且不依赖网络。模型可用时只在规则判为不明时兜底，避免"每次答得不一样"。
"""
from __future__ import annotations

import re

from backend.config import PROVINCE_SHORT
from backend.harness.contracts import Intent

# 指标词 → 列名
METRIC_WORDS = [
    ("氨氮", "ammonia_n"), ("总磷", "total_p"), ("总氮", "total_n"),
    ("高锰酸盐", "codmn"), ("溶解氧", "dissolved_oxygen"),
    ("pH", "ph"), ("ph", "ph"), ("浊度", "turbidity"), ("电导率", "conductivity"),
]

SYNC_WORDS = ("同步", "抓取", "抓一份", "拉取", "更新数据", "最新快照")
PROVINCE_WORDS = ("省", "省份", "地区", "排名", "各地")
BASIN_WORDS = ("流域",)
STATION_WORDS = ("断面", "站点", "监测点")
OVERVIEW_WORDS = ("总览", "总体", "全国", "概况", "怎么样", "什么情况", "现状")
CHART_WORDS = ("出图", "画", "可视化", "图表", "推荐图")

# 分析类意图：问「为什么」「谁和谁一样」「哪里不对劲」「在变好吗」
CORR_WORDS = ("相关", "同源", "关联", "同涨", "一起涨", "同落", "共变")
ANOMALY_WORDS = ("异常", "不对劲", "离群", "突变", "离谱", "反常")
TREND_WORDS = ("变好", "变差", "变化趋势", "趋势", "走势", "跟上次比", "对比上次")


def _find_metric(text: str) -> str | None:
    for word, col in METRIC_WORDS:
        if word in text:
            return col
    return None


def _province_hits(text: str) -> list[str]:
    """问句里出现了哪些省份（按简称匹配，长名优先，避免「河北」吃掉「河北省」）。"""
    names = sorted(PROVINCE_SHORT, key=len, reverse=True)
    hits: list[str] = []
    for full in names:
        token = PROVINCE_SHORT[full]
        if full in text or token in text:
            if full not in hits:
                hits.append(full)
    return hits


def parse(message: str, history: list | None = None) -> Intent:
    text = (message or "").strip()
    if not text:
        return Intent(name="clarify", summary="没有收到具体问题", confidence=0.0)

    has = lambda ws: any(w in text for w in ws)  # noqa: E731
    metric = _find_metric(text)
    slots: dict = {"metric": metric}

    if has(SYNC_WORDS):
        slots["explicit_sync"] = True  # 显式要求同步，视为已授权写入
        return Intent("sync_analysis", "先同步最新快照，再做统计分析", 0.92, slots)

    # 分析类意图优先于统计类：问「为什么」时不该落回「统计一下」
    if has(CORR_WORDS):
        slots["explicit_sync"] = False
        return Intent("correlation", "计算指标间相关性，判断是否同源", 0.84, slots)

    if has(ANOMALY_WORDS):
        slots["explicit_sync"] = False
        return Intent("anomaly", "用稳健 z 分数找出异常断面", 0.83, slots)

    if has(TREND_WORDS):
        slots["explicit_sync"] = False
        return Intent("trend", "比较历次快照判断走势", 0.83, slots)

    provinces = _province_hits(text)
    if len(provinces) >= 2:
        slots.update({"explicit_sync": False, "provinces": provinces,
                      "dimension": "province"})
        return Intent("compare", f"对照 {' 与 '.join(provinces[:2])}", 0.86, slots)

    if has(STATION_WORDS) or (metric and has(("最高", "最低", "超标", "最差", "污染"))):
        slots["explicit_sync"] = False
        return Intent("station_analysis",
                      f"按{metric or '氨氮'}检索极值断面", 0.86, slots)

    if has(BASIN_WORDS):
        slots["explicit_sync"] = False
        return Intent("basin_analysis", "比较各流域的水质状况", 0.88, slots)

    if has(PROVINCE_WORDS):
        slots["explicit_sync"] = False
        return Intent("province_analysis", "比较各省级行政区的优良率", 0.87, slots)

    if has(CHART_WORDS) and metric is None:
        slots["explicit_sync"] = False
        return Intent("chart_request", "按问句推荐合适的图表", 0.8, slots)

    if has(OVERVIEW_WORDS):
        slots["explicit_sync"] = False
        return Intent("overview", "给出全国水质总体判断", 0.9, slots)

    # 兜底：带着历史上下文时可以按总览处理，否则请对方说清楚
    if history:
        slots["explicit_sync"] = False
        return Intent("overview", "延续上一轮上下文，给出总体判断", 0.55, slots)

    return Intent("clarify", "问句里没有可执行的意图", 0.2, slots)


def extract_top(text: str, default: int = 5) -> int:
    m = re.search(r"(\d+)\s*个", text or "")
    if m:
        return max(1, min(int(m.group(1)), 20))
    return default

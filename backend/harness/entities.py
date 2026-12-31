"""澜图 · 实体归一

把问句里的口语说法（「浙江」「太湖」「长江」）对齐到数据里的规范名
（「浙江省」「太湖流域」「长江流域」）。

模型抽出来的实体不一定与数据里的写法一致，若直接拿去做 groupby 会静默得到空结果——
那比报错更糟：模型会以为自己查过了。这里统一做一次对齐，对不上就明确返回 None。
"""
from __future__ import annotations

import re

from backend.config import PROVINCE_SHORT


def _sorted_candidates(names: list[str]) -> list[tuple[str, str]]:
    """展开为 (可匹配串, 规范名)，长串优先，避免「河北」抢在「河北省」之前命中。"""
    pairs: list[tuple[str, str]] = []
    for full in names:
        pairs.append((full, full))
        short = PROVINCE_SHORT.get(full)
        if short:
            pairs.append((short, full))
    pairs.sort(key=lambda x: len(x[0]), reverse=True)
    return pairs


def resolve_province(text: str, names: list[str]) -> str | None:
    for token, full in _sorted_candidates(names):
        if token and token in text:
            return full
    return None


def resolve_basin(text: str, names: list[str]) -> str | None:
    """流域名去掉「流域」后缀后也可匹配，例如「长江」→「长江流域」。"""
    pairs = [(n, n) for n in names] + [
        (n.replace("流域", ""), n) for n in names if n.endswith("流域")
    ]
    pairs.sort(key=lambda x: len(x[0]), reverse=True)
    for token, full in pairs:
        if token and token in text:
            return full
    return None


def resolve_all_provinces(text: str, names: list[str]) -> list[str]:
    """识别问句里出现的全部省份（对比类问句需要两个以上）。"""
    hits: list[tuple[int, str]] = []
    for full in names:
        positions = [text.index(tok) for tok in (full, PROVINCE_SHORT.get(full, ""))
                     if tok and tok in text]
        if positions:
            hits.append((min(positions), full))
    # 按在问句里出现的先后排序，保证「浙江和江苏」输出顺序与问句一致
    hits.sort()
    return [full for _, full in hits]


# 指标口头说法 → 列名。长短优先，保证「总磷」不被「磷」之类的短词切走。
METRIC_ALIAS = {
    "氨氮": "ammonia_n", "总磷": "total_p", "总氮": "total_n",
    "高锰酸盐指数": "codmn", "高锰酸盐": "codmn", "CODmn": "codmn", "codmn": "codmn",
    "溶解氧": "dissolved_oxygen", "浊度": "turbidity", "电导率": "conductivity",
    "水温": "water_temp", "叶绿素": "chlorophyll_a", "藻密度": "algae_density",
    "ph": "ph", "pH": "ph", "PH": "ph", "酸碱度": "ph",
}


def resolve_metric(text: str) -> str | None:
    for token in sorted(METRIC_ALIAS, key=len, reverse=True):
        if token in text:
            return METRIC_ALIAS[token]
    return None


def normalize_metric(value: str | None, columns: list[str]) -> str | None:
    """模型可能给中文名（「氨氮」）也可能给列名，统一成列名；无法识别返回 None。"""
    if not value:
        return None
    v = str(value).strip()
    if v in columns:
        return v
    if v in METRIC_ALIAS and METRIC_ALIAS[v] in columns:
        return METRIC_ALIAS[v]
    for token, col in METRIC_ALIAS.items():
        if token.lower() == v.lower() and col in columns:
            return col
    return None


_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def parse_top(text: str, default: int = 5, cap: int = 20) -> int:
    """从「前五个」「三条」「top 8」里取个数。"""
    if not text:
        return default
    m = re.search(r"(\d+)\s*(?:个|条|名|项|位)?", text)
    if m:
        return max(1, min(int(m.group(1)), cap))
    m = re.search(r"前?([一二三四五六七八九十])\s*(?:个|条|名|项|位)", text)
    if m:
        return max(1, min(_CN_NUM[m.group(1)], cap))
    return default

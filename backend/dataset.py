"""澜图 · 数据加载与派生指标

统一的取数入口。所有分析、图表、接口都通过这里拿 DataFrame，
保证字段口径一致（水质类别名称、优良判定、超标标记）。

用法：
    from backend.dataset import load_latest, load_all
    df = load_latest()          # 最近一次快照
    hist = load_all()           # 全部快照纵向合并（带 snapshot_id）
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from backend.config import (
    PROCESSED_DIR, WQ_CLASS_NAME, WQ_CLASS_ROMAN, WQ_GRADE, METRIC_COLUMNS,
)

# GB 3838-2002 Ⅲ类水标准限值（用于分指标超Ⅲ类判定）
# 关键口径（据《地表水环境质量评价办法（试行）》）：
#   1) 河流断面总氮不参与水质评价，仅湖库计入；
#   2) 总磷分河流/湖库两套限值，河流 0.2、湖库 0.05。
GB3838_III = {
    "ph": (6.0, 9.0),          # 区间型，超出即不合格
    "dissolved_oxygen": 5.0,   # ≥ 为达标
    "codmn": 6.0,              # ≤
    "ammonia_n": 1.0,          # ≤
    "total_p": {"river": 0.2, "lake": 0.05},
    "total_n": {"river": None, "lake": 1.0},
}

# 湖库型流域：总磷按严格限值，且总氮参与评价
LAKE_BASINS = {"太湖流域", "巢湖流域", "滇池流域"}

# 参与"超Ⅲ类"判定的指标（TN 只对湖库生效，故动态处理）
OVER_LIMIT_METRICS = ["ph", "dissolved_oxygen", "codmn", "ammonia_n", "total_p", "total_n"]


def _decorate(df: pd.DataFrame) -> pd.DataFrame:
    """补齐中文类别名、等级、优良标记、超标标记。"""
    if df.empty:
        return df

    df = df.copy()
    df["monitor_time"] = pd.to_datetime(df["monitor_time"], errors="coerce")
    df["fetched_at"] = pd.to_datetime(df["fetched_at"], errors="coerce")
    df["wq_class"] = df["wq_class"].astype(int)

    df["wq_name"] = df["wq_class"].map(WQ_CLASS_NAME).fillna("缺测")
    df["wq_roman"] = df["wq_class"].map(WQ_CLASS_ROMAN).fillna("—")
    df["grade"] = df["wq_class"].map(WQ_GRADE).fillna("缺测")
    df["is_excellent"] = df["wq_class"].between(1, 3)
    df["is_polluted"] = df["wq_class"].between(4, 6)

    # 分指标超Ⅲ类标记：over_<metric>
    # 结果用于"某指标超Ⅲ类比例"这类客观统计；不作为与平台综合类别对照的结论，
    # 因为平台类别按其评价周期（月度）判定，与实时瞬时值存在口径差。
    is_lake = df["basin"].isin(LAKE_BASINS)
    over_any = pd.Series(False, index=df.index)
    for col in OVER_LIMIT_METRICS:
        if col not in df.columns:
            continue
        limit = GB3838_III[col]
        if isinstance(limit, tuple):
            lo, hi = limit
            bad = df[col].notna() & ((df[col] < lo) | (df[col] > hi))
        elif isinstance(limit, dict):
            # 按流域类型取限值：湖库用严标准，河流用宽标准；
            # river 值为 None 表示该指标对河流不参与评价
            thr = pd.Series(
                np.where(is_lake, limit["lake"], limit["river"]),
                index=df.index, dtype="float64",
            )
            bad = df[col].notna() & thr.notna() & (df[col] > thr)
        elif col == "dissolved_oxygen":
            bad = df[col].notna() & (df[col] < limit)
        else:
            bad = df[col].notna() & (df[col] > limit)
        df[f"over_{col}"] = bad.fillna(False)
        over_any |= df[f"over_{col}"]

    df["has_over_limit"] = over_any
    df["is_lake_basin"] = is_lake
    return df


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def list_snapshots() -> list[Path]:
    """按时间升序返回所有已落盘的规范数据文件。"""
    files = sorted(PROCESSED_DIR.glob("wq_*.csv"))
    return files


def load_latest(path: Path | str | None = None) -> pd.DataFrame:
    """加载最近一次快照；也可显式指定文件。"""
    if path is not None:
        return _decorate(_read_csv(Path(path)))
    files = list_snapshots()
    if not files:
        raise FileNotFoundError(
            f"{PROCESSED_DIR} 下没有数据文件，请先运行 "
            f"`python -m backend.collector.crawl`"
        )
    return _decorate(_read_csv(files[-1]))


def load_all() -> pd.DataFrame:
    """合并全部快照，附加 snapshot_id 与抓取时刻，用于时间序列分析。"""
    files = list_snapshots()
    if not files:
        raise FileNotFoundError("没有历史快照，无法做时间序列分析")
    frames = []
    for f in files:
        part = _read_csv(f)
        part["snapshot_id"] = f.stem.replace("wq_", "")
        frames.append(part)
    return _decorate(pd.concat(frames, ignore_index=True))


def province_stats(df: pd.DataFrame) -> pd.DataFrame:
    """各省汇总：站点数、优良率、各类别占比、关键指标均值。"""
    g = df.groupby("province", observed=True)
    out = pd.DataFrame({
        "站点数": g.size(),
        "优良站点数": g["is_excellent"].sum(),
    })
    out["优良率"] = (out["优良站点数"] / out["站点数"] * 100).round(1)
    for col in ("ammonia_n", "total_p", "codmn", "dissolved_oxygen", "ph"):
        if col in df.columns:
            out[f"{col}_均值"] = g[col].mean().round(3)
    # 各省最脏的类别（便于地图上突出风险省份）
    out["最差类别"] = g["wq_class"].max()
    return out.sort_values("优良率", ascending=False)


def basin_stats(df: pd.DataFrame) -> pd.DataFrame:
    """各流域汇总，含类别构成比例。"""
    g = df.groupby("basin", observed=True)
    out = pd.DataFrame({"站点数": g.size()})
    out["优良率"] = (g["is_excellent"].mean() * 100).round(1)
    for cls in (1, 2, 3, 4, 5, 6):
        out[f"{WQ_CLASS_NAME[cls]}占比"] = (
            df[df["wq_class"] == cls].groupby("basin", observed=True).size()
            / out["站点数"] * 100
        ).round(1).fillna(0.0)
    return out.sort_values("优良率", ascending=False)


def class_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """全国水质类别构成。"""
    g = df.groupby("wq_class", observed=True).size().rename("数量").to_frame()
    g["占比"] = (g["数量"] / g["数量"].sum() * 100).round(2)
    g.index = [WQ_CLASS_NAME.get(i, "缺测") for i in g.index]
    return g


def metric_columns(df: pd.DataFrame) -> list[str]:
    """实际存在且非全空的指标列。"""
    return [c for c in METRIC_COLUMNS if c in df.columns and df[c].notna().any()]

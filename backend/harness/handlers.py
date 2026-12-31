"""澜图 · 技能实现

每个 handler 收到 (ctx, **args)，返回 StepResult。
ctx["df"] 是当前数据帧，ctx["facts"] 累积各步产出的可引用事实。
handler 只做计算与取图，不写自然语言结论——那是 insight 技能的职责。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from backend.config import CHART_DIR, METRIC_META, WQ_CLASS_NAME, short_province
from backend.dataset import basin_stats, class_distribution, province_stats
from backend.harness.contracts import StepResult

# 指标中文名统一取自 config，避免这里漏列某个指标时把列名直接漏到结论里
METRIC_LABEL = {col: meta[0] for col, meta in METRIC_META.items()}


def _chart(chart_id: str) -> dict | None:
    """从清单里取一张已生成的静态图。"""
    manifest_path = CHART_DIR / "manifest.json"
    if not manifest_path.exists():
        return None
    for item in json.loads(manifest_path.read_text(encoding="utf-8")):
        if item["id"] == chart_id:
            return {"title": item["title"], "url": f"/charts/{Path(item['path']).name}"}
    return None


# ══════════════════════════════════════════════════════════
def sync_snapshot(ctx, **_) -> StepResult:
    from backend.collector.crawl import WaterQualityCrawler, save_snapshot
    from backend.dataset import load_latest

    crawler = WaterQualityCrawler()
    snap = crawler.fetch_all()
    records = crawler.to_records(snap)
    save_snapshot(snap, records)
    ctx["df"] = load_latest()

    return StepResult(
        summary=f"抓取 {snap['unique_records']} 条断面记录，耗时 {snap['duration_seconds']} 秒",
        facts={"records": snap["unique_records"], "declared": snap["declared_records"],
               "elapsed": snap["duration_seconds"]},
    )


def overview(ctx, **_) -> StepResult:
    df = ctx["df"]
    total = len(df)
    good = int(df["is_excellent"].sum())
    dist = class_distribution(df)
    worst = int(df["wq_class"].max())
    ctx["facts"]["overview"] = {
        "total": total, "excellent": good,
        "rate": round(good / total * 100, 1),
        "worst": worst,
        "provinces": int(df["province"].nunique()),
        "basins": int(df["basin"].nunique()),
        "bad": int((df["wq_class"] >= 5).sum()),
    }
    return StepResult(
        summary=(f"{total} 个断面，优良率 {good / total * 100:.1f}%，"
                 f"覆盖 {df['province'].nunique()} 个省级行政区、{df['basin'].nunique()} 大流域"),
        charts=[c for c in (_chart("donut_class"),) if c],
        facts=dict(ctx["facts"]["overview"]),
    )


def province_rank(ctx, **_) -> StepResult:
    df = ctx["df"]
    ps = province_stats(df)
    ps = ps[ps["站点数"] >= 3].sort_values("优良率", ascending=False)
    top = ps.head(3)
    bottom = ps.tail(3)
    ctx["facts"]["province"] = {
        "best": [(short_province(p), float(r["优良率"])) for p, r in top.iterrows()],
        "worst": [(short_province(p), float(r["优良率"])) for p, r in bottom.iterrows()],
        "count": int(len(ps)),
    }
    return StepResult(
        summary=(f"最优三地：{'、'.join(f'{short_province(p)} {r.优良率:.0f}%' for p, r in top.iterrows())}；"
                 f"最低三地：{'、'.join(f'{short_province(p)} {r.优良率:.0f}%' for p, r in bottom.iterrows())}"),
        charts=[c for c in (_chart("prov_combo"),) if c],
        facts=ctx["facts"]["province"],
    )


def basin_stats_skill(ctx, **_) -> StepResult:
    df = ctx["df"]
    bs = basin_stats(df).sort_values("优良率", ascending=False)
    ctx["facts"]["basin"] = {
        "best": [bs.index[0], float(bs.iloc[0]["优良率"])],
        "worst": [bs.index[-1], float(bs.iloc[-1]["优良率"])],
        "count": int(len(bs)),
    }
    return StepResult(
        summary=(f"{len(bs)} 大流域；{bs.index[0]} 最优（{bs.iloc[0]['优良率']:.1f}%），"
                 f"{bs.index[-1]} 最弱（{bs.iloc[-1]['优良率']:.1f}%）"),
        charts=[c for c in (_chart("basin_stacked"),) if c],
        facts=ctx["facts"]["basin"],
    )


def station_extreme(ctx, metric: str = "ammonia_n", top: int = 5, **_) -> StepResult:
    df = ctx["df"]
    col = metric if metric in df.columns else "ammonia_n"
    d = df[df[col].notna()].nlargest(top, col)
    rows = [
        {"station": r["station"], "province": short_province(r["province"]),
         "basin": r["basin"], "value": round(float(r[col]), 4),
         "wq": int(r["wq_class"]), "wq_name": WQ_CLASS_NAME.get(int(r["wq_class"]), "缺测")}
        for _, r in d.iterrows()
    ]
    ctx["facts"]["extreme"] = {"metric": METRIC_LABEL.get(col, col), "rows": rows, "col": col}
    first = rows[0] if rows else None
    return StepResult(
        summary=(f"{METRIC_LABEL.get(col, col)}最高的是 {first['station']}（{first['province']}，"
                 f"{first['value']} mg/L，{first['wq_name']}）") if first else "无有效数据",
        charts=[c for c in (_chart("lollipop_tp" if col == "total_p" else "violin_ammonia"),) if c],
        facts=ctx["facts"]["extreme"],
    )


def static_chart(ctx, chart_id: str = "", **_) -> StepResult:
    c = _chart(chart_id)
    if not c:
        return StepResult(summary=f"未找到图表 {chart_id}")
    ctx["facts"].setdefault("charts", []).append(c)
    return StepResult(summary=f"取用图表：{c['title']}", charts=[c])


def flint_recommend(ctx, query: str = "", **_) -> StepResult:
    from backend.viz.flint import recommend

    result = recommend(query or ctx.get("message", ""), max_n=2)
    specs = result.get("specs", [])
    if not specs:
        return StepResult(summary=result.get("error", "Flint 未给出可用规格"))
    best = specs[0]
    ctx["facts"]["flint"] = {
        "chart_type": best["chart_type"], "reason": best["reason"],
        "encodings": best["encodings"], "view": result.get("view"),
    }
    return StepResult(
        summary=(f"Flint 推荐 {best['chart_type']}，"
                 f"编码 {'、'.join(f'{k}={v}' for k, v in best['encodings'].items())}"),
        charts=[],
        facts=ctx["facts"]["flint"],
    )


def summarize(ctx, **_) -> StepResult:
    """把事实组织成结论。有 LLM 时让它润色，无 LLM 时用确定性模板。"""
    from backend.harness.llm import generate_answer

    facts = ctx["facts"]
    text = generate_answer(ctx.get("message", ""), facts)
    return StepResult(summary="已生成结论", facts={"answer": text})


def report(ctx, **_) -> StepResult:
    return StepResult(summary="执行结束")


# ══════════════════════════════════════════════════════════
# 分析类技能：回答「为什么」「谁和谁一样」「哪里不对劲」
# 全部是确定性统计，模型只负责选择与解释，数字永远可复算。
# ══════════════════════════════════════════════════════════
def compare(ctx, dimension: str = "province", a: str = "", b: str = "",
            metric: str | None = None, **_) -> StepResult:
    """两个省级行政区或两条流域的对照：优良率、类别构成、指定指标中位数。"""
    import numpy as np

    from backend.dataset import metric_columns
    from backend.harness.entities import resolve_basin, resolve_province

    df = ctx["df"]
    col = "province" if dimension == "province" else "basin"
    names = sorted(df[col].dropna().unique().tolist())

    resolve = resolve_province if dimension == "province" else resolve_basin
    pa, pb = resolve(a or "", names), resolve(b or "", names)
    if not pa or not pb:
        # 对不上就明说，不要静默算出空结果
        return StepResult(
            summary=f"没能对上两个{dimension}名（收到 {a!r} / {b!r}）",
            facts={"compare": {"error": "entity_not_found", "a": a, "b": b}},
        )

    mcol = metric if metric in metric_columns(df) else "ammonia_n"
    stats = {}
    for label, key in (("a", pa), ("b", pb)):
        sub = df[df[col] == key]
        n = len(sub)
        dist = {WQ_CLASS_NAME[c]: round(float((sub["wq_class"] == c).mean() * 100), 1)
                for c in (1, 2, 3, 4, 5, 6)}
        med = sub[mcol].median()
        stats[label] = {
            "name": key,
            "short": short_province(key) if dimension == "province" else key,
            "n": int(n),
            "rate": round(float(sub["is_excellent"].mean() * 100), 1) if n else 0.0,
            "dist": dist,
            "median": None if np.isnan(med) else round(float(med), 4),
        }

    d_rate = round(stats["a"]["rate"] - stats["b"]["rate"], 1)
    ma, mb = stats["a"]["median"], stats["b"]["median"]
    d_metric = None if (ma is None or mb is None) else round(ma - mb, 4)
    label_metric = METRIC_LABEL.get(mcol, mcol)

    ctx["facts"]["compare"] = {
        "dimension": "省级" if dimension == "province" else "流域",
        "metric": label_metric, "metric_col": mcol,
        "a": stats["a"], "b": stats["b"],
        "delta_rate": d_rate, "delta_metric": d_metric,
        "leader": stats["a"]["short"] if d_rate >= 0 else stats["b"]["short"],
    }

    parts = [f"{stats['a']['short']} 优良率 {stats['a']['rate']}%（{stats['a']['n']} 个断面），"
             f"{stats['b']['short']} {stats['b']['rate']}%（{stats['b']['n']} 个断面），"
             f"相差 {abs(d_rate)} 个百分点"]
    if d_metric is not None:
        higher = stats["a"]["short"] if d_metric > 0 else stats["b"]["short"]
        parts.append(f"{label_metric}中位数 {higher} 更高（差 {abs(d_metric):.3f} mg/L）")

    chart_id = "prov_combo" if dimension == "province" else "basin_stacked"
    return StepResult(
        summary="；".join(parts),
        charts=[c for c in (_chart(chart_id),) if c],
        facts=ctx["facts"]["compare"],
    )


def cross_corr(ctx, metrics: list[str] | None = None,
               threshold: float = 0.4, **_) -> StepResult:
    """指标间相关性。用来回答「两个指标是否同源」这类归因问题。"""
    from backend.dataset import metric_columns

    df = ctx["df"]
    # 始终算全表：只算问句点名的两个指标会漏掉更强的关联，
    # 而「是否同源」恰恰需要拿其它指标当参照。metrics 只用来标记关注项。
    cols = [c for c in metric_columns(df) if df[c].notna().sum() >= 200]
    if len(cols) < 2:
        return StepResult(summary="可用指标不足两个，无法计算相关")
    focus = [c for c in (metrics or []) if c in cols]

    # 用 Spearman：指标跨数量级且右偏，Pearson 会被极值主导
    corr = df[cols].corr(method="spearman")
    pairs = []
    for i, ca in enumerate(cols):
        for cb in cols[i + 1:]:
            r = corr.loc[ca, cb]
            if r is None or r != r:
                continue
            pairs.append({
                "a": METRIC_LABEL.get(ca, ca), "b": METRIC_LABEL.get(cb, cb),
                "a_col": ca, "b_col": cb, "r": round(float(r), 2),
                "n": int(df[[ca, cb]].dropna().shape[0]),
                "strong": abs(float(r)) >= threshold,
            })
    # 关注项排前面，其余按相关强度排；全部指标对都保留
    def _rank(p):
        hit = p["a_col"] in focus or p["b_col"] in focus
        return (0 if hit else 1, -abs(p["r"]))

    pairs.sort(key=_rank)
    strong = [p for p in pairs if p["strong"]]
    focus_pairs = [p for p in pairs if p["a_col"] in focus or p["b_col"] in focus]
    overall = max(pairs, key=lambda p: abs(p["r"])) if pairs else None

    ctx["facts"]["corr"] = {
        "method": "spearman", "threshold": threshold,
        "pairs": pairs[:8], "count": len(strong), "metrics": len(cols),
        "focus": focus, "focus_pairs": focus_pairs[:3], "strongest": overall,
    }
    if not strong:
        seg = f"{len(cols)} 个指标之间没有 |r|≥{threshold} 的强相关"
        if overall:
            seg += f"，最强的一对是 {overall['a']} 与 {overall['b']}（r={overall['r']}）"
        return StepResult(summary=seg, facts=ctx["facts"]["corr"])

    pieces = []
    if focus_pairs:
        pieces.append("、".join(f"{p['a']}与{p['b']} r={p['r']}" for p in focus_pairs[:2]))
    if overall and all(overall is not p for p in focus_pairs):
        pieces.append(f"全表最强 {overall['a']}与{overall['b']} r={overall['r']}")
    return StepResult(
        summary=f"{len(strong)} 对指标超过阈值 {threshold}；" + "；".join(pieces),
        facts=ctx["facts"]["corr"],
    )


def anomaly(ctx, top: int = 8, metric: str | None = None, **_) -> StepResult:
    """跨指标稳健异常检测：中位数 + MAD 的 z 分数，不受极值自身影响。"""
    import numpy as np

    from backend.dataset import metric_columns

    df = ctx["df"]
    cols = metric_columns(df)
    if metric:
        cols = [metric] if metric in cols else cols
    cols = [c for c in cols if df[c].notna().sum() >= 200]

    z = {}
    for c in cols:
        s = df[c]
        med = s.median()
        mad = (s - med).abs().median()
        if not mad or mad != mad or mad == 0:
            # MAD 为 0 说明该指标几乎恒定，退化为标准差
            sd = s.std()
            if not sd or sd != sd or sd == 0:
                continue
            z[c] = ((s - med) / sd).abs()
        else:
            z[c] = ((s - med) / (1.4826 * mad)).abs()

    if not z:
        return StepResult(summary="没有可用于异常检测的指标")

    zdf = pd.DataFrame(z)
    zmax = zdf.max(axis=1)
    # 全指标缺失的断面没有 z 值，直接剔除：
    # idxmax 遇到全 NA 行会抛 ValueError，不能让它毁掉整轮分析
    keep = zmax.notna()
    zdf, zmax = zdf.loc[keep], zmax.loc[keep]
    if zdf.empty:
        return StepResult(summary="没有断面同时具备可用指标，无法做异常检测")

    driver = zdf.idxmax(axis=1)
    over = int((zmax > 3.5).sum())

    d = df.loc[keep].assign(_z=zmax, _driver=driver).nlargest(int(top), "_z")
    rows = []
    for _, r in d.iterrows():
        c = r["_driver"]
        rows.append({
            "station": r["station"], "province": short_province(r["province"]),
            "basin": r["basin"], "metric": METRIC_LABEL.get(c, c),
            "value": None if pd.isna(r[c]) else round(float(r[c]), 4),
            "z": round(float(r["_z"]), 1),
            "wq_name": WQ_CLASS_NAME.get(int(r["wq_class"]), "缺测"),
        })

    ctx["facts"]["anomaly"] = {
        "rows": rows, "n_over_3_5": over, "metrics": len(cols),
        "method": "median + 1.4826*MAD",
    }
    first = rows[0] if rows else None
    return StepResult(
        summary=(f"{over} 个断面存在 |z|>3.5 的异常项；最异常的是 {first['station']}"
                 f"（{first['province']}，{first['metric']} z={first['z']}）") if first
        else f"未检出 |z|>3.5 的异常断面（覆盖 {len(cols)} 个指标）",
        facts=ctx["facts"]["anomaly"],
    )


def trend(ctx, metric: str | None = None, **_) -> StepResult:
    """跨快照走势：读数在变好还是变坏。"""
    from backend.dataset import load_all

    col = metric or "ammonia_n"
    try:
        hist = load_all()
    except FileNotFoundError as exc:
        return StepResult(summary=f"历史快照不足：{exc}")

    g = hist.groupby("snapshot_id", observed=True)
    frame = pd.DataFrame({
        "t": g["fetched_at"].min(),
        "n": g.size(),
        "rate": (g["is_excellent"].mean() * 100).round(1),
        "v": g[col].median().round(4) if col in hist.columns else np.nan,
    }).sort_values("t")

    points = [
        {"t": str(r["t"])[5:16].replace("T", " "), "n": int(r["n"]),
         "rate": float(r["rate"]),
         "v": None if pd.isna(r["v"]) else float(r["v"])}
        for _, r in frame.iterrows()
    ]
    delta = round(points[-1]["rate"] - points[0]["rate"], 1) if len(points) >= 2 else None
    if delta is None:
        direction = "样本不足"
    elif abs(delta) < 1.0:
        direction = "基本持平"
    else:
        direction = "上升" if delta > 0 else "下降"

    ctx["facts"]["trend"] = {
        "points": points, "snapshots": len(points),
        "delta_rate": delta, "direction": direction,
        "metric": METRIC_LABEL.get(col, col),
    }
    if len(points) < 2:
        return StepResult(summary=f"只有 {len(points)} 份快照，尚不足以判断走势",
                          facts=ctx["facts"]["trend"])
    return StepResult(
        summary=(f"{len(points)} 份快照，优良率由 {points[0]['rate']}% 变为 "
                 f"{points[-1]['rate']}%（{direction} {abs(delta)} 个百分点）"),
        facts=ctx["facts"]["trend"],
    )


HANDLERS = {
    "data.sync_snapshot": sync_snapshot,
    "data.overview": overview,
    "data.province_rank": province_rank,
    "data.basin_stats": basin_stats_skill,
    "data.station_extreme": station_extreme,
    "data.compare": compare,
    "data.cross_corr": cross_corr,
    "data.anomaly": anomaly,
    "data.trend": trend,
    "viz.static_chart": static_chart,
    "viz.flint": flint_recommend,
    "insight.summarize": summarize,
    "system.report": report,
}

"""澜图 · FastAPI 服务

职责：
  1. 对外提供数据接口（总览、站点、流域、时间序列），前端只从这里取数；
  2. 托管前端构建产物与 matplotlib 静态图；
  3. 承载 Agent 的流式接口（SSE）。

启动：
    python -m backend.main            # 开发
    uvicorn backend.main:app --port 8848 --reload
"""
from __future__ import annotations

import json
import math
import mimetypes
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.config import (
    CHART_DIR, GEO_DIR, THEME, WQ_CLASS_NAME, WQ_COLORS, WQ_GRADE,
    METRIC_META, short_province,
)
from backend.dataset import (
    basin_stats, class_distribution, list_snapshots, load_all, load_latest,
    province_stats,
)

# Windows 上 .mjs 默认被当作 text/plain，浏览器会拒绝执行模块 Worker，
# 因此静态托管前先注册正确的 MIME 类型。
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/json", ".geojson")

ROOT = Path(__file__).resolve().parent.parent
WEB_DIST = ROOT / "frontend" / "dist"

app = FastAPI(title="澜图 · 国家水质可视化与智能分析平台", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ══════════════════════════════════════════════════════════
# 工具
# ══════════════════════════════════════════════════════════
def _nan_to_none(v: Any) -> Any:
    """JSON 不允许 NaN，统一转 None，前端按缺失值处理。"""
    if v is None:
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, (pd.Timestamp,)):
        return v.isoformat(sep=" ", timespec="minutes")
    return v


def _clean_records(df: pd.DataFrame, limit: int | None = None) -> list[dict]:
    out = []
    frame = df.head(limit) if limit else df
    for rec in frame.to_dict(orient="records"):
        out.append({k: _nan_to_none(v) for k, v in rec.items()})
    return out


def _get_df() -> pd.DataFrame:
    try:
        return load_latest()
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc)) from exc


# ══════════════════════════════════════════════════════════
# 元信息
# ══════════════════════════════════════════════════════════
@app.get("/api/meta")
def meta() -> dict:
    """主题 token、类别色带、指标元数据。前端启动时取一次。"""
    return {
        "theme": THEME,
        "wq_colors": {str(k): v for k, v in WQ_COLORS.items()},
        "wq_names": {str(k): v for k, v in WQ_CLASS_NAME.items()},
        "wq_grade": {str(k): v for k, v in WQ_GRADE.items()},
        "metrics": {k: {"name": n, "unit": u} for k, (n, u) in METRIC_META.items()},
        "snapshots": [p.stem.replace("wq_", "") for p in list_snapshots()],
    }


@app.get("/api/freshness")
def freshness() -> dict:
    """数据新鲜度：前端顶部状态条用。"""
    df = _get_df()
    fetched = df["fetched_at"].max()
    return {
        "fetched_at": _nan_to_none(fetched),
        "records": int(len(df)),
        "snapshots": len(list_snapshots()),
        "monitor_time": _nan_to_none(df["monitor_time"].max()),
    }


# ══════════════════════════════════════════════════════════
# 总览
# ══════════════════════════════════════════════════════════
@app.get("/api/overview")
def overview() -> dict:
    df = _get_df()
    total = len(df)
    excellent = int(df["is_excellent"].sum())

    dist = class_distribution(df)
    code_of = {v: k for k, v in WQ_CLASS_NAME.items()}
    classes = []
    for name, r in dist.iterrows():
        code = code_of.get(name, -1)
        classes.append({
            "class": code,
            "name": name,
            "count": int(r["数量"]),
            "ratio": float(r["占比"]),
            "color": WQ_COLORS.get(code, "#5B6480"),
        })

    bs = basin_stats(df)
    basins = [
        {"basin": b, "stations": int(r["站点数"]), "excellent_rate": float(r["优良率"]),
         "distribution": [float(r[f"{WQ_CLASS_NAME[c]}占比"]) for c in range(1, 7)]}
        for b, r in bs.iterrows()
    ]

    ps = province_stats(df)
    provinces = [
        {"province": p, "short": short_province(p), "stations": int(r["站点数"]),
         "excellent_rate": float(r["优良率"]),
         "worst": int(r["最差类别"]),
         "ammonia_n": _nan_to_none(r.get("ammonia_n_均值")),
         "total_p": _nan_to_none(r.get("total_p_均值")),
         "codmn": _nan_to_none(r.get("codmn_均值"))}
        for p, r in ps.iterrows()
    ]

    # 断面带：全部站点按省+流域排序，逐点一个色块，前端画成一条"河"
    band_df = df.sort_values(["province", "basin", "station"])
    band = [{"c": int(c), "p": short_province(p)}
            for c, p in zip(band_df["wq_class"], band_df["province"])]

    # 需要关注的断面：劣Ⅴ类 + 单指标超Ⅲ类最严重
    watch = df[df["wq_class"] >= 5].sort_values("wq_class", ascending=False).head(8)
    watch_list = [
        {"station": r["station"], "province": short_province(r["province"]),
         "basin": r["basin"], "wq": int(r["wq_class"]),
         "ammonia_n": _nan_to_none(r["ammonia_n"]),
         "total_p": _nan_to_none(r["total_p"]),
         "dissolved_oxygen": _nan_to_none(r["dissolved_oxygen"]),
         "monitor_time": _nan_to_none(r["monitor_time"])}
        for _, r in watch.iterrows()
    ]

    over = {c: int(df[f"over_{c}"].sum()) for c in
            ("total_p", "total_n", "codmn", "dissolved_oxygen", "ammonia_n", "ph")
            if f"over_{c}" in df.columns}

    return {
        "kpi": {
            "stations": total,
            "provinces": int(df["province"].nunique()),
            "basins": int(df["basin"].nunique()),
            "excellent": excellent,
            "excellent_rate": round(excellent / total * 100, 1),
            "poor": int((df["wq_class"] >= 5).sum()),
            "over_limit": int(df["has_over_limit"].sum()),
            "snapshots": len(list_snapshots()),
            "fetched_at": _nan_to_none(df["fetched_at"].max()),
            "monitor_time": _nan_to_none(df["monitor_time"].max()),
        },
        "classes": classes,
        "basins": basins,
        "provinces": provinces,
        "band": band,
        "watch": watch_list,
        "over_limit": over,
    }


# ══════════════════════════════════════════════════════════
# 站点 / 明细
# ══════════════════════════════════════════════════════════
@app.get("/api/stations")
def stations(
    province: str | None = None,
    basin: str | None = None,
    wq: int | None = Query(None, description="水质类别 1~6，-1 为缺测"),
    q: str | None = None,
    limit: int = 300,
    offset: int = 0,
) -> dict:
    df = _get_df()
    if province:
        df = df[df["province"] == province]
    if basin:
        df = df[df["basin"] == basin]
    if wq is not None:
        df = df[df["wq_class"] == wq]
    if q:
        df = df[df["station"].str.contains(q, na=False)]

    total = len(df)
    page = df.sort_values(["wq_class", "province"], ascending=[False, True]) \
             .iloc[offset: offset + limit]
    cols = ["province", "basin", "station", "monitor_time", "wq_class",
            "water_temp", "ph", "dissolved_oxygen", "conductivity", "turbidity",
            "codmn", "ammonia_n", "total_p", "total_n", "chlorophyll_a", "algae_density"]
    return {"total": total, "rows": _clean_records(page[cols])}


@app.get("/api/geo/china")
def china_geo() -> FileResponse:
    """省级边界 GeoJSON（本地缓存，避免每次走外网）。"""
    path = GEO_DIR / "china_province_simplified.geojson"
    if not path.exists():
        fallback = GEO_DIR / "china.json"
        if fallback.exists():
            return FileResponse(fallback, media_type="application/json")
        raise HTTPException(404, "缺少省级边界数据，请先运行 scripts/fetch_geo.py")
    return FileResponse(path, media_type="application/json")


@app.get("/api/geo/values")
def geo_values() -> dict:
    """地图用：省级优良率与站点均质。"""
    df = _get_df()
    ps = province_stats(df)
    rows = []
    for p, r in ps.iterrows():
        rows.append({
            "province": p,
            "short": short_province(p),
            "stations": int(r["站点数"]),
            "excellent_rate": float(r["优良率"]),
            "worst": int(r["最差类别"]),
        })
    # 站点散点（抽样上限 1600，全部给也行，1548 条）
    pts = [{"p": short_province(r["province"]), "s": r["station"],
            "w": int(r["wq_class"])} for _, r in df.iterrows()]
    return {"provinces": rows, "stations": pts}


# ══════════════════════════════════════════════════════════
# 图表
# ══════════════════════════════════════════════════════════
@app.get("/api/charts")
def charts() -> list[dict]:
    path = CHART_DIR / "manifest.json"
    if not path.exists():
        return []
    items = json.loads(path.read_text(encoding="utf-8"))
    for it in items:
        it["url"] = f"/charts/{Path(it['path']).name}"
    return items


@app.get("/api/timeseries")
def timeseries() -> dict:
    """跨快照的时间序列：各快照的优良率与平均污染指标。"""
    try:
        hist = load_all()
    except FileNotFoundError:
        return {"snapshots": [], "series": {}}
    g = hist.groupby("snapshot_id", observed=True)
    rows = []
    for sid, part in g:
        rows.append({
            "snapshot": sid,
            "fetched_at": _nan_to_none(part["fetched_at"].max()),
            "stations": int(len(part)),
            "excellent_rate": round(float(part["is_excellent"].mean() * 100), 2),
            "ammonia_n": _nan_to_none(round(float(part["ammonia_n"].mean()), 4)),
            "total_p": _nan_to_none(round(float(part["total_p"].mean()), 4)),
            "codmn": _nan_to_none(round(float(part["codmn"].mean()), 3)),
            "dissolved_oxygen": _nan_to_none(round(float(part["dissolved_oxygen"].mean()), 3)),
        })
    return {"snapshots": rows}


# ══════════════════════════════════════════════════════════
# 同步
# ══════════════════════════════════════════════════════════
@app.post("/api/sync")
def sync() -> dict:
    """立即抓一次快照，落盘后可刷新前端。"""
    from backend.collector.crawl import WaterQualityCrawler, save_snapshot

    crawler = WaterQualityCrawler()
    snapshot = crawler.fetch_all()
    records = crawler.to_records(snapshot)
    raw_path, csv_path = save_snapshot(snapshot, records)
    return {
        "ok": True,
        "records": snapshot["unique_records"],
        "declared": snapshot["declared_records"],
        "elapsed": snapshot["duration_seconds"],
        "file": csv_path.name,
        "snapshot": raw_path.name,
    }


# ══════════════════════════════════════════════════════════
# 智能可视化（Flint）
# ══════════════════════════════════════════════════════════
@app.post("/api/flint/recommend")
def flint_recommend(payload: dict) -> dict:
    from backend.viz.flint import recommend

    query = (payload or {}).get("query", "").strip()
    if not query:
        raise HTTPException(400, "缺少 query")
    return recommend(query, max_n=int((payload or {}).get("max", 2)))


# ══════════════════════════════════════════════════════════
# Agent
# ══════════════════════════════════════════════════════════
@app.post("/api/agent/chat")
def agent_chat(payload: dict) -> StreamingResponse:
    """SSE 流式返回 Agent 的意图、计划、步骤与结果。"""
    from backend.harness.orchestrator import Orchestrator

    message = (payload or {}).get("message", "").strip()
    history = (payload or {}).get("history") or []

    def gen():
        orch = Orchestrator()
        for event in orch.run_stream(message, history=history):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@app.get("/api/agent/skills")
def agent_skills() -> list[dict]:
    from backend.harness.skill_registry import skill_registry
    return [
        {"id": s.id, "name": s.name, "description": s.description,
         "category": s.category, "requires_approval": s.requires_approval,
         "tags": s.tags}
        for s in skill_registry.list_all()
    ]


# ══════════════════════════════════════════════════════════
# 静态资源
# ══════════════════════════════════════════════════════════
app.mount("/charts", StaticFiles(directory=str(CHART_DIR)), name="charts")

_PLOTLY_DIR = ROOT / "analysis" / "plotly"
_PLOTLY_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/plotly", StaticFiles(directory=str(_PLOTLY_DIR)), name="plotly")

if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="web")


def main() -> None:
    import uvicorn
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8848, reload=False)


if __name__ == "__main__":
    main()

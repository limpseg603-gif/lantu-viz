"""澜图 · Flint 智能可视化

把一句自然语言变成可渲染的图表：先按问句挑一份视图数据并标注语义类型，
再交给 Flint（flint-chart）做「图表类型推荐 → 通道编码推荐 → 规格编译」，
最后把 ECharts option 交给前端渲染。

Flint 的推理是确定性的：同样的数据形状一定给出同样的推荐，便于演示时复现。
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from backend.config import ROOT, WQ_CLASS_NAME
from backend.dataset import basin_stats, class_distribution, load_latest, province_stats

BRIDGE = ROOT / "tools" / "flint" / "bridge.mjs"

# 问句关键词 → 视图。顺序即优先级，先命中者优先。
VIEWS = [
    {
        "id": "province_rate",
        "keywords": ["省", "优良率", "排名", "对比", "地区"],
        "title": "各省优良率对比",
        "build": lambda df: _province_view(df),
    },
    {
        "id": "basin_comp",
        "keywords": ["流域", "构成", "占比", "结构"],
        "title": "各流域水质类别构成",
        "build": lambda df: _basin_view(df),
    },
    {
        "id": "pollution_rel",
        "keywords": ["总磷", "氨氮", "关系", "相关", "分布"],
        "title": "总磷与氨氮的关系",
        "build": lambda df: _relation_view(df),
    },
    {
        "id": "class_dist",
        "keywords": ["类别", "水质", "分布", "构成", "几类"],
        "title": "全国水质类别分布",
        "build": lambda df: _class_view(df),
    },
    {
        "id": "basin_rate",
        "keywords": ["流域", "优良"],
        "title": "各流域优良率",
        "build": lambda df: _basin_rate_view(df),
    },
]


def _province_view(df) -> tuple[list[dict], dict]:
    ps = province_stats(df)
    rows = [
        {"省份": p, "优良率": float(r["优良率"]), "断面数": int(r["站点数"])}
        for p, r in ps.iterrows()
    ]
    return rows, {"省份": "Category", "优良率": "Quantity", "断面数": "Quantity"}


def _basin_view(df) -> tuple[list[dict], dict]:
    bs = basin_stats(df)
    rows = []
    for b, r in bs.iterrows():
        for c in range(1, 7):
            rows.append({"流域": b, "类别": WQ_CLASS_NAME[c],
                         "断面数": float(r[f"{WQ_CLASS_NAME[c]}占比"])})
    return rows, {"流域": "Category", "类别": "Category", "断面数": "Quantity"}


def _basin_rate_view(df) -> tuple[list[dict], dict]:
    bs = basin_stats(df)
    rows = [{"流域": b, "优良率": float(r["优良率"])} for b, r in bs.iterrows()]
    return rows, {"流域": "Category", "优良率": "Quantity"}


def _relation_view(df) -> tuple[list[dict], dict]:
    d = df[df["total_p"].notna() & df["ammonia_n"].notna()
           & (df["total_p"] > 0) & (df["ammonia_n"] > 0)]
    step = max(1, len(d) // 400)
    rows = [
        {"总磷": round(float(r["total_p"]), 4),
         "氨氮": round(float(r["ammonia_n"]), 4),
         "流域": r["basin"]}
        for _, r in d.iloc[::step].iterrows()
    ]
    return rows, {"总磷": "Quantity", "氨氮": "Quantity", "流域": "Category"}


def _class_view(df) -> tuple[list[dict], dict]:
    dist = class_distribution(df)
    rows = [{"类别": name, "断面数": int(r["数量"])} for name, r in dist.iterrows()]
    return rows, {"类别": "Category", "断面数": "Quantity"}


def pick_view(query: str) -> dict:
    q = query or ""
    best = None
    best_hits = 0
    for view in VIEWS:
        hits = sum(1 for k in view["keywords"] if k in q)
        if hits > best_hits:
            best, best_hits = view, hits
    return best or VIEWS[0]


def call_flint(values: list[dict], semantic_types: dict, max_n: int = 3) -> dict:
    """调用 Node 桥接脚本，返回 Flint 的推荐结果。"""
    if not BRIDGE.exists():
        return {"error": f"缺少 Flint 桥接脚本：{BRIDGE}"}

    payload = json.dumps(
        {"values": values, "semanticTypes": semantic_types, "max": max_n},
        ensure_ascii=False,
    )
    try:
        proc = subprocess.run(
            ["node", str(BRIDGE)],
            input=payload.encode("utf-8"),
            capture_output=True,
            timeout=60,
            cwd=str(BRIDGE.parent),
        )
    except FileNotFoundError:
        return {"error": "未找到 node，可执行 Flint 桥接"}
    except subprocess.TimeoutExpired:
        return {"error": "Flint 推理超时"}

    if proc.returncode != 0:
        return {"error": proc.stderr.decode("utf-8", "ignore")[:400]}

    try:
        return json.loads(proc.stdout.decode("utf-8"))
    except json.JSONDecodeError:
        return {"error": "Flint 返回内容无法解析"}


def recommend(query: str, max_n: int = 3) -> dict:
    df = load_latest()
    view = pick_view(query)
    values, semantic_types = view["build"](df)
    result = call_flint(values, semantic_types, max_n)
    if "error" in result:
        return {"query": query, "error": result["error"], "specs": []}

    specs = []
    for i, s in enumerate(result.get("suggestions", [])):
        if s.get("error") or not s.get("option"):
            continue
        reasons = s.get("reasons") or []
        specs.append({
            "title": view["title"] if i == 0 else f"{view['title']}（备选方案 {i}）",
            "chart_type": s["chart_type"],
            "confidence": f"{s.get('confidence', 0)}%",
            "score": s.get("score"),
            "reason": "；".join(reasons) if reasons else "按数据形状推荐",
            "encodings": s.get("encodings", {}),
            "option": s["option"],
            "rows": len(values),
            "data": values[:12],
        })

    return {"query": query, "view": view["id"], "specs": specs}

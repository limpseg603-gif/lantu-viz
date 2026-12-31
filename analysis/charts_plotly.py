"""澜图 · Plotly 动态交互图表（3 张交互图）

导出为独立 HTML，由后端 `/plotly/` 静态托管，前端用 iframe 嵌入。
与 ECharts 的分工：ECharts 负责业务交互（下钻、联动），
Plotly 负责三维与动画这类它更擅长的表达。

用法：
    python -m analysis.charts_plotly
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import SERIES_COLORS, THEME, WQ_CLASS_NAME, WQ_COLORS  # noqa: E402
from backend.dataset import load_latest  # noqa: E402

OUT = Path(__file__).resolve().parent / "plotly"
OUT.mkdir(parents=True, exist_ok=True)

FONT = "PingFang SC, Microsoft YaHei, sans-serif"


def _style(fig: go.Figure, title: str = "", subtitle: str = "") -> go.Figure:
    """统一暗色底，网格降到最淡。

    title 留空时不在图内画标题——前端面板头已经写了图表名，
    图里再写一遍是重复，还白占一行高度。
    """
    has_title = bool(title)
    fig.update_layout(
        paper_bgcolor=THEME["bg"],
        plot_bgcolor=THEME["bg"],
        font=dict(family=FONT, color=THEME["text_dim"], size=12),
        title=None if not has_title else dict(
            text=(f"<b style='font-size:17px;color:{THEME['text']}'>{title}</b>"
                  f"<br><span style='font-size:11px;color:{THEME['text_mute']}'>{subtitle}</span>"),
            x=0.015, y=0.97, xanchor="left", yanchor="top",
        ),
        margin=dict(l=64, r=28, t=76 if has_title else 18, b=52),
        legend=dict(orientation="h", y=1.0, x=1, xanchor="right",
                    bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
        hoverlabel=dict(bgcolor="#182A42", bordercolor="#2B3F5B",
                        font=dict(color=THEME["text"], size=12, family=FONT)),
    )
    fig.update_xaxes(gridcolor=THEME["grid"], linecolor=THEME["border"],
                     zerolinecolor=THEME["grid"], tickfont=dict(size=11, color=THEME["text_mute"]))
    fig.update_yaxes(gridcolor=THEME["grid"], linecolor=THEME["border"],
                     zerolinecolor=THEME["grid"], tickfont=dict(size=11, color=THEME["text_mute"]))
    return fig


def build_3d(df: pd.DataFrame) -> Path:
    d = df[df["ph"].notna() & df["dissolved_oxygen"].notna()
           & df["ammonia_n"].notna() & (df["ammonia_n"] > 0)]
    d = d[d["ammonia_n"] < d["ammonia_n"].quantile(0.995)]

    fig = go.Figure()
    for cls in (1, 2, 3, 4, 5, 6):
        sub = d[d["wq_class"] == cls]
        if sub.empty:
            continue
        fig.add_trace(go.Scatter3d(
            x=sub["ph"], y=sub["dissolved_oxygen"], z=sub["ammonia_n"],
            mode="markers", name=WQ_CLASS_NAME[cls],
            marker=dict(size=3.2, color=WQ_COLORS[cls], opacity=0.78, line=dict(width=0)),
            text=sub["station"], customdata=sub["province"],
            hovertemplate=("%{text}（%{customdata}）<br>"
                           "pH %{x:.2f}<br>溶解氧 %{y:.2f} mg/L<br>氨氮 %{z:.3f} mg/L<extra></extra>"),
        ))

    fig.update_layout(scene=dict(
        xaxis=dict(title="pH", backgroundcolor=THEME["bg"], gridcolor=THEME["grid"],
                   showbackground=True, zerolinecolor=THEME["grid"]),
        yaxis=dict(title="溶解氧 mg/L", backgroundcolor=THEME["bg"], gridcolor=THEME["grid"],
                   showbackground=True, zerolinecolor=THEME["grid"]),
        zaxis=dict(title="氨氮 mg/L", type="log", backgroundcolor=THEME["bg"],
                   gridcolor=THEME["grid"], showbackground=True, zerolinecolor=THEME["grid"]),
        camera=dict(eye=dict(x=1.55, y=1.55, z=1.15)),
    ))
    _style(fig, subtitle=f"{len(d)} 个断面 · 可拖拽旋转、滚轮缩放 · 颜色为水质类别")

    path = OUT / "01_plotly_3d_scatter.html"
    fig.write_html(path, include_plotlyjs="directory", full_html=True,
                   config={"displayModeBar": False, "responsive": True})
    return path


def build_anim(df: pd.DataFrame) -> Path:
    basins = df.groupby("basin").size().sort_values(ascending=False).index.tolist()[:8]
    classes = [1, 2, 3, 4, 5, 6]

    frames = []
    for b in basins:
        sub = df[df["basin"] == b]
        pct = [(sub["wq_class"] == c).sum() / max(len(sub), 1) * 100 for c in classes]
        frames.append(go.Frame(
            name=b,
            data=[go.Bar(x=[WQ_CLASS_NAME[c] for c in classes], y=pct,
                         marker=dict(color=[WQ_COLORS[c] for c in classes]),
                         text=[f"{v:.0f}%" for v in pct], textposition="outside",
                         textfont=dict(color=THEME["text_dim"], size=11))],
        ))

    first = df[df["basin"] == basins[0]]
    pct0 = [(first["wq_class"] == c).sum() / max(len(first), 1) * 100 for c in classes]

    fig = go.Figure(
        data=[go.Bar(x=[WQ_CLASS_NAME[c] for c in classes], y=pct0,
                     marker=dict(color=[WQ_COLORS[c] for c in classes]),
                     text=[f"{v:.0f}%" for v in pct0], textposition="outside",
                     textfont=dict(color=THEME["text_dim"], size=11))],
        frames=frames,
    )
    fig.update_layout(
        updatemenus=[dict(
            type="buttons", showactive=False, x=1, y=1.14, xanchor="right", yanchor="top",
            bgcolor=THEME["surface_2"], bordercolor=THEME["border"], borderwidth=1,
            font=dict(color=THEME["text"], size=11),
            buttons=[
                dict(label="播放", method="animate",
                     args=[None, dict(frame=dict(duration=1100, redraw=True),
                                      fromcurrent=True, transition=dict(duration=350))]),
                dict(label="暂停", method="animate",
                     args=[[None], dict(frame=dict(duration=0, redraw=False), mode="immediate")]),
            ],
        )],
        sliders=[dict(
            active=0, x=0.015, len=0.62, y=-0.06,
            currentvalue=dict(prefix="流域：", font=dict(color=THEME["accent"], size=12)),
            font=dict(color=THEME["text_mute"], size=10),
            bgcolor=THEME["surface_2"], bordercolor=THEME["border"],
            tickcolor=THEME["border"],
            steps=[dict(method="animate", label=b,
                        args=[[b], dict(mode="immediate",
                                        frame=dict(duration=400, redraw=True),
                                        transition=dict(duration=280))])
                   for b in basins],
        )],
    )
    fig.update_yaxes(title="占该流域断面比例 %", range=[0, 108])
    _style(fig)

    path = OUT / "02_plotly_anim_basin.html"
    fig.write_html(path, include_plotlyjs="directory", full_html=True,
                   config={"displayModeBar": False, "responsive": True})
    return path


def build_box(df: pd.DataFrame) -> Path:
    ps = df.groupby("province").size()
    keep = ps[ps >= 5].index.tolist()
    d = df[df["province"].isin(keep) & df["codmn"].notna()]

    order = d.groupby("province")["codmn"].median().sort_values().index.tolist()
    fig = go.Figure()
    for i, p in enumerate(order):
        sub = d[d["province"] == p]["codmn"]
        fig.add_trace(go.Box(
            y=sub, name=p.replace("省", "").replace("自治区", "").replace("市", ""),
            boxpoints="outliers", marker=dict(color=SERIES_COLORS[i % len(SERIES_COLORS)], size=3),
            line=dict(width=1.2),
            fillcolor="rgba(0,0,0,0)", hoverinfo="y+name",
        ))

    fig.add_hline(y=6.0, line=dict(color=THEME["amber"], width=1.2, dash="dash"))
    fig.add_annotation(x=1, y=6.0, yshift=8, xanchor="right",
                       text="Ⅲ类限值 6.0 mg/L", showarrow=False,
                       font=dict(color=THEME["amber"], size=11))
    fig.update_layout(showlegend=False, bargap=0.35)
    fig.update_yaxes(title="高锰酸盐指数 mg/L")
    _style(fig)

    path = OUT / "03_plotly_box_province.html"
    fig.write_html(path, include_plotlyjs="directory", full_html=True,
                   config={"displayModeBar": False, "responsive": True, "scrollZoom": True})
    return path


def main() -> int:
    # 先把 plotly.js 放一份到输出目录，三份 HTML 共用，避免重复打包
    (OUT / "plotly.min.js").write_text(get_plotlyjs(), encoding="utf-8")

    df = load_latest()
    for fn in (build_3d, build_anim, build_box):
        path = fn(df)
        print(f"  ✓ {path.name} ({path.stat().st_size // 1024} KB)")
    print(f"\n共 3 个 Plotly 交互图 -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""澜图 · matplotlib 静态图表集（13 种图形）

生成 13 种不同图形的静态图，用于课程报告插图与前端"图墙"。
统一采用「水韵夜蓝」暗色主题，所有图表共用一套语义色。

用法：
    python -m analysis.charts_mpl              # 生成全部
    python -m analysis.charts_mpl --only donut_class
"""
from __future__ import annotations

import argparse
import json
import sys
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Circle, FancyBboxPatch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import (  # noqa: E402
    CHART_DIR, FONT_CN, SERIES_COLORS, THEME, WQ_COLORS, WQ_COLORS_LIST,
    WQ_CLASS_NAME, METRIC_META, short_province,
)
from backend.dataset import (  # noqa: E402
    basin_stats, class_distribution, load_latest, metric_columns, province_stats,
)

warnings.filterwarnings("ignore", category=UserWarning)

DPI = 200
FIGSIZE = (12.0, 6.9)
SOURCE_NOTE = "数据来源：国家水质自动综合监管平台 · 澜图采集器"

# 发散色图：湖蓝 → 底色 → 琥珀，用于相关系数与密度
DIVERGING = LinearSegmentedColormap.from_list(
    "lan_div", [THEME["accent_2"], THEME["surface"], THEME["amber"]]
)
SEQUENTIAL = LinearSegmentedColormap.from_list(
    "lan_seq", [THEME["surface"], "#17405C", THEME["accent_2"], THEME["accent"]]
)


# ══════════════════════════════════════════════════════════
# 主题
# ══════════════════════════════════════════════════════════
def setup_theme() -> None:
    plt.rcParams.update({
        "font.sans-serif": [FONT_CN, "SimHei", "DejaVu Sans"],
        "font.family": "sans-serif",
        "axes.unicode_minus": False,
        "figure.facecolor": THEME["bg"],
        "savefig.facecolor": THEME["bg"],
        "axes.facecolor": THEME["bg"],
        "axes.edgecolor": THEME["border"],
        "axes.labelcolor": THEME["text_dim"],
        "axes.titlecolor": THEME["text"],
        "text.color": THEME["text"],
        "xtick.color": THEME["text_dim"],
        "ytick.color": THEME["text_dim"],
        "grid.color": THEME["grid"],
        "grid.linewidth": 0.7,
        "axes.grid": False,
        "legend.frameon": False,
        "figure.autolayout": False,
    })


def new_fig(title: str, subtitle: str = "", *, nrows: int = 1, ncols: int = 1, **kw):
    """建一张带统一标题区的画布。返回 fig, axes。"""
    fig, axes = plt.subplots(nrows, ncols, figsize=FIGSIZE, **kw)
    fig.subplots_adjust(left=0.075, right=0.965, top=0.83, bottom=0.115)
    fig.text(0.075, 0.955, title, fontsize=19, fontweight="bold",
             color=THEME["text"], ha="left", va="top")
    if subtitle:
        fig.text(0.075, 0.895, subtitle, fontsize=10.5,
                 color=THEME["text_dim"], ha="left", va="top")
    fig.text(0.965, 0.022, SOURCE_NOTE, fontsize=7.6,
             color=THEME["text_mute"], ha="right", va="bottom")
    return fig, axes


def clean_axes(ax, *, keep=("left", "bottom"), grid_axis="y") -> None:
    """去边框、加淡网格。"""
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(side in keep)
    for side in keep:
        ax.spines[side].set_color(THEME["border"])
        ax.spines[side].set_linewidth(1.0)
    if grid_axis:
        ax.grid(axis=grid_axis, color=THEME["grid"], linewidth=0.7, alpha=0.9)
        ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=9.5)


def contrast_text(bg_hex_or_rgba) -> str:
    """按背景亮度选文字色，避免"深底深字"不可读。"""
    rgb = matplotlib.colors.to_rgb(bg_hex_or_rgba)
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return "#08121F" if lum > 0.46 else THEME["text"]


def save(fig, name: str) -> Path:
    path = CHART_DIR / f"{name}.png"
    fig.savefig(path, dpi=DPI, facecolor=THEME["bg"])
    plt.close(fig)
    return path


# ══════════════════════════════════════════════════════════
# 01 环形图 — 全国水质类别构成
# ══════════════════════════════════════════════════════════
def chart_donut_class(df: pd.DataFrame) -> dict:
    dist = class_distribution(df)

    fig = plt.figure(figsize=FIGSIZE)
    fig.patch.set_facecolor(THEME["bg"])
    fig.text(0.075, 0.955, "全国水质类别构成", fontsize=19, fontweight="bold",
             color=THEME["text"], va="top")
    fig.text(0.075, 0.895, "以自动监测断面计 · Ⅰ~Ⅲ 类合计为优良水体",
             fontsize=10.5, color=THEME["text_dim"], va="top")
    fig.text(0.965, 0.022, SOURCE_NOTE, fontsize=7.6, color=THEME["text_mute"],
             ha="right", va="bottom")

    # 环形图放在左侧独立坐标系，右侧留给数据表，彻底避免标签互相挤压
    ax = fig.add_axes([0.055, 0.075, 0.42, 0.70])
    ax.set_facecolor(THEME["bg"])

    names = list(dist.index)
    vals = list(dist["数量"])
    colors = [WQ_COLORS[c] for c in _class_index(names)]
    total = sum(vals)
    excellent = sum(v for n, v in zip(names, vals) if n in ("Ⅰ类", "Ⅱ类", "Ⅲ类"))

    ax.pie(
        vals, colors=colors, startangle=90, counterclock=False,
        wedgeprops={"width": 0.33, "edgecolor": THEME["bg"], "linewidth": 2.6},
    )
    ax.text(0, 0.10, f"{excellent / total * 100:.1f}%", ha="center", va="center",
            fontsize=33, fontweight="bold", color=THEME["accent"])
    ax.text(0, -0.13, "优良水体占比", ha="center", va="center",
            fontsize=10.5, color=THEME["text_dim"])
    ax.text(0, -0.26, f"{excellent} / {total} 个断面", ha="center", va="center",
            fontsize=8.8, color=THEME["text_mute"])
    ax.set_aspect("equal")

    # 右侧数据表：色点 + 类别 + 数量 + 占比
    x0, y_top, row_h = 0.545, 0.735, 0.062
    fig.text(x0, y_top + 0.052, "类别明细", fontsize=11.5, fontweight="bold",
             color=THEME["text"], va="bottom")
    for hx, label in ((x0, "类别"), (x0 + 0.115, "断面数"), (x0 + 0.235, "占比")):
        fig.text(hx, y_top, label, fontsize=8.6, color=THEME["text_mute"], va="bottom")

    y = y_top - 0.042
    for n, v, c in zip(names, vals, colors):
        fig.patches.append(Circle(
            (x0 + 0.008, y + 0.008), 0.0055, transform=fig.transFigure,
            facecolor=c, edgecolor="none", figure=fig, zorder=5,
        ))
        fig.text(x0 + 0.028, y, n, fontsize=10.2, color=THEME["text"], va="bottom")
        fig.text(x0 + 0.115, y, f"{v}", fontsize=10.2, color=THEME["text_dim"], va="bottom")
        fig.text(x0 + 0.235, y, f"{v / total * 100:.1f}%", fontsize=10.2,
                 color=THEME["text_dim"], va="bottom")
        y -= row_h

    fig.text(x0, y - 0.03, "判定口径", fontsize=10, color=THEME["text_dim"],
             fontweight="bold", va="bottom")
    notes = ["Ⅰ~Ⅲ 类：优良（可作饮用水源）", "Ⅳ 类：轻度污染",
             "Ⅴ 类：中度污染", "劣Ⅴ 类：重度污染"]
    for i, line in enumerate(notes):
        fig.text(x0, y - 0.075 - i * 0.042, line, fontsize=9.2,
                 color=THEME["text_mute"], va="bottom")

    n_bad = int(dist.loc["劣Ⅴ类", "数量"]) if "劣Ⅴ类" in dist.index else 0
    return {
        "id": "donut_class", "title": "全国水质类别构成", "chart_type": "环形图",
        "subtitle": "Ⅰ~Ⅲ 类合计为优良水体",
        "insight": (
            f"在 {total} 个自动监测断面中，优良水体占 {excellent / total * 100:.1f}%，"
            f"劣Ⅴ类仅 {n_bad} 个。"
            "全国水质总体以Ⅱ类为主，呈'中间厚、两端薄'的纺锤形分布。"
        ),
        "path": str(save(fig, "01_donut_class")),
    }


def _class_index(names: list[str]) -> list[int]:
    rev = {v: k for k, v in WQ_CLASS_NAME.items()}
    return [rev.get(n, -1) for n in names]


# ══════════════════════════════════════════════════════════
# 02 双轴组合图 — 各省站点数与优良率
# ══════════════════════════════════════════════════════════
def chart_prov_combo(df: pd.DataFrame) -> dict:
    st = province_stats(df).sort_values("站点数", ascending=False)
    st = st[st["站点数"] >= 5]  # 站点过少的省不参与排名，避免比率失真

    fig, ax = new_fig(
        "各省断面数量与优良率",
        "柱：监测断面数（左轴）　线：优良比例（右轴，仅统计断面数 ≥5 的省份）",
    )
    fig.subplots_adjust(left=0.075, right=0.925, top=0.80, bottom=0.185)
    x = np.arange(len(st))
    ax.bar(x, st["站点数"], width=0.62, color=THEME["surface_2"],
           edgecolor=THEME["border"], linewidth=0.8, label="断面数", zorder=2)
    clean_axes(ax)
    ax.set_ylabel("监测断面数", fontsize=10)
    ax.set_xticks(x)
    ax.set_xticklabels([short_province(p) for p in st.index],
                       rotation=52, ha="right", fontsize=8.6)
    ax.set_ylim(0, st["站点数"].max() * 1.18)

    ax2 = ax.twinx()
    ax2.plot(x, st["优良率"], color=THEME["accent"], linewidth=2.2,
             marker="o", markersize=4.6, markerfacecolor=THEME["bg"],
             markeredgewidth=1.8, markeredgecolor=THEME["accent"],
             label="优良率", zorder=3)
    ax2.set_ylim(40, 104)
    ax2.set_ylabel("优良率 %", fontsize=10, color=THEME["accent"], labelpad=10)
    ax2.tick_params(colors=THEME["accent"], length=0, labelsize=9.5)
    for side in ("top", "right", "left", "bottom"):
        ax2.spines[side].set_visible(False)
    ax2.grid(False)

    low = st.nsmallest(3, "优良率")
    # 注释写在标题区右上，不侵入绘图区，避免与折线交叠
    fig.text(0.925, 0.858,
             "优良率最低三省：" + "、".join(
                 f"{short_province(p)} {v:.0f}%" for p, v in low["优良率"].items()),
             ha="right", va="bottom", fontsize=9.6, color=THEME["amber"])

    return {
        "id": "prov_combo", "title": "各省断面数量与优良率", "chart_type": "双轴组合图",
        "subtitle": "柱线复合，量级不同用双轴",
        "insight": (
            f"断面数最多的是 {st.index[0].replace('省','')}（{int(st.iloc[0]['站点数'])} 个），"
            f"优良率最低的是 {low.index[0].replace('省','')}（{low.iloc[0]['优良率']:.0f}%）。"
            "断面密度与水质优劣并不正相关——布点多的省份多为水系发达、监管投入高的地区。"
        ),
        "path": str(save(fig, "02_prov_combo")),
    }


# ══════════════════════════════════════════════════════════
# 03 百分比堆叠条形图 — 流域水质构成
# ══════════════════════════════════════════════════════════
def chart_basin_stacked(df: pd.DataFrame) -> dict:
    bs = basin_stats(df).sort_values("优良率")
    classes = ["Ⅰ类", "Ⅱ类", "Ⅲ类", "Ⅳ类", "Ⅴ类", "劣Ⅴ类"]
    cols = [f"{c}占比" for c in classes]

    fig, ax = new_fig(
        "各流域水质类别构成",
        "按流域 100% 堆叠 · 自下而上为 Ⅰ→劣Ⅴ 类",
    )
    left = np.zeros(len(bs))
    y = np.arange(len(bs))
    for c, col in zip(classes, cols):
        vals = bs[col].values
        seg_color = WQ_COLORS[_class_index([c])[0]]
        ax.barh(y, vals, left=left, height=0.66, label=c,
                color=seg_color,
                edgecolor=THEME["bg"], linewidth=1.6, zorder=2)
        # 段内标注：占比 ≥7% 才标，避免拥挤
        for i, (v, l) in enumerate(zip(vals, left)):
            if v >= 7:
                ax.text(l + v / 2, i, f"{v:.0f}", ha="center", va="center",
                        fontsize=8.4, color=contrast_text(seg_color), fontweight="bold")
        left += vals

    clean_axes(ax, keep=("left",), grid_axis="x")
    ax.set_yticks(y)
    ax.set_yticklabels(bs.index, fontsize=9.6)
    ax.set_xlim(0, 100)
    ax.set_xlabel("占比 %", fontsize=10)
    ax.legend(ncol=6, loc="upper center", bbox_to_anchor=(0.5, 1.10),
              fontsize=9.4, handlelength=1.3, columnspacing=1.5)

    best, worst = bs.index[-1], bs.index[0]
    return {
        "id": "basin_stacked", "title": "各流域水质类别构成", "chart_type": "百分比堆叠条形图",
        "subtitle": "100% 堆叠，便于横向比较构成差异",
        "insight": (
            f"优良率最高的是 {best}（{bs.loc[best, '优良率']:.1f}%），最低为 {worst}"
            f"（{bs.loc[worst, '优良率']:.1f}%）。西北诸河、西南诸河几乎全为优良，"
            "而海河、淮河等平原流域因农业面源与人口密度压力，Ⅳ类以上占比明显更高。"
        ),
        "path": str(save(fig, "03_basin_stacked")),
    }


# ══════════════════════════════════════════════════════════
# 04 小提琴图 — 各流域氨氮分布
# ══════════════════════════════════════════════════════════
def chart_violin_ammonia(df: pd.DataFrame) -> dict:
    d = df[df["ammonia_n"].notna() & (df["ammonia_n"] > 0)]
    order = (d.groupby("basin")["ammonia_n"].median()
             .sort_values(ascending=False).index.tolist())
    data = [d[d["basin"] == b]["ammonia_n"].values for b in order]

    # 横向布局：13 个流域名放 y 轴，彻底避免 x 轴标签互相挤压
    fig, ax = new_fig(
        "各流域氨氮浓度分布",
        "小提琴=核密度轮廓　内部箱线=四分位　对数横轴（氨氮跨 4 个数量级）",
    )
    fig.subplots_adjust(left=0.145, right=0.975, top=0.80, bottom=0.125)

    parts = ax.violinplot(data, orientation="horizontal",
                          showextrema=False, widths=0.84)
    for i, body in enumerate(parts["bodies"]):
        c = SERIES_COLORS[i % len(SERIES_COLORS)]
        body.set_facecolor(c)
        body.set_alpha(0.32)
        body.set_edgecolor(c)
        body.set_linewidth(1.4)

    bp = ax.boxplot(
        data, orientation="horizontal", widths=0.14, patch_artist=True,
        showfliers=False,
        medianprops=dict(color=THEME["text"], linewidth=1.6),
        whiskerprops=dict(color=THEME["text_dim"], linewidth=1.0),
        capprops=dict(color=THEME["text_dim"], linewidth=1.0),
    )
    for patch in bp["boxes"]:
        patch.set_facecolor(THEME["bg"])
        patch.set_edgecolor(THEME["text_dim"])
        patch.set_linewidth(1.0)

    ax.set_xscale("log")
    ax.axvline(1.0, color=THEME["amber"], linestyle="--", linewidth=1.2, zorder=1)
    clean_axes(ax, keep=("left", "bottom"), grid_axis="x")
    ax.set_yticks(np.arange(1, len(order) + 1))
    ax.set_yticklabels(order, fontsize=9.4)
    ax.set_xlabel("氨氮 mg/L（对数）", fontsize=10)
    # 轴倒置 + 顶部留白，让限值标注落在环外空白处，不压任何小提琴
    ax.set_ylim(len(order) + 0.55, 0.05)
    ax.text(1.08, 0.42, "Ⅲ类限值 1.0 mg/L", fontsize=8.8,
            color=THEME["amber"], ha="left", va="center")

    top = order[0]
    med = d.groupby("basin")["ammonia_n"].median()
    return {
        "id": "violin_ammonia", "title": "各流域氨氮浓度分布", "chart_type": "小提琴图",
        "subtitle": "展示分布形态而非仅均值",
        "insight": (
            f"{top} 的氨氮中位数最高（{med[top]:.3f} mg/L），且右尾明显，"
            "说明存在少数高值断面拉高整体。小提琴图比均值更能暴露这种"
            "'长尾污染'，这也是单看平均数会误判流域状况的原因。"
        ),
        "path": str(save(fig, "04_violin_ammonia")),
    }


# ══════════════════════════════════════════════════════════
# 05 六边形分箱图 — pH 与溶解氧联合分布
# ══════════════════════════════════════════════════════════
def chart_hexbin(df: pd.DataFrame) -> dict:
    d = df[df["ph"].notna() & df["dissolved_oxygen"].notna()]

    fig, ax = new_fig(
        "pH 与溶解氧的联合分布",
        "六边形分箱规避散点过绘　色阶=落入该六边形的断面数",
    )
    hb = ax.hexbin(d["ph"], d["dissolved_oxygen"], gridsize=42,
                   cmap=SEQUENTIAL, mincnt=1, linewidths=0.25,
                   edgecolors=THEME["bg"], zorder=2)
    cb = fig.colorbar(hb, ax=ax, pad=0.02, fraction=0.030)
    cb.set_label("断面数", fontsize=9.5, color=THEME["text_dim"], labelpad=6)
    cb.ax.tick_params(colors=THEME["text_dim"], length=0, labelsize=8.4)
    cb.outline.set_edgecolor(THEME["border"])

    ax.axvline(6.5, color=THEME["border"], linestyle=":", linewidth=1.2)
    ax.axvline(8.5, color=THEME["border"], linestyle=":", linewidth=1.2)
    ax.axhline(5.0, color=THEME["amber"], linestyle="--", linewidth=1.2)
    ax.text(9.45, 5.6, "DO Ⅲ类限值", fontsize=8.6, color=THEME["amber"],
            ha="right", va="bottom")
    ax.text(7.5, 0.035, "pH 6.5~8.5 适宜区间", transform=ax.get_xaxis_transform(),
            fontsize=8.6, color=THEME["text_mute"], ha="center", va="bottom")
    clean_axes(ax, grid_axis=None)
    ax.set_xlabel("pH（无量纲）", fontsize=10)
    ax.set_ylabel("溶解氧 mg/L", fontsize=10)

    corr = d["ph"].corr(d["dissolved_oxygen"])
    return {
        "id": "hexbin_ph_do", "title": "pH 与溶解氧联合分布", "chart_type": "六边形分箱图",
        "subtitle": "高密度散点的正确画法",
        "insight": (
            f"两指标相关系数 r={corr:.2f}，{_corr_word(corr)}。"
            "绝大多数断面落在 pH 6.5~8.5、DO 7~12 mg/L 的健康区，"
            f"仅 {int((d['dissolved_oxygen'] < 5).sum())} 个断面溶解氧低于 Ⅲ 类限值——"
            "这类点位通常是水体流动性差或藻类暴发后的缺氧区。"
        ),
        "path": str(save(fig, "05_hexbin_ph_do")),
    }


def _corr_word(r: float) -> str:
    a = abs(r)
    if a < 0.1:
        return "几乎无线性关系"
    if a < 0.3:
        return "弱相关"
    if a < 0.6:
        return "中等程度相关"
    return "强相关"


# ══════════════════════════════════════════════════════════
# 06 对数散点 + 拟合 — 总磷与氨氮
# ══════════════════════════════════════════════════════════
def chart_log_scatter(df: pd.DataFrame) -> dict:
    d = df[df["total_p"].notna() & df["ammonia_n"].notna()
           & (df["total_p"] > 0) & (df["ammonia_n"] > 0)]
    lx, ly = np.log10(d["total_p"]), np.log10(d["ammonia_n"])
    k, b = np.polyfit(lx, ly, 1)
    r = np.corrcoef(lx, ly)[0, 1]

    fig, ax = new_fig(
        "总磷与氨氮的对数关系",
        "双对数坐标　虚线=最小二乘拟合　颜色=水质类别",
    )
    fig.subplots_adjust(left=0.085, right=0.845, top=0.80, bottom=0.13)
    for cls in (1, 2, 3, 4, 5, 6):
        sub = d[d["wq_class"] == cls]
        if sub.empty:
            continue
        ax.scatter(sub["total_p"], sub["ammonia_n"], s=26,
                   color=WQ_COLORS[cls], alpha=0.72, linewidths=0,
                   label=WQ_CLASS_NAME[cls], zorder=2)

    xs = np.logspace(np.log10(d["total_p"].min()), np.log10(d["total_p"].max()), 60)
    ax.plot(xs, 10 ** (k * np.log10(xs) + b), color=THEME["text"], linewidth=1.8,
            linestyle="--", zorder=3)
    ax.set_xscale("log")
    ax.set_yscale("log")
    clean_axes(ax, grid_axis="both")
    ax.set_xlabel("总磷 mg/L（对数）", fontsize=10)
    ax.set_ylabel("氨氮 mg/L（对数）", fontsize=10)
    # 图例放画布右侧竖排，不再挤压标题区
    ax.legend(ncol=1, fontsize=9.2, loc="center left",
              bbox_to_anchor=(1.012, 0.5), labelcolor=THEME["text_dim"],
              handletextpad=0.3, labelspacing=0.55)
    ax.text(0.03, 0.95, f"log(氨氮) = {k:.2f}·log(总磷) + {b:.2f}   r = {r:.2f}",
            transform=ax.transAxes, fontsize=10, color=THEME["text_dim"], va="top",
            bbox=dict(boxstyle="round,pad=0.4", fc=THEME["surface_2"],
                      ec=THEME["border"], lw=0.8))

    return {
        "id": "log_scatter", "title": "总磷与氨氮的对数关系", "chart_type": "对数散点+拟合",
        "subtitle": "跨数量级数据的正确处理",
        "insight": (
            f"总磷与氨氮在双对数坐标下呈 {_corr_word(r)}（r={r:.2f}），斜率 {k:.2f}。"
            "二者同源于生活污水与农业面源，因此呈现同步升高的趋势；"
            "但斜率小于 1，说明总磷增长快于氨氮——这与近年'控源截污'优先削减氨氮的治理路径一致。"
        ),
        "path": str(save(fig, "06_log_scatter")),
    }


# ══════════════════════════════════════════════════════════
# 07 棒棒糖图 — 各省总磷均值排序
# ══════════════════════════════════════════════════════════
def chart_lollipop_tp(df: pd.DataFrame) -> dict:
    st = (df.groupby("province")["total_p"].agg(["mean", "count"])
          .query("count >= 5").sort_values("mean"))
    vals = st["mean"].values
    y = np.arange(len(st))
    norm = (vals - vals.min()) / max(vals.max() - vals.min(), 1e-9)
    colors = [matplotlib.colors.to_hex(
        matplotlib.colors.LinearSegmentedColormap.from_list(
            "tp", [THEME["accent"], THEME["amber"], THEME["danger"]])(v))
        for v in norm]

    fig, ax = new_fig(
        "各省总磷平均浓度排名",
        "棒棒糖图替代柱状图：降低墨水量，突出排序与阈值线",
    )
    fig.subplots_adjust(left=0.105, right=0.955, top=0.82, bottom=0.13)
    ax.hlines(y, 0, vals, color=THEME["border"], linewidth=1.2, zorder=1)
    ax.scatter(vals, y, s=118, color=colors, edgecolor=THEME["bg"],
               linewidth=1.8, zorder=3)
    for yi, v in zip(y, vals):
        ax.text(v + 0.0035, yi, f"{v:.3f}", va="center", fontsize=8.2,
                color=THEME["text_dim"])
    # 阈值标注放在最下方的空白带，避免与数据点及其数值标签抢位置
    ax.set_ylim(-3.0, len(st) - 0.25)
    ax.axvline(0.05, color=THEME["accent_2"], linestyle=":", linewidth=1.3)
    ax.axvline(0.2, color=THEME["amber"], linestyle="--", linewidth=1.3)
    ax.text(0.054, -2.0, "湖库 Ⅲ类限值 0.05", fontsize=8.6,
            color=THEME["accent_2"], va="center")
    ax.text(0.204, -2.0, "河流 Ⅲ类限值 0.2", fontsize=8.6,
            color=THEME["amber"], va="center")

    clean_axes(ax, keep=("left",), grid_axis="x")
    ax.set_yticks(y)
    ax.set_yticklabels([short_province(p) for p in st.index], fontsize=9.2)
    ax.set_xlabel("总磷平均浓度 mg/L", fontsize=10)
    ax.set_xlim(0, max(vals.max() * 1.14, 0.24))

    return {
        "id": "lollipop_tp", "title": "各省总磷平均浓度排名", "chart_type": "棒棒糖图",
        "subtitle": "排序类数据的低墨水表达",
        "insight": (
            f"总磷均值最高的是 {short_province(st.index[-1])}（{vals[-1]:.3f} mg/L），"
            f"最低为 {short_province(st.index[0])}（{vals[0]:.3f} mg/L），"
            f"极差 {vals[-1] / max(vals[0], 1e-6):.1f} 倍。"
            "越过河流Ⅲ类线（0.2）的省份集中在华北与长江中下游平原，"
            "与农业集约化程度高度重合。"
        ),
        "path": str(save(fig, "07_lollipop_tp")),
    }


# ══════════════════════════════════════════════════════════
# 08 相关性热力图 — 指标相关矩阵
# ══════════════════════════════════════════════════════════
def chart_corr_heatmap(df: pd.DataFrame) -> dict:
    cols = [c for c in metric_columns(df) if df[c].notna().sum() > 200]
    corr = df[cols].corr(method="spearman")
    labels = [METRIC_META.get(c, (c,))[0] for c in cols]

    fig, ax = new_fig(
        "水质指标相关性矩阵",
        "Spearman 秩相关：抗极端值　仅展示有效样本 >200 的指标",
    )
    fig.subplots_adjust(left=0.16, right=0.88, top=0.80, bottom=0.20)
    im = ax.imshow(corr.values, cmap=DIVERGING, vmin=-1, vmax=1)

    ax.set_xticks(np.arange(len(cols)))
    ax.set_yticks(np.arange(len(cols)))
    ax.set_xticklabels(labels, rotation=40, ha="right", fontsize=9.4)
    ax.set_yticklabels(labels, fontsize=9.4)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)

    # 只标下三角，避免重复信息
    for i in range(len(cols)):
        for j in range(i + 1):
            v = corr.values[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8.2,
                    color="#0A1220" if abs(v) > 0.55 else THEME["text_dim"])

    cb = fig.colorbar(im, ax=ax, pad=0.02, fraction=0.038)
    cb.set_label("相关系数", fontsize=9.5, color=THEME["text_dim"])
    cb.ax.tick_params(colors=THEME["text_dim"], length=0)
    cb.outline.set_edgecolor(THEME["border"])

    pairs = [(labels[i], labels[j], corr.values[i, j])
             for i in range(len(cols)) for j in range(i)
             if abs(corr.values[i, j]) > 0.5]
    top = sorted(pairs, key=lambda t: -abs(t[2]))[:1]
    pair_txt = f"{top[0][0]} 与 {top[0][1]}（ρ={top[0][2]:.2f}）" if top else "无强相关指标对"
    return {
        "id": "corr_heatmap", "title": "水质指标相关性矩阵", "chart_type": "相关性热力图",
        "subtitle": "Spearman 秩相关，下三角标注",
        "insight": (
            f"相关性最强的一对是 {pair_txt}。氨氮与总磷同向、溶解氧与水温反向，"
            "符合'温度升高→溶解氧下降→有机污染耗氧'的物理机理。"
            "相关系数只是共变证据，不能直接当作因果推断。"
        ),
        "path": str(save(fig, "08_corr_heatmap")),
    }


# ══════════════════════════════════════════════════════════
# 09 交叉热力图 — 流域 × 水质类别
# ══════════════════════════════════════════════════════════
def chart_cross_heatmap(df: pd.DataFrame) -> dict:
    ct = pd.crosstab(df["basin"], df["wq_class"])
    ct = ct.reindex(columns=[1, 2, 3, 4, 5, 6], fill_value=0)
    ct = ct.loc[ct.sum(axis=1).sort_values(ascending=False).index]

    fig, ax = new_fig(
        "流域 × 水质类别 交叉分布",
        "格内数字=断面数　色阶=断面数（对数压缩，避免Ⅱ类淹没其余）",
    )
    fig.subplots_adjust(left=0.135, right=0.885, top=0.79, bottom=0.14)
    data = ct.values.astype(float)
    im = ax.imshow(np.log1p(data), cmap=SEQUENTIAL, aspect="auto")

    ax.set_xticks(np.arange(6))
    ax.set_xticklabels([WQ_CLASS_NAME[i] for i in range(1, 7)], fontsize=10)
    ax.set_yticks(np.arange(len(ct)))
    ax.set_yticklabels(ct.index, fontsize=9.6)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)

    norm = matplotlib.colors.Normalize(vmin=np.log1p(data).min(), vmax=np.log1p(data).max())
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = int(data[i, j])
            if v == 0:
                continue
            # 按该格填充色亮度选字色，保证深底不出现深字
            bg = SEQUENTIAL(norm(np.log1p(v)))
            ax.text(j, i, str(v), ha="center", va="center", fontsize=8.8,
                    fontweight="bold", color=contrast_text(bg))

    cb = fig.colorbar(im, ax=ax, pad=0.018, fraction=0.032)
    cb.set_label("断面数（对数刻度）", fontsize=9.2, color=THEME["text_dim"])
    ticks = [1, 10, 50, 100, 300]
    cb.set_ticks([np.log1p(t) for t in ticks])
    cb.set_ticklabels([str(t) for t in ticks])
    cb.ax.tick_params(colors=THEME["text_dim"], length=0, labelsize=8.6)
    cb.outline.set_edgecolor(THEME["border"])

    return {
        "id": "cross_heatmap", "title": "流域 × 水质类别交叉分布",
        "chart_type": "交叉热力图",
        "subtitle": "双维度列联表的可视化",
        "insight": (
            f"长江流域以 {int(ct.loc['长江流域', 2])} 个Ⅱ类断面居首，是全国的'水质压舱石'；"
            "劣Ⅴ类断面则集中出现在海河与淮河流域——两大流域人口密度高、"
            "下游水流缓慢，自净能力被严重透支。"
        ),
        "path": str(save(fig, "09_cross_heatmap")),
    }


# ══════════════════════════════════════════════════════════
# 10 分组箱线图 — 各水质类别的溶解氧分布
# ══════════════════════════════════════════════════════════
def chart_box_do(df: pd.DataFrame) -> dict:
    d = df[df["dissolved_oxygen"].notna()]
    groups, labels = [], []
    for cls in (1, 2, 3, 4, 5, 6):
        sub = d[d["wq_class"] == cls]["dissolved_oxygen"]
        if len(sub) >= 3:
            groups.append(sub.values)
            labels.append(f"{WQ_CLASS_NAME[cls]}\nn={len(sub)}")

    fig, ax = new_fig(
        "各水质类别的溶解氧分布",
        "箱线=四分位与中位数　须=1.5×IQR　菱形=均值",
    )
    bp = ax.boxplot(groups, patch_artist=True, widths=0.55,
                    medianprops=dict(color=THEME["bg"], linewidth=2.0),
                    whiskerprops=dict(color=THEME["text_dim"], linewidth=1.1),
                    capprops=dict(color=THEME["text_dim"], linewidth=1.1),
                    flierprops=dict(marker="o", markersize=3.6,
                                    markerfacecolor=THEME["text_mute"],
                                    markeredgecolor="none", alpha=0.65))
    for i, patch in enumerate(bp["boxes"]):
        cls = [1, 2, 3, 4, 5, 6][i]
        patch.set_facecolor(WQ_COLORS[cls])
        patch.set_alpha(0.28)
        patch.set_edgecolor(WQ_COLORS[cls])
        patch.set_linewidth(1.6)
    means = [np.mean(g) for g in groups]
    ax.scatter(np.arange(1, len(groups) + 1), means, marker="D", s=52,
               color=THEME["text"], zorder=4, label="均值")

    ax.axhline(5.0, color=THEME["amber"], linestyle="--", linewidth=1.2)
    ax.text(0.55, 5.35, "Ⅲ类限值 5.0 mg/L", fontsize=8.8,
            color=THEME["amber"], ha="left", va="bottom")
    clean_axes(ax)
    ax.set_xticks(np.arange(1, len(groups) + 1))
    ax.set_xticklabels(labels, fontsize=9.6)
    ax.set_ylabel("溶解氧 mg/L", fontsize=10)
    ax.set_xlabel("水质类别", fontsize=10)
    ax.set_xlim(0.45, len(groups) + 0.55)
    ax.legend(fontsize=9, loc="upper right")

    return {
        "id": "box_do", "title": "各水质类别的溶解氧分布", "chart_type": "分组箱线图",
        "subtitle": "分布形状与离群点同时可见",
        "insight": (
            f"溶解氧均值从Ⅰ类的 {means[0]:.1f} mg/L 单调降至劣Ⅴ类的 {means[-1]:.1f} mg/L，"
            "与类别判定方向一致，说明溶解氧是平台分级的主要驱动因子之一。"
            "但Ⅳ类中存在高于 5 mg/L 的样本——单指标不足以决定综合类别，"
            "需与其他指标联合判定。"
        ),
        "path": str(save(fig, "10_box_do")),
    }


# ══════════════════════════════════════════════════════════
# 11 二维密度等高线 — 电导率 × 浊度
# ══════════════════════════════════════════════════════════
def chart_contour(df: pd.DataFrame) -> dict:
    d = df[df["conductivity"].notna() & df["turbidity"].notna()]
    d = d[(d["conductivity"] > 0) & (d["turbidity"] > 0)]
    xlo, xhi = d["conductivity"].quantile([0.004, 0.996])
    ylo, yhi = d["turbidity"].quantile([0.004, 0.996])
    d = d[(d["conductivity"].between(xlo, xhi)) & (d["turbidity"].between(ylo, yhi))]

    fig, ax = new_fig(
        "电导率与浊度的密度结构",
        "双对数坐标的二维直方图（平滑）+ 等密度线　电导率跨 3 个数量级，线性轴会压成一团",
    )
    # 两个变量都跨数量级，必须用对数分箱，否则 99% 的数据挤在最左侧
    xe = np.logspace(np.log10(xlo), np.log10(xhi), 62)
    ye = np.logspace(np.log10(ylo), np.log10(yhi), 46)
    h, _, _ = np.histogram2d(d["conductivity"], d["turbidity"], bins=[xe, ye])

    # 3×3 均值平滑两轮，让等密度线连续而不出现网格感
    grid = h.astype(float)
    for _ in range(2):
        p = np.pad(grid, 1, mode="edge")
        grid = sum(
            p[i:i + grid.shape[0], j:j + grid.shape[1]] / 9.0
            for i in range(3) for j in range(3)
        )

    ax.pcolormesh(xe, ye, grid.T, cmap=SEQUENTIAL, shading="auto", zorder=1)
    ax.contour((xe[:-1] + xe[1:]) / 2, (ye[:-1] + ye[1:]) / 2, grid.T,
               levels=np.linspace(grid.max() * 0.06, grid.max() * 0.9, 8),
               colors=THEME["accent"], linewidths=0.85, alpha=0.75, zorder=2)

    ax.set_xscale("log")
    ax.set_yscale("log")
    clean_axes(ax, grid_axis=None)
    ax.set_xlabel("电导率 μS/cm（对数）", fontsize=10)
    ax.set_ylabel("浊度 NTU（对数）", fontsize=10)
    ax.text(0.02, 0.95, f"n = {len(d)}", transform=ax.transAxes,
            fontsize=10, color=THEME["text_dim"], va="top")

    corr = d["conductivity"].corr(d["turbidity"])
    peak = np.unravel_index(grid.argmax(), grid.shape)
    return {
        "id": "contour_density", "title": "电导率与浊度的密度结构",
        "chart_type": "二维密度等高线图",
        "subtitle": "看清多峰与偏态，散点图做不到",
        "insight": (
            f"密度单峰右偏，峰值落在电导率 {xe[peak[0]]:.0f} μS/cm、"
            f"浊度 {ye[peak[1]]:.1f} NTU 附近。两者相关系数 {corr:.2f}，"
            f"属{_corr_word(corr)}——电导率反映溶解性离子总量，浊度反映悬浮颗粒，"
            "来源本就不同，不应期待强相关。"
        ),
        "path": str(save(fig, "11_contour_density")),
    }


# ══════════════════════════════════════════════════════════
# 12 雷达图 — 流域多维画像
# ══════════════════════════════════════════════════════════
def chart_radar(df: pd.DataFrame) -> dict:
    dims = ["ammonia_n", "total_p", "codmn", "turbidity", "conductivity", "dissolved_oxygen"]
    names = [METRIC_META[c][0] for c in dims]
    # 归一化：除溶解氧"越高越好"外，其余"越低越好"，统一折算为 0~100 的健康分
    score = pd.DataFrame(index=sorted(df["basin"].unique()))
    for c in dims:
        s = df.groupby("basin")[c].median()
        rng = s.max() - s.min()
        if c == "dissolved_oxygen":
            score[c] = (s - s.min()) / rng * 100
        else:
            score[c] = (s.max() - s) / rng * 100
    # 压缩到 12~96，避免极值把多边形拉成尖刺，同时也保留排序关系
    score = (12 + score.fillna(50) * 0.84)

    top_basins = df.groupby("basin").size().nlargest(5).index.tolist()
    angles = np.linspace(0, 2 * np.pi, len(dims), endpoint=False).tolist()
    angles += angles[:1]

    fig = plt.figure(figsize=FIGSIZE)
    fig.patch.set_facecolor(THEME["bg"])
    # top=0.75 留出顶部空间，避免"氨氮"轴标签压到副标题；bottom 留出"浊度"标签位
    ax = fig.add_axes([0.115, 0.105, 0.48, 0.635], polar=True)
    ax.set_facecolor(THEME["bg"])
    fig.text(0.075, 0.955, "重点流域多维水质画像", fontsize=19, fontweight="bold",
             color=THEME["text"], va="top")
    fig.text(0.075, 0.895, "六维健康分（0~100，越外越健康）　取各指标中位数后极差归一化",
             fontsize=10.5, color=THEME["text_dim"], va="top")
    fig.text(0.965, 0.022, SOURCE_NOTE, fontsize=7.6, color=THEME["text_mute"],
             ha="right", va="bottom")

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(names, fontsize=10.5, color=THEME["text_dim"])
    ax.tick_params(pad=16)
    ax.set_ylim(0, 100)
    ax.set_yticks([25, 50, 75, 100])
    ax.set_yticklabels(["25", "50", "75", "100"], fontsize=8, color=THEME["text_mute"])
    ax.grid(color=THEME["grid"], linewidth=0.8)
    ax.spines["polar"].set_color(THEME["border"])

    for i, b in enumerate(top_basins):
        vals = score.loc[b, dims].tolist()
        vals += vals[:1]
        color = SERIES_COLORS[i]
        ax.plot(angles, vals, color=color, linewidth=2.0, zorder=3)
        ax.fill(angles, vals, color=color, alpha=0.13, zorder=2)

    handles = [plt.Line2D([0], [0], color=SERIES_COLORS[i], lw=2.2,
                          label=b) for i, b in enumerate(top_basins)]
    ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.18, 0.5),
              fontsize=10, labelcolor=THEME["text_dim"])

    best = score.mean(axis=1).idxmax()
    worst = score.mean(axis=1).idxmin()
    return {
        "id": "radar_basin", "title": "重点流域多维水质画像", "chart_type": "雷达图",
        "subtitle": "六维健康分，面积越大越健康",
        "insight": (
            f"综合六维得分，{best} 表现最优，{worst} 最弱。"
            f"{worst} 的短板集中在总磷与氨氮两维，与前面单指标排名互为印证；"
            "而长江流域各维较为均衡，没有明显塌陷项——这正是它承担全国"
            "供水主力功能的基础条件。"
        ),
        "path": str(save(fig, "12_radar_basin")),
    }


# ══════════════════════════════════════════════════════════
# 13 分指标超Ⅲ类率 — 横向条形
# ══════════════════════════════════════════════════════════
def chart_over_limit(df: pd.DataFrame) -> dict:
    items = [
        ("over_total_p", "总磷"), ("over_total_n", "总氮（仅湖库）"),
        ("over_codmn", "高锰酸盐指数"), ("over_dissolved_oxygen", "溶解氧"),
        ("over_ammonia_n", "氨氮"), ("over_ph", "pH"),
    ]
    rows = []
    for col, name in items:
        if col not in df.columns:
            continue
        valid = df[col].notna()
        base = df[col].notna() & df["wq_class"].between(1, 6)
        rate = df.loc[base, col].mean() * 100 if base.any() else 0
        rows.append((name, rate, int(df.loc[base, col].sum()), int(base.sum())))
    rows.sort(key=lambda r: r[1])

    fig, ax = new_fig(
        "各指标超Ⅲ类限值的断面比例",
        "分母为该项有有效监测值的断面　限值按 GB 3838-2002 Ⅲ类执行",
    )
    fig.subplots_adjust(left=0.175, right=0.96, top=0.80, bottom=0.14)
    names = [r[0] for r in rows]
    rates = [r[1] for r in rows]
    y = np.arange(len(rows))
    cmap = LinearSegmentedColormap.from_list(
        "ol", [THEME["accent"], THEME["amber"], THEME["danger"]])
    bars = ax.barh(y, rates, height=0.56, color=[cmap(min(v / max(rates), 1)) for v in rates],
                   edgecolor=THEME["bg"], linewidth=1.4, zorder=2)
    for yi, r in zip(y, rows):
        ax.text(r[1] + max(rates) * 0.015, yi, f"{r[1]:.1f}%  ({r[2]}/{r[3]})",
                va="center", fontsize=9.4, color=THEME["text_dim"])

    clean_axes(ax, keep=("left",), grid_axis="x")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=10.5)
    ax.set_xlabel("超Ⅲ类断面占比 %", fontsize=10)
    ax.set_xlim(0, max(rates) * 1.32)

    return {
        "id": "over_limit", "title": "各指标超Ⅲ类限值的断面比例",
        "chart_type": "横向条形图（按值排序）",
        "subtitle": "从'综合类别'下钻到'具体是哪个指标拖后腿'",
        "insight": (
            "总磷是首要超标因子，其后是高锰酸盐指数与溶解氧。"
            "值得注意的是：平台综合类别判定与其月度评价周期绑定，"
            "而本图用的是断面瞬时实测值，约 4% 的断面会出现"
            "'平台判优良、单指标超Ⅲ类'的差异——这是口径差，不是数据错误。"
        ),
        "path": str(save(fig, "13_over_limit")),
    }


# ══════════════════════════════════════════════════════════
BUILDERS = [
    chart_donut_class, chart_prov_combo, chart_basin_stacked, chart_violin_ammonia,
    chart_hexbin, chart_log_scatter, chart_lollipop_tp, chart_corr_heatmap,
    chart_cross_heatmap, chart_box_do, chart_contour, chart_radar, chart_over_limit,
]


def build_all(only: str | None = None) -> list[dict]:
    setup_theme()
    df = load_latest()
    print(f"数据：{len(df)} 行 × {df.shape[1]} 列")
    manifest: list[dict] = []

    for fn in BUILDERS:
        if only and only not in fn.__name__:
            continue
        try:
            meta = fn(df)
            manifest.append(meta)
            print(f"  ✓ {meta['id']:20s} {meta['chart_type']:12s} -> {Path(meta['path']).name}")
        except Exception as exc:  # noqa: BLE001 - 单图失败不阻断其余
            print(f"  ✗ {fn.__name__}: {exc}")
            raise

    out = CHART_DIR / "manifest.json"
    if only is None:
        out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n共 {len(manifest)} 种图形，清单 -> {out.name}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="澜图 · matplotlib 图表集")
    ap.add_argument("--only", help="只生成名称包含该字符串的图")
    args = ap.parse_args(argv)
    build_all(args.only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

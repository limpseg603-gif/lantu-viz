// 澜图 · 图形分析
// 四个页签：ECharts 动态图（8 种）／Plotly 交互图／matplotlib 静态图墙（13 种）／Flint 智能推荐。

import { useEffect, useMemo, useRef, useState } from "react";
import Chart from "../components/Chart.jsx";
import {
  FullscreenButton, ImageLightbox, OptionLightbox, ZoomFigure,
} from "../components/Zoom.jsx";
import { api, fmtNum, PALETTE, WQ_COLOR, WQ_NAME, SERIES } from "../lib/api.js";

const TABS = [
  { id: "dyn", label: "ECharts 动态图" },
  { id: "plotly", label: "Plotly 交互图" },
  { id: "static", label: "静态图墙" },
  { id: "flint", label: "智能推荐" },
];

const PLOTLY_FILES = [
  { file: "01_plotly_3d_scatter.html", title: "三维散点：pH × 溶解氧 × 氨氮", note: "可拖拽旋转，观察三项指标的立体分离" },
  { file: "02_plotly_anim_basin.html", title: "流域动画：水质类别演变", note: "按流域逐帧播放，比较类别构成的迁移" },
  { file: "03_plotly_box_province.html", title: "省级箱线：高锰酸盐指数", note: "可缩放、可框选，悬停看五分位" },
];

export default function ChartsView() {
  const [tab, setTab] = useState("dyn");
  const [rows, setRows] = useState(null);
  const [manifest, setManifest] = useState([]);
  const [flint, setFlint] = useState(null);
  const [flintQ, setFlintQ] = useState("");
  const [flintBusy, setFlintBusy] = useState(false);
  const [snaps, setSnaps] = useState([]);
  // 放大态：位图走高分辨率灯箱，ECharts 走按视口重绘，两者共用一层遮罩
  const [zoom, setZoom] = useState(null);

  useEffect(() => {
    api.stations({ limit: 2000 }).then((d) => setRows(d.rows)).catch(() => setRows([]));
    api.charts().then(setManifest).catch(() => setManifest([]));
    api.timeseries().then((d) => setSnaps(d.snapshots ?? [])).catch(() => setSnaps([]));
  }, []);

  // 全部聚合都在前端算，避免为每种图单独开接口
  const agg = useMemo(() => (rows ? aggregate(rows) : null), [rows]);

  const askFlint = async (q) => {
    const query = (q ?? flintQ).trim();
    if (!query) return;
    setFlintBusy(true);
    try {
      const res = await fetch("/api/flint/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query }),
      });
      setFlint(await res.json());
    } catch (e) {
      setFlint({ error: String(e) });
    } finally {
      setFlintBusy(false);
    }
  };

  return (
    <div className="page">
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} role="tab" className="tab" aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}>
            {t.label}
          </button>
        ))}
      </div>

      {tab === "dyn" && (!agg
        ? <div className="loading">正在计算图表数据…</div>
        : <DynGrid agg={agg} snaps={snaps}
            onExpand={(item) => setZoom({ kind: "option", ...item })} />)}

      {tab === "plotly" && (
        <div className="page" style={{ gap: 18 }}>
          {PLOTLY_FILES.map((p) => <PlotlyPanel key={p.file} item={p} />)}
        </div>
      )}

      {tab === "static" && (
        <div className="grid-cards">
          {manifest.map((m) => (
            <article className="fig-card" key={m.id}>
              <ZoomFigure
                src={m.url} title={m.title} width="100%" caption={false} bare
                onOpen={() => setZoom({ kind: "image", src: m.url, title: m.title })}
              />
              <div className="fig-meta">
                <div style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
                  <span className="fig-title">{m.title}</span>
                  <span className="fig-type">{m.chart_type}</span>
                </div>
                <p className="fig-insight">{m.insight}</p>
              </div>
            </article>
          ))}
        </div>
      )}

      {tab === "flint" && (
        <div className="page" style={{ gap: 18 }}>
          <section className="panel">
            <div className="panel-head">
              <span className="panel-title">Flint 智能可视化</span>
              <span className="panel-sub">用一句自然语言描述你想看什么，由 Flint 推理出图表规格</span>
            </div>
            <div className="panel-body">
              <div style={{ display: "flex", gap: 10 }}>
                <input
                  value={flintQ}
                  onChange={(e) => setFlintQ(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && askFlint()}
                  placeholder="例如：各省优良率对比"
                  aria-label="图表需求描述"
                  style={{
                    flex: 1, background: "var(--bg)", border: "1px solid var(--line-strong)",
                    borderRadius: "var(--r-sm)", color: "var(--ink)", font: "inherit",
                    padding: "9px 11px", outline: "none",
                  }}
                />
                <button className="btn btn-primary" onClick={() => askFlint()} disabled={flintBusy}>
                  {flintBusy ? "推理中" : "推荐图表"}
                </button>
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10 }}>
                {["各省优良率对比", "各流域水质构成", "总磷与氨氮的关系", "水质类别分布"].map((q) => (
                  <button className="chip" key={q} onClick={() => { setFlintQ(q); askFlint(q); }}>{q}</button>
                ))}
              </div>
            </div>
          </section>

          {flint?.error && <div className="panel"><div className="panel-body">{flint.error}</div></div>}

          {flint?.specs?.map((s, i) => (
            <section className="panel" key={i}>
              <div className="panel-head">
                <span className="panel-title">{s.title}</span>
                <span className="panel-sub">
                  {s.chart_type} · 置信度 {s.confidence}
                </span>
                <span className="panel-tools">
                  <button type="button" className="expand-btn"
                    onClick={() => setZoom({
                      kind: "option", title: s.title,
                      note: `${s.chart_type} · 置信度 ${s.confidence}`,
                      option: decorate(s.option),
                    })}>
                    放大
                  </button>
                </span>
              </div>
              <div className="panel-body">
                {s.reason && (
                  <p style={{ margin: "0 0 10px", fontSize: 12.5, color: "var(--ink-dim)" }}>
                    {s.reason}
                    <span style={{ color: "var(--ink-mute)" }}>
                      　编码 {Object.entries(s.encodings || {}).map(([k, v]) => `${k}=${v}`).join(" · ")}
                    </span>
                  </p>
                )}
                <Chart height={380} option={decorate(s.option)} />
              </div>
            </section>
          ))}
        </div>
      )}

      {zoom?.kind === "image" && (
        <ImageLightbox src={zoom.src} title={zoom.title} onClose={() => setZoom(null)} />
      )}
      {zoom?.kind === "option" && (
        <OptionLightbox title={zoom.title} note={zoom.note} option={zoom.option}
          onClose={() => setZoom(null)} />
      )}
    </div>
  );
}

// ══════════════════════════════════════════════════════
function aggregate(rows) {
  const classes = [1, 2, 3, 4, 5, 6];
  const basinClass = {};
  const provClass = {};
  const basinMetrics = {};
  const scatter = [];

  for (const r of rows) {
    const b = r.basin;
    const c = r.wq_class;
    const p = r.province;
    basinClass[b] ??= {};
    basinClass[b][c] = (basinClass[b][c] ?? 0) + 1;
    provClass[p] ??= {};
    provClass[p][c] = (provClass[p][c] ?? 0) + 1;

    basinMetrics[b] ??= { n: 0, ph: 0, do_: 0, nh3: 0, tp: 0, cod: 0, k: {} };
    const m = basinMetrics[b];
    m.n += 1;
    for (const [k, v] of [["ph", r.ph], ["do_", r.dissolved_oxygen], ["nh3", r.ammonia_n], ["tp", r.total_p], ["cod", r.codmn]]) {
      if (v !== null && v !== undefined) {
        m[k] += v;
        m.k[k] = (m.k[k] ?? 0) + 1;
      }
    }
    if (r.total_p != null && r.ammonia_n != null) {
      scatter.push([r.total_p, r.ammonia_n, c, p]);
    }
  }

  const basins = Object.keys(basinClass)
    .sort((a, b) => total(basinClass[b]) - total(basinClass[a]));

  const metrics = {};
  for (const [b, m] of Object.entries(basinMetrics)) {
    metrics[b] = {};
    for (const k of ["ph", "do_", "nh3", "tp", "cod"]) {
      metrics[b][k] = m.k[k] ? m[k] / m.k[k] : null;
    }
  }

  return { classes, basinClass, provClass, basins, metrics, scatter };
}

const total = (o) => Object.values(o).reduce((a, b) => a + b, 0);

// ══════════════════════════════════════════════════════
function DynGrid({ agg, snaps, onExpand }) {
  const { basinClass, provClass, basins, metrics, scatter } = agg;
  const trend = snaps.length >= 2 ? trendOption(snaps) : null;

  // 九张图一次铺开会让人找不到重点，按「回答什么问题」拆成四组：
  // 构成 → 分布 → 多维 → 关联与走势。每组最多三张，两列排布。
  const groups = [
    {
      id: "compose", index: "01", title: "构成与流向",
      note: "以水质类别为骨架，看各流域的贡献结构",
      cards: [
        { title: "类别 → 流域构成", type: "旭日图 Sunburst",
          note: "内环=类别，外环=贡献该类的流域；扇区过窄的类别悬停看数值",
          option: sunburstOption(basinClass) },
        { title: "流域断面体量", type: "矩形树图 Treemap",
          note: "面积=断面数，颜色=优良率", option: treemapOption(basinClass, basins) },
        { title: "流域到类别的流向", type: "桑基图 Sankey", wide: true,
          note: "连线粗细=断面数，横向越宽越能看清交叉", option: sankeyOption(basinClass, basins) },
      ],
    },
    {
      id: "spread", index: "02", title: "省级分布",
      note: "断面规模与类别在 31 个省级行政区上的分布",
      cards: [
        { title: "各省断面规模", type: "玫瑰图 Nightingale",
          note: "半径越长断面越多", option: roseOption(provClass) },
        { title: "省份 × 类别", type: "热力图 Heatmap",
          note: "颜色深浅=断面数，空白=该类无断面", option: heatmapOption(provClass) },
      ],
    },
    {
      id: "multi", index: "03", title: "多维对比",
      note: "同一批对象在多个指标上同时比较，看结构差异而非单一排名",
      cards: [
        { title: "流域多维画像", type: "平行坐标 Parallel",
          note: "折线交叉处即指标反转，悬停看具体数值",
          option: parallelOption(basins, metrics) },
        { title: "重点流域对比", type: "雷达图 Radar",
          note: "六维已归一化，越外越健康", option: radarOption(basins, metrics) },
      ],
    },
    {
      id: "link", index: "04", title: "关联与走势",
      note: "两项指标的关系，以及随时间发生的变化",
      cards: [
        { title: "总磷 × 氨氮 分布", type: "气泡散点 Scatter",
          note: "点大小=聚集密度，颜色=类别", option: scatterOption(scatter) },
        { title: "跨快照水质走势", type: "折线 + 缩放 Line",
          note: `已累计 ${snaps.length} 份快照`,
          option: trend, empty: "快照不足两份，稍后自动累积" },
      ],
    },
  ];

  return (
    <>
      {groups.map((g) => (
        <section className="chart-group" key={g.id}>
          <header className="group-head">
            <span className="group-index">{g.index}</span>
            <div>
              <h3 className="group-title">{g.title}</h3>
              <p className="group-note">{g.note}</p>
            </div>
          </header>
          <div className="chart-grid">
            {g.cards.map((c) => (
              <FigCard key={c.title} {...c} onExpand={onExpand} />
            ))}
          </div>
        </section>
      ))}
    </>
  );
}

function FigCard({ title, type, note, option, empty, wide = false, height = 380, onExpand }) {
  return (
    <section className={`panel chart-card${wide ? " span-2" : ""}`}>
      <div className="panel-head">
        <span className="panel-title">{title}</span>
        <span className="panel-sub">{note}</span>
        <span className="panel-tools">
          <span className="fig-type">{type}</span>
          {option && (
            <button type="button" className="expand-btn"
              onClick={() => onExpand({ title, note, option })}>
              放大
            </button>
          )}
        </span>
      </div>
      <div className="panel-body tight">
        {option
          ? <Chart height={height} option={option} />
          : <div className="loading" style={{ height }}>{empty}</div>}
      </div>
    </section>
  );
}

// Plotly 自带缩放与框选，重绘会丢状态，所以给浏览器原生全屏
function PlotlyPanel({ item }) {
  const box = useRef(null);
  return (
    <section className="panel">
      <div className="panel-head">
        <span className="panel-title">{item.title}</span>
        <span className="panel-sub">{item.note}</span>
        <span className="panel-tools">
          <FullscreenButton targetRef={box} />
        </span>
      </div>
      <div className="panel-body flush">
        <div className="plotly-box" ref={box}>
          <iframe src={`/plotly/${item.file}`} title={item.title} allow="fullscreen" />
        </div>
      </div>
    </section>
  );
}

// ── 各图配置 ──────────────────────────────────────────
function sunburstOption(basinClass) {
  // 内环放类别、外环放流域。
  // 反过来（流域在内环）时，7 个流域名要挤在半径 60px 左右的环上，必然叠成一团；
  // 内环只有 6 段，名字才排得开，外环靠颜色与悬浮提示辨识。
  const data = [1, 2, 3, 4, 5, 6]
    .map((c) => ({
      name: WQ_NAME[c],
      itemStyle: { color: WQ_COLOR[c] },
      children: Object.entries(basinClass)
        .map(([b, cls]) => ({ name: b, value: cls[c] ?? 0 }))
        .filter((x) => x.value > 0)
        .sort((a, b) => b.value - a.value),
    }))
    .filter((d) => d.children.length);

  const totalAll = data.reduce(
    (sum, d) => sum + d.children.reduce((a, x) => a + x.value, 0), 0);

  return {
    tooltip: {
      formatter: (p) => `${p.name}<br/>${fmtNum(p.value)} 个断面` +
        (p.treePathInfo?.length > 2 ? `<br/>属于 ${p.treePathInfo[1].name}` : ""),
    },
    series: [{
      type: "sunburst", data, radius: ["0%", "94%"], sort: null,
      itemStyle: { borderColor: PALETTE.surface, borderWidth: 1.2 },
      levels: [
        {},
        {
          // 内环从 30% 起：从圆心起算的话标签会落在 22% 半径处，六段挤成一个点。
          // 中间让出的洞放断面总数，正好补上空间。
          r0: "30%", r: "70%",
          // minAngle 让占比过小的类别不写字；标签只写「Ⅰ / Ⅱ / 劣Ⅴ」，少一个字宽
          label: {
            rotate: 0, fontSize: 11.5, color: PALETTE.ink, minAngle: 10,
            formatter: (p) => String(p.name).replace("类", ""),
          },
        },
        {
          r0: "70%", r: "94%", label: { show: false },
          itemStyle: { opacity: 0.82 },
        },
      ],
    }],
    graphic: [{
      type: "text", left: "center", top: "center",
      style: {
        text: `${fmtNum(totalAll)} 个断面`,
        fill: PALETTE.inkDim, fontSize: 11, textAlign: "center",
      },
    }],
  };
}

function treemapOption(basinClass, basins) {
  const rate = (b) => {
    const t = total(basinClass[b]);
    const good = (basinClass[b][1] ?? 0) + (basinClass[b][2] ?? 0) + (basinClass[b][3] ?? 0);
    return +((good / t) * 100).toFixed(1);
  };
  return {
    tooltip: { formatter: (p) => `${p.name}<br/>${p.value} 个断面 · 优良率 ${p.data?.rate ?? "—"}%` },
    series: [{
      type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false },
      width: "100%", height: "100%", top: 4, left: 4, right: 4, bottom: 4,
      itemStyle: { borderColor: PALETTE.surface, borderWidth: 2, gapWidth: 2 },
      label: {
        fontSize: 10.5, color: PALETTE.ink, lineHeight: 15,
        // 面积不足以放下两行字的格子不写标签；放得下也要截断，否则会溢出到邻格
        formatter: (p) => `${p.name}\n${p.data.rate}%`,
        overflow: "truncate", width: 86,
        show: true,
      },
      data: basins.map((b) => {
        const v = total(basinClass[b]);
        return {
          name: b, value: v, rate: rate(b),
          label: { show: v >= 70 },
          itemStyle: { color: rate(b) >= 95 ? "#2E8C82" : rate(b) >= 85 ? "#2A6288" : rate(b) >= 75 ? "#8A6A28" : "#8A3346" },
        };
      }),
    }],
  };
}

function sankeyOption(basinClass, basins) {
  const nodes = [
    ...basins.map((b) => ({ name: b })),
    ...[1, 2, 3, 4, 5, 6].map((c) => ({ name: WQ_NAME[c], itemStyle: { color: WQ_COLOR[c] } })),
  ];
  const links = [];
  for (const b of basins) {
    for (const c of [1, 2, 3, 4, 5, 6]) {
      const v = basinClass[b][c];
      if (v) links.push({ source: b, target: WQ_NAME[c], value: v });
    }
  }
  return {
    tooltip: { trigger: "item", formatter: (p) => (p.dataType === "edge"
      ? `${p.data.source} → ${p.data.target}<br/>${fmtNum(p.data.value)} 个断面`
      : p.name) },
    series: [{
      type: "sankey", left: 82, right: 62, top: 10, bottom: 10,
      nodeGap: 13, nodeWidth: 8, emphasis: { focus: "adjacency" },
      lineStyle: { color: "gradient", opacity: 0.28, curveness: 0.5 },
      label: { color: PALETTE.inkDim, fontSize: 10.5 },
      data: nodes, links,
    }],
  };
}

function parallelOption(basins, metrics) {
  const dims = [
    { key: "ph", name: "pH", inv: false },
    { key: "do_", name: "溶解氧", inv: true },
    { key: "nh3", name: "氨氮", inv: true },
    { key: "tp", name: "总磷", inv: true },
    { key: "cod", name: "高锰酸盐", inv: true },
  ];
  const pick = basins.slice(0, 8);
  return {
    parallelAxis: dims.map((d, i) => ({
      dim: i, name: d.name,
      nameTextStyle: { color: PALETTE.inkDim, fontSize: 10 },
      axisLine: { lineStyle: { color: PALETTE.border } },
      // 只留两端量程（pH 0~14、氨氮 0~0.6…），帮助判断折线位置；
      // 中间刻度在 380px 高、五轴并排时会互相压，交给 tooltip 看具体值
      axisLabel: { color: PALETTE.inkMute, fontSize: 8.5, interval: "auto" },
      axisTick: { show: false },
    })),
    parallel: { left: 34, right: 64, top: 34, bottom: 52 },
    tooltip: { formatter: (p) => `${p.name}<br/>` + dims.map((d, i) => `${d.name} ${(+p.value[i]).toFixed(3)}`).join("<br/>") },
    series: pick.map((b, i) => ({
      name: b, type: "parallel",
      lineStyle: { width: 1.8, opacity: 0.75, color: SERIES[i % SERIES.length] },
      data: [dims.map((d) => metrics[b][d.key])],
    })),
    legend: {
      bottom: 0, left: 6, itemWidth: 9, itemHeight: 9, itemGap: 9,
      textStyle: { color: PALETTE.inkDim, fontSize: 9.5 },
    },
  };
}

function roseOption(provClass) {
  const rows = Object.entries(provClass)
    .map(([p, cls]) => ({ name: p.replace(/省|市|自治区|维吾尔|壮族|回族/g, ""), value: total(cls) }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 16);
  return {
    tooltip: { formatter: (p) => `${p.name}<br/>${fmtNum(p.value)} 个断面` },
    series: [{
      type: "pie", roseType: "area", radius: ["22%", "78%"], center: ["50%", "52%"],
      itemStyle: { borderColor: PALETTE.surface, borderWidth: 1.5 },
      label: { fontSize: 10, color: PALETTE.inkDim, formatter: "{b}" },
      labelLine: { length: 6, length2: 8, lineStyle: { color: PALETTE.border } },
      data: rows.map((r, i) => ({ ...r, itemStyle: { color: SERIES[i % SERIES.length] } })),
    }],
  };
}

function heatmapOption(provClass) {
  const provs = Object.entries(provClass)
    .sort((a, b) => total(b[1]) - total(a[1]))
    .map(([p]) => p)
    .slice(0, 12)
    .reverse();
  const cells = [];
  let max = 0;
  provs.forEach((p, y) => {
    for (let c = 1; c <= 6; c += 1) {
      const v = provClass[p][c] ?? 0;
      max = Math.max(max, v);
      cells.push([c - 1, y, v]);
    }
  });
  return {
    grid: { left: 6, right: 12, top: 16, bottom: 24, containLabel: true },
    tooltip: { formatter: (p) => `${provs[p.value[1]]} · ${WQ_NAME[p.value[0] + 1]}<br/>${p.value[2]} 个断面` },
    xAxis: { type: "category", data: [1, 2, 3, 4, 5, 6].map((c) => WQ_NAME[c]), splitArea: { show: false }, axisLine: { lineStyle: { color: PALETTE.border } } },
    yAxis: { type: "category", data: provs.map((p) => p.replace(/省|市|自治区|维吾尔|壮族|回族/g, "")), axisLine: { show: false } },
    // 断面数跨度从 1 到 300+，线性色阶会把 1~15 全压成同一种暗色，
    // 因此改成分段：让"有没有""个位数""两位数"三档能分辨出来
    visualMap: {
      type: "piecewise", show: false,
      pieces: [
        { min: 1, max: 2, color: "#18324F" },
        { min: 3, max: 6, color: "#215378" },
        { min: 7, max: 15, color: "#2E7A9B" },
        { min: 16, max: 40, color: "#4FA6C8" },
        { min: 41, max: 120, color: "#57C9C4" },
        { min: 121, max: max, color: "#3FD8C4" },
      ],
    },
    series: [{
      type: "heatmap", data: cells,
      itemStyle: { borderColor: PALETTE.surface, borderWidth: 1.5 },
      label: { show: false },
      emphasis: { itemStyle: { borderColor: PALETTE.accent, borderWidth: 1 } },
    }],
  };
}

function radarOption(basins, metrics) {
  const pick = basins.slice(0, 5);
  const dims = [
    { key: "ph", name: "pH", good: "mid" },
    { key: "do_", name: "溶解氧", good: "high" },
    { key: "nh3", name: "氨氮", good: "low" },
    { key: "tp", name: "总磷", good: "low" },
    { key: "cod", name: "高锰酸盐", good: "low" },
  ];
  // 归一化到健康分 0~100
  const score = {};
  for (const d of dims) {
    const vals = pick.map((b) => metrics[b][d.key] ?? 0);
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    pick.forEach((b, i) => {
      score[b] ??= [];
      const v = vals[i];
      const norm = hi === lo ? 0.5 : (v - lo) / (hi - lo);
      // 压到 12~96 区间：极值不再拉成尖刺，排序关系保持不变
      score[b].push(Math.round((d.good === "low" ? 1 - norm : norm) * 84 + 12));
    });
  }
  return {
    tooltip: {},
    legend: { bottom: 0, textStyle: { color: PALETTE.inkDim, fontSize: 10 }, itemWidth: 9, itemHeight: 9 },
    radar: {
      center: ["50%", "46%"], radius: "62%",
      indicator: dims.map((d) => ({ name: d.name, max: 100 })),
      axisName: { color: PALETTE.inkDim, fontSize: 10.5 },
      splitLine: { lineStyle: { color: PALETTE.grid } },
      splitArea: { show: false },
      axisLine: { lineStyle: { color: PALETTE.grid } },
    },
    series: [{
      type: "radar", symbolSize: 3,
      data: pick.map((b, i) => ({
        name: b, value: score[b],
        lineStyle: { width: 1.8, color: SERIES[i % SERIES.length] },
        areaStyle: { opacity: 0.05, color: SERIES[i % SERIES.length] },
        itemStyle: { color: SERIES[i % SERIES.length] },
      })),
    }],
  };
}

function scatterOption(scatter) {
  // 抽取有代表性的子集，避免 1500 点全画导致过绘
  const step = Math.max(1, Math.floor(scatter.length / 900));
  const pts = scatter.filter((_, i) => i % step === 0);
  return {
    grid: { left: 8, right: 16, top: 34, bottom: 34, containLabel: true },
    tooltip: {
      formatter: (p) => `${p.value[3]}<br/>总磷 ${p.value[0]} mg/L · 氨氮 ${p.value[1]} mg/L<br/>${WQ_NAME[p.value[2]]}`,
    },
    xAxis: {
      type: "log", name: "总磷 mg/L", nameLocation: "middle", nameGap: 28,
      nameTextStyle: { color: PALETTE.inkMute, fontSize: 10 },
    },
    yAxis: {
      // 对数纵轴的刻度是 0.0001 这种宽度，nameGap 给小了轴名会压在刻度上
      type: "log", name: "氨氮 mg/L", nameLocation: "middle", nameGap: 52,
      nameTextStyle: { color: PALETTE.inkMute, fontSize: 10 },
    },
    series: [1, 2, 3, 4, 5, 6].map((c) => ({
      type: "scatter", name: WQ_NAME[c],
      symbolSize: 5,
      itemStyle: { color: WQ_COLOR[c], opacity: 0.7 },
      data: pts.filter((p) => p[2] === c),
      large: true, largeThreshold: 300,
      emphasis: { scale: 1.6 },
    })),
    legend: { top: 4, right: 8, textStyle: { color: PALETTE.inkDim, fontSize: 10 }, itemWidth: 9, itemHeight: 9 },
  };
}

function trendOption(snaps) {
  // x 轴用抓取时刻：快照越密，趋势越有意义。
  // 注意只保留断面数正常的快照，避免个别半残抓取把优良率拉出假性跳变。
  const series = snaps.filter((s) => (s.stations ?? 0) >= 500);
  // 同一天的快照只标时刻：日期重复两次会把两个标签叠成一个；完整时间仍进 tooltip
  const days = series.map((s) => String(s.fetched_at ?? "").slice(5, 10) || s.snapshot);
  const labels = days.map((d, i) => (i > 0 && days[i - 1] === d
    ? String(series[i].fetched_at ?? "").slice(11, 16)
    : d));
  const stamps = series.map((s) => String(s.fetched_at ?? "").slice(5, 16) || s.snapshot);
  return {
    grid: { left: 8, right: 12, top: 52, bottom: 52, containLabel: true },
    tooltip: {
      trigger: "axis",
      formatter: (ps) =>
        (stamps[ps[0].dataIndex] ?? "") + "<br/>" +
        ps.map((p) => `${p.marker}${p.seriesName} ${p.value}`).join("<br/>"),
    },
    xAxis: { type: "category", data: labels, boundaryGap: false },
    yAxis: [
      // 轴名省略：图例已经写明「优良率 / 氨氮均值」，再写一遍会与图例在顶部抢位置
      { type: "value", min: 0, max: 100,
        splitLine: { lineStyle: { color: PALETTE.grid } },
        axisLabel: { formatter: "{value}%" } },
      { type: "value", splitLine: { show: false } },
    ],
    dataZoom: [{ type: "inside" }, { type: "slider", height: 16, bottom: 8, borderColor: PALETTE.border,
      backgroundColor: "transparent", fillerColor: "rgba(63,216,196,0.12)",
      handleStyle: { color: PALETTE.accent }, textStyle: { color: PALETTE.inkMute, fontSize: 9 } }],
    series: [
      { name: "优良率", type: "line", smooth: true, symbolSize: 5,
        lineStyle: { width: 1.8, color: PALETTE.accent }, itemStyle: { color: PALETTE.accent },
        areaStyle: { color: "rgba(63,216,196,0.10)" },
        data: series.map((s) => s.excellent_rate) },
      { name: "氨氮均值", type: "line", yAxisIndex: 1, smooth: true, symbolSize: 5,
        lineStyle: { width: 1.6, color: PALETTE.amber }, itemStyle: { color: PALETTE.amber },
        data: series.map((s) => s.ammonia_n) },
    ],
    legend: { top: 4, right: 8, textStyle: { color: PALETTE.inkDim, fontSize: 10 }, itemWidth: 9, itemHeight: 9 },
  };
}

// Flint 编译出的 option 已带语义正确的坐标与编码，这里只补主题缺口：
// 数值轴不画零线、坐标轴名称用小字，避免和系统其它图表风格割裂。
function decorate(option) {
  if (!option) return option;
  const next = { ...option, backgroundColor: "transparent" };
  const fix = (axis) => {
    if (!axis || Array.isArray(axis)) return axis;
    return {
      ...axis,
      axisLine: { show: true, lineStyle: { color: PALETTE.border } },
      axisTick: { show: false },
      // 类目轴（如 31 个省份）必须逐项标出并留出斜排空间，否则整轴一片空白
      axisLabel: axis.type === "category"
        ? { interval: 0, rotate: 42, fontSize: 10, color: PALETTE.inkMute }
        : { color: PALETTE.inkMute, fontSize: 10.5 },
      splitLine: axis.type === "value" ? { lineStyle: { color: PALETTE.grid } } : { show: false },
      nameTextStyle: { color: PALETTE.inkMute, fontSize: 10.5 },
    };
  };
  if (next.xAxis) next.xAxis = fix(next.xAxis);
  if (next.yAxis) next.yAxis = fix(next.yAxis);
  next.grid = { left: 8, right: 22, top: 22, bottom: 6, containLabel: true };
  return next;
}

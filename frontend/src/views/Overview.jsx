// 澜图 · 水质总览
// 回答一个问题：现在全国水质整体处在什么状态，哪里需要立刻看。

import { useEffect, useState } from "react";
import Chart from "../components/Chart.jsx";
import Band from "../components/Band.jsx";
import { api, fmtNum, fmtMetric, fmtTime, PALETTE, WQ_COLOR, WQ_NAME } from "../lib/api.js";

export default function Overview() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.overview().then(setData).catch((e) => setErr(e.message));
  }, []);

  if (err) return <div className="loading">{err}</div>;
  if (!data) return <div className="loading">正在汇总断面数据…</div>;

  const { kpi, classes, basins, band, watch, over_limit } = data;

  return (
    <div className="page">
      {/* KPI：五个同类指标并排，靠分隔线分开，不用图标卡 */}
      <section className="kpi" aria-label="关键指标">
        <div className="kpi-cell">
          <div className="kpi-key">监测断面</div>
          <div className="kpi-value">{fmtNum(kpi.stations)}</div>
          <div className="kpi-note">覆盖 {kpi.provinces} 个省级行政区 · {kpi.basins} 大流域</div>
        </div>
        <div className="kpi-cell">
          <div className="kpi-key">优良水体占比</div>
          <div className="kpi-value" style={{ color: "var(--accent)" }}>
            {kpi.excellent_rate}<small>%</small>
          </div>
          <div className="kpi-note">Ⅰ~Ⅲ 类 {fmtNum(kpi.excellent)} 个断面</div>
        </div>
        <div className="kpi-cell">
          <div className="kpi-key">重度污染</div>
          <div className="kpi-value" style={{ color: kpi.poor ? "var(--danger)" : undefined }}>
            {fmtNum(kpi.poor)}
          </div>
          <div className="kpi-note">Ⅴ 类及劣Ⅴ 类断面</div>
        </div>
        <div className="kpi-cell">
          <div className="kpi-key">单指标超Ⅲ类</div>
          <div className="kpi-value">{fmtNum(kpi.over_limit)}</div>
          <div className="kpi-note">按 GB 3838-2002 分指标判定</div>
        </div>
        <div className="kpi-cell">
          <div className="kpi-key">累计快照</div>
          <div className="kpi-value">{fmtNum(kpi.snapshots)}<small>份</small></div>
          <div className="kpi-note">监测时刻 {fmtTime(kpi.monitor_time)}</div>
        </div>
      </section>

      {/* 断面带：本平台独有的一览视图 */}
      <section className="panel">
        <div className="panel-head">
          <span className="panel-title">全部断面水质分布</span>
          <span className="panel-sub">一格一个断面，按省份分组，颜色对应水质类别</span>
        </div>
        <div className="panel-body">
          <Band data={band} />
          <div className="band-legend">
            {[1, 2, 3, 4, 5, 6].map((c) => (
              <span className="legend-item" key={c}>
                <i className="legend-swatch" style={{ background: WQ_COLOR[c] }} />
                {WQ_NAME[c]}
              </span>
            ))}
            <span className="legend-item">
              <i className="legend-swatch" style={{ background: WQ_COLOR["-1"] }} />
              缺测
            </span>
            <span className="legend-item" style={{ color: "var(--ink-mute)" }}>
              悬停查看省份与类别
            </span>
          </div>
        </div>
      </section>

      <div className="grid-2">
        <section className="panel">
          <div className="panel-head">
            <span className="panel-title">类别构成</span>
            <span className="panel-sub">按断面计数</span>
          </div>
          <div className="panel-body" style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 210px", gap: 18, alignItems: "center" }}>
            <Chart height={252} option={donutOption(classes, kpi.excellent_rate)} />
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {classes.filter((c) => c.count > 0).map((c) => (
                <li key={c.class} style={{ padding: "5px 0", borderBottom: "1px solid var(--line)" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12 }}>
                    <i className="legend-swatch" style={{ background: c.color }} />
                    <span>{c.name}</span>
                    <span className="num" style={{ marginLeft: "auto", color: "var(--ink-dim)" }}>
                      {fmtNum(c.count)}
                    </span>
                    <span className="num" style={{ width: 46, textAlign: "right", color: "var(--ink-mute)" }}>
                      {c.ratio.toFixed(1)}%
                    </span>
                  </div>
                  <div style={{ height: 3, marginTop: 4, background: "var(--surface-3)" }}>
                    <div style={{ width: `${Math.min(c.ratio, 100)}%`, height: "100%", background: c.color }} />
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <span className="panel-title">流域优良率</span>
            <span className="panel-sub">Ⅰ~Ⅲ 类占比，由高到低</span>
          </div>
          <div className="panel-body tight">
            <Chart height={268} option={basinOption(basins)} />
          </div>
        </section>
      </div>

      <div className="grid-2">
        <section className="panel">
          <div className="panel-head">
            <span className="panel-title">需要关注的断面</span>
            <span className="panel-sub">Ⅴ 类与劣Ⅴ 类，按污染程度排序</span>
          </div>
          <div className="panel-body flush">
            <table className="table">
              <thead>
                <tr>
                  <th>断面</th>
                  <th>省份</th>
                  <th>流域</th>
                  <th>类别</th>
                  <th className="r">氨氮</th>
                  <th className="r">总磷</th>
                  <th className="r">溶解氧</th>
                  <th className="r">监测时刻</th>
                </tr>
              </thead>
              <tbody>
                {watch.map((r) => (
                  <tr key={`${r.province}-${r.station}`}>
                    <td>{r.station}</td>
                    <td className="dim">{r.province}</td>
                    <td className="dim">{r.basin}</td>
                    <td>
                      <span className="tag" style={{ background: `${WQ_COLOR[r.wq]}22`, color: WQ_COLOR[r.wq] }}>
                        <i className="tag-dot" style={{ background: WQ_COLOR[r.wq] }} />
                        {WQ_NAME[r.wq]}
                      </span>
                    </td>
                    <td className="r num">{fmtMetric(r.ammonia_n)}</td>
                    <td className="r num">{fmtMetric(r.total_p, 3)}</td>
                    <td className="r num">{fmtMetric(r.dissolved_oxygen, 1)}</td>
                    <td className="r mute">{fmtTime(r.monitor_time).slice(5)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <span className="panel-title">分指标超Ⅲ类</span>
            <span className="panel-sub">哪一项在拖后腿</span>
          </div>
          <div className="panel-body tight">
            <Chart height={352} option={overOption(over_limit)} />
          </div>
        </section>
      </div>
    </div>
  );
}

// ── 图表配置 ──────────────────────────────────────────
function donutOption(classes, excellentRate) {
  const data = classes
    .filter((c) => c.count > 0)
    .map((c) => ({ name: c.name, value: c.count, itemStyle: { color: c.color } }));

  return {
    tooltip: {
      trigger: "item",
      formatter: (p) => `${p.name}<br/>${fmtNum(p.value)} 个断面 · ${p.percent}%`,
    },
    series: [
      {
        type: "pie",
        radius: ["62%", "86%"],
        center: ["50%", "52%"],
        startAngle: 90,
        avoidLabelOverlap: true,
        itemStyle: { borderColor: PALETTE.surface, borderWidth: 2 },
        label: { show: false },
        labelLine: { show: false },
        emphasis: { scale: true, scaleSize: 4 },
        data,
      },
    ],
    graphic: [
      {
        type: "text",
        left: "center",
        top: "43%",
        style: {
          // 直接取后端算好的优良率，避免前端按类别下标推算导致口径不一致
          text: `${excellentRate.toFixed(1)}%`,
          fill: PALETTE.accent,
          fontSize: 26,
          fontWeight: 600,
          textAlign: "center",
        },
      },
      {
        type: "text",
        left: "center",
        top: "62%",
        style: { text: "优良水体", fill: PALETTE.inkMute, fontSize: 11, textAlign: "center" },
      },
    ],
  };
}

function basinOption(basins) {
  const rows = [...basins].sort((a, b) => a.excellent_rate - b.excellent_rate);
  return {
    grid: { left: 6, right: 58, top: 8, bottom: 6, containLabel: true },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (ps) => `${ps[0].name}<br/>优良率 ${ps[0].value}%`,
    },
    xAxis: { type: "value", max: 100, splitLine: { lineStyle: { color: PALETTE.grid } }, axisLabel: { formatter: "{value}%" } },
    yAxis: {
      type: "category",
      data: rows.map((r) => r.basin),
      axisLabel: { fontSize: 11, color: PALETTE.inkDim },
      axisLine: { lineStyle: { color: PALETTE.border } },
    },
    series: [
      {
        type: "bar",
        data: rows.map((r) => ({
          value: r.excellent_rate,
          itemStyle: {
            color: r.excellent_rate >= 95 ? PALETTE.accent
              : r.excellent_rate >= 85 ? PALETTE.accent2
                : r.excellent_rate >= 75 ? PALETTE.amber : PALETTE.danger,
          },
        })),
        barWidth: 11,
        label: {
          show: true,
          position: "right",
          color: PALETTE.inkDim,
          fontSize: 10.5,
          formatter: "{c}%",
        },
      },
    ],
  };
}

function overOption(over) {
  const label = {
    total_p: "总磷", total_n: "总氮", codmn: "高锰酸盐指数",
    dissolved_oxygen: "溶解氧", ammonia_n: "氨氮", ph: "pH",
  };
  const rows = Object.entries(over)
    .map(([k, v]) => ({ name: label[k] ?? k, value: v }))
    .sort((a, b) => a.value - b.value);

  return {
    grid: { left: 6, right: 40, top: 6, bottom: 6, containLabel: true },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (ps) => `${ps[0].name}<br/>${fmtNum(ps[0].value)} 个断面超Ⅲ类`,
    },
    xAxis: { type: "value", splitLine: { lineStyle: { color: PALETTE.grid } } },
    yAxis: {
      type: "category",
      data: rows.map((r) => r.name),
      axisLabel: { fontSize: 11, color: PALETTE.inkDim },
      axisLine: { lineStyle: { color: PALETTE.border } },
    },
    series: [
      {
        type: "bar",
        barWidth: 11,
        data: rows.map((r, i) => ({
          value: r.value,
          itemStyle: { color: i >= rows.length - 2 ? PALETTE.amber : PALETTE.accent2 },
        })),
        label: { show: true, position: "right", color: PALETTE.inkMute, fontSize: 10.5 },
      },
    ],
  };
}

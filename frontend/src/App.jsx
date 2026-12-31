// 澜图 · 应用外壳
// 左侧导航常驻，主区按选题切换视图；数据在新快照落盘后可一键同步。

import { useCallback, useEffect, useState } from "react";
import { api, relativeMinutes, fmtTime } from "./lib/api.js";
import { MarkWave, GlyphOverview, GlyphMap, GlyphChart, GlyphAgent, GlyphReport, GlyphSync } from "./components/Icons.jsx";
import Overview from "./views/Overview.jsx";
import MapView from "./views/MapView.jsx";
import ChartsView from "./views/ChartsView.jsx";
import AgentView from "./views/AgentView.jsx";
import ReportView from "./views/ReportView.jsx";

const NAV = [
  { id: "overview", label: "水质总览", glyph: GlyphOverview, title: "水质总览", crumb: "全国 · 断面级" },
  { id: "map", label: "中国地图", glyph: GlyphMap, title: "中国地图", crumb: "省级分级 · 卫星底图" },
  { id: "charts", label: "图形分析", glyph: GlyphChart, title: "图形分析", crumb: "静态 13 · 动态 8 · 智能推荐" },
  { id: "agent", label: "智能体", glyph: GlyphAgent, title: "智能体", crumb: "自然语言驱动全流程" },
  { id: "report", label: "项目报告", glyph: GlyphReport, title: "项目报告", crumb: "过程 · 方法 · 结论" },
];

const VIEW_IDS = NAV.map((n) => n.id);

function viewFromHash() {
  const h = window.location.hash.replace(/^#\/?/, "").split("?")[0];
  return VIEW_IDS.includes(h) ? h : "overview";
}

export default function App() {
  const [view, setView] = useState(viewFromHash);
  const [fresh, setFresh] = useState(null);
  const [syncing, setSyncing] = useState(false);
  const [tick, setTick] = useState(0);
  const [error, setError] = useState("");

  const loadFresh = useCallback(async () => {
    try {
      setFresh(await api.freshness());
      setError("");
    } catch (e) {
      setError(e.message || "数据加载失败");
    }
  }, []);

  useEffect(() => {
    loadFresh();
  }, [loadFresh, tick]);

  // 每个视图有自己的地址，演示时可直接跳到某一页，刷新也不丢位置
  useEffect(() => {
    const onHash = () => setView(viewFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const go = (id) => {
    window.location.hash = `/${id}`;
    setView(id);
  };

  const doSync = async () => {
    setSyncing(true);
    try {
      await api.sync();
      setTick((t) => t + 1);
    } catch (e) {
      setError(`同步失败：${e.message}`);
    } finally {
      setSyncing(false);
    }
  };

  const active = NAV.find((n) => n.id === view) ?? NAV[0];

  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand">
          <MarkWave className="brand-mark" />
          <div className="brand-text">
            <span className="brand-name">澜 图</span>
            <span className="brand-sub">LAN TU · WATER QUALITY</span>
          </div>
        </div>

        <nav className="nav" aria-label="主导航">
          <div className="nav-label">分析</div>
          {NAV.map((n) => (
            <button
              key={n.id}
              className="nav-item"
              aria-current={view === n.id ? "page" : undefined}
              onClick={() => go(n.id)}
            >
              <n.glyph className="nav-glyph" aria-hidden="true" />
              {n.label}
            </button>
          ))}
        </nav>

        <div className="rail-foot">
          <div>数据源　国家水质自动综合监管平台</div>
          <div>
            断面 <b>{fresh ? fresh.records : "—"}</b> 个 · 快照 <b>{fresh ? fresh.snapshots : "—"}</b> 份
          </div>
          <div>监测时刻　{burn(fresh)}</div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <h1>{active.title}</h1>
          <span className="crumb">{active.crumb}</span>
          <div className="topbar-right">
            {error ? (
              <span className="stamp" style={{ color: "var(--amber)" }}>{error}</span>
            ) : (
              <span className="stamp">
                <i className={`dot ${stale(fresh) ? "stale" : ""}`} aria-hidden="true" />
                <span className="stamp-label">数据更新于 </span>{fresh ? relativeMinutes(fresh.fetched_at) : "—"}
              </span>
            )}
            <button className="btn" onClick={doSync} disabled={syncing}>
              <GlyphSync width="14" height="14" aria-hidden="true" />
              {syncing ? "同步中" : (<><span className="only-wide">同步平台</span><span className="only-narrow">同步</span></>)}
            </button>
          </div>
        </header>

        <main className="content">
          {!fresh && !error && <div className="loading">正在读取断面数据…</div>}
          {fresh && view === "overview" && <Overview key={tick} />}
          {fresh && view === "map" && <MapView key={tick} />}
          {fresh && view === "charts" && <ChartsView key={tick} />}
          {fresh && view === "agent" && <AgentView />}
          {fresh && view === "report" && <ReportView />}
        </main>
      </div>
    </div>
  );
}

// 超过 2 小时未更新即视为陈旧，状态点转为琥珀色
function stale(fresh) {
  if (!fresh?.fetched_at) return true;
  const t = new Date(String(fresh.fetched_at).replace(" ", "T")).getTime();
  return Date.now() - t > 2 * 3600 * 1000;
}

function burn(fresh) {
  if (!fresh?.monitor_time) return "—";
  return fmtTime(fresh.monitor_time);
}

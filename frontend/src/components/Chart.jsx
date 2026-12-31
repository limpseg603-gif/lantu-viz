// 澜图 · ECharts 封装
// 统一暗色主题：细网格、无边框、tooltip 走表面色，避免每个图各写一套样式。

import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { PALETTE } from "../lib/api.js";

let registered = false;

export function registerTheme() {
  if (registered) return;
  echarts.registerTheme("lantu", {
    color: [
      "#3FD8C4", "#4FB8E8", "#A78BFA", "#F2B441",
      "#F27A4E", "#5AD8A6", "#E2445C", "#7C8CF8",
    ],
    backgroundColor: "transparent",
    textStyle: { fontFamily: '"PingFang SC","Microsoft YaHei",system-ui,sans-serif' },
    title: { textStyle: { color: PALETTE.ink, fontSize: 13, fontWeight: 600 } },
    legend: { textStyle: { color: PALETTE.inkDim, fontSize: 11.5 }, itemWidth: 9, itemHeight: 9, icon: "roundRect" },
    tooltip: {
      backgroundColor: "#182A42",
      borderColor: "#2B3F5B",
      borderWidth: 1,
      textStyle: { color: PALETTE.ink, fontSize: 12 },
      extraCssText: "box-shadow:none;border-radius:3px;padding:8px 11px;",
    },
    grid: { left: 8, right: 14, top: 26, bottom: 6, containLabel: true },
    categoryAxis: {
      axisLine: { lineStyle: { color: PALETTE.border } },
      axisTick: { show: false },
      axisLabel: { color: PALETTE.inkMute, fontSize: 11 },
      splitLine: { show: false },
    },
    valueAxis: {
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: PALETTE.inkMute, fontSize: 11 },
      splitLine: { lineStyle: { color: PALETTE.grid, width: 1 } },
    },
  });
  registered = true;
}

export default function Chart({ option, height = 300, className = "", onReady }) {
  const holder = useRef(null);
  const chart = useRef(null);

  useEffect(() => {
    registerTheme();
    if (!holder.current) return undefined;
    chart.current = echarts.init(holder.current, "lantu", { renderer: "canvas" });
    onReady?.(chart.current);

    const ro = new ResizeObserver(() => chart.current?.resize());
    ro.observe(holder.current);
    return () => {
      ro.disconnect();
      chart.current?.dispose();
      chart.current = null;
    };
    // 只在挂载时初始化一次
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (chart.current && option) chart.current.setOption(option, true);
  }, [option]);

  return <div ref={holder} className={`chart ${className}`} style={{ height }} />;
}

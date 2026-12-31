// 澜图 · 取数与格式化

const API = "";

async function get(path) {
  const res = await fetch(`${API}${path}`);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${text.slice(0, 120)}`);
  }
  return res.json();
}

export const api = {
  meta: () => get("/api/meta"),
  freshness: () => get("/api/freshness"),
  overview: () => get("/api/overview"),
  stations: (params = {}) => {
    const q = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    );
    return get(`/api/stations?${q}`);
  },
  charts: () => get("/api/charts"),
  timeseries: () => get("/api/timeseries"),
  geoValues: () => get("/api/geo/values"),
  skills: () => get("/api/agent/skills"),
  sync: () => fetch("/api/sync", { method: "POST" }).then((r) => r.json()),
};

// ── 格式化 ────────────────────────────────────────────
export function fmtNum(v, digits = 0) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return Number(v).toLocaleString("zh-CN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** 缺失值统一显示为灰色短横，不写成 0，也不留空 */
export function fmtMetric(v, digits = 2) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return Number(v).toFixed(digits);
}

export function fmtTime(v) {
  if (!v) return "—";
  const s = String(v).replace("T", " ");
  return s.length >= 16 ? s.slice(0, 16) : s;
}

export function relativeMinutes(v) {
  if (!v) return "";
  const t = new Date(String(v).replace(" ", "T")).getTime();
  if (Number.isNaN(t)) return "";
  const diff = Math.round((Date.now() - t) / 60000);
  if (diff < 1) return "刚刚";
  if (diff < 60) return `${diff} 分钟前`;
  const h = Math.floor(diff / 60);
  if (h < 24) return `${h} 小时前`;
  return `${Math.floor(h / 24)} 天前`;
}

export const WQ_NAME = {
  "-1": "缺测", 1: "Ⅰ类", 2: "Ⅱ类", 3: "Ⅲ类", 4: "Ⅳ类", 5: "Ⅴ类", 6: "劣Ⅴ类",
};
export const WQ_COLOR = {
  "-1": "#5B6480", 1: "#3FD8C4", 2: "#4FB8E8", 3: "#7C8CF8",
  4: "#F2B441", 5: "#F27A4E", 6: "#E2445C",
};

// 与后端 THEME 保持一致的前端常量（图表用）
export const PALETTE = {
  bg: "#080F1A",
  surface: "#0E1929",
  surface2: "#132135",
  grid: "#1B2A40",
  border: "#243450",
  ink: "#E6EDF7",
  inkDim: "#8FA1BC",
  inkMute: "#5A6A85",
  accent: "#3FD8C4",
  accent2: "#4FB8E8",
  amber: "#F2B441",
  danger: "#E2445C",
  violet: "#A78BFA",
};

export const SERIES = [
  "#3FD8C4", "#4FB8E8", "#A78BFA", "#F2B441",
  "#F27A4E", "#5AD8A6", "#E2445C", "#7C8CF8",
];

// 澜图 · 图标
// 全部为 1.5px 描边矢量，不引入图标库，也不使用 emoji。

const S = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.6,
  strokeLinecap: "round",
  strokeLinejoin: "round",
};

export function GlyphOverview(props) {
  return (
    <svg viewBox="0 0 16 16" {...S} {...props}>
      <rect x="2" y="2" width="5" height="5" rx="0.6" />
      <rect x="9" y="2" width="5" height="3" rx="0.6" />
      <rect x="2" y="9" width="5" height="5" rx="0.6" />
      <rect x="9" y="7" width="5" height="7" rx="0.6" />
    </svg>
  );
}

export function GlyphMap(props) {
  return (
    <svg viewBox="0 0 16 16" {...S} {...props}>
      <path d="M2 4.2 6 2.6l4 1.6 4-1.6v9.2l-4 1.6-4-1.6-4 1.6z" />
      <path d="M6 2.6v9.2M10 4.2v9.2" />
    </svg>
  );
}

export function GlyphChart(props) {
  return (
    <svg viewBox="0 0 16 16" {...S} {...props}>
      <path d="M2 13.2h12" />
      <path d="M4.4 13V9.2M7.4 13V5.6M10.4 13V7.4M13.4 13V3.6" />
    </svg>
  );
}

export function GlyphAgent(props) {
  return (
    <svg viewBox="0 0 16 16" {...S} {...props}>
      <path d="M2.6 4.4h10.8v7.2H8l-3.2 2.2v-2.2H2.6z" />
      <path d="M5.6 8h.01M8 8h.01M10.4 8h.01" />
    </svg>
  );
}

export function GlyphReport(props) {
  return (
    <svg viewBox="0 0 16 16" {...S} {...props}>
      <path d="M4 2.2h5.4L13 5.8V13.8H4z" />
      <path d="M9.2 2.2v3.6H13" />
      <path d="M6 8.6h5M6 11h3.4" />
    </svg>
  );
}

export function GlyphSync(props) {
  return (
    <svg viewBox="0 0 16 16" {...S} {...props}>
      <path d="M13 7.2A5 5 0 1 0 12.2 10" />
      <path d="M13.2 3.2V7.4h-4" />
    </svg>
  );
}

export function MarkWave(props) {
  return (
    <svg viewBox="0 0 32 32" {...props} aria-hidden="true">
      <rect x="0.5" y="0.5" width="31" height="31" rx="4" fill="#0E1929" stroke="#243450" />
      <path d="M6 11.6c3.2-3 5.6 3 8.8 0s5.6 3 8.8 0" fill="none" stroke="#3FD8C4" strokeWidth="1.7" strokeLinecap="round" />
      <path d="M6 16.8c3.2-3 5.6 3 8.8 0s5.6 3 8.8 0" fill="none" stroke="#4FB8E8" strokeWidth="1.5" strokeLinecap="round" opacity="0.75" />
      <path d="M6 22c3.2-3 5.6 3 8.8 0s5.6 3 8.8 0" fill="none" stroke="#7C8CF8" strokeWidth="1.3" strokeLinecap="round" opacity="0.55" />
    </svg>
  );
}

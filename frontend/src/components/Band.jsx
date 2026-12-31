// 澜图 · 断面带
// 把全部监测断面压成一条可扫视的色带：一个色块=一个断面，颜色=水质类别。
// 行满则换行、按宽度均分，整体呈规整的矩形；省份之间用一道细缝隔开，
// 所以这条带子既是水质分布图，也是行政区划的连续谱。

import { useEffect, useRef, useState } from "react";
import { WQ_COLOR, WQ_NAME } from "../lib/api.js";

const ROW_H = 9;
const ROW_GAP = 2;
const MIN_MARK = 3.2;   // 期望的最小色块宽度，决定总行数
const PROV_GAP = 3;      // 省份之间的缝隙

export default function Band({ data }) {
  const canvas = useRef(null);
  const wrap = useRef(null);
  const hits = useRef([]);
  const [tip, setTip] = useState(null);

  useEffect(() => {
    const cv = canvas.current;
    const box = wrap.current;
    if (!cv || !box || !data?.length) return undefined;

    let frame = 0;

    const paint = () => {
      const dpr = window.devicePixelRatio || 1;
      const w = box.clientWidth;
      if (!w) return;

      const provCount = new Set(data.map((d) => d.p)).size;
      // 先按"每块至少 MIN_MARK 宽"估行数，再按行均分宽度，让左右两边都齐
      const perRowEst = Math.floor(w / (MIN_MARK + 1));
      const rows = Math.max(1, Math.ceil((data.length + provCount * PROV_GAP / MIN_MARK) / perRowEst));
      const slot = w / Math.ceil(data.length / rows);
      const markW = Math.max(1.6, slot - 1);
      const h = rows * (ROW_H + ROW_GAP);

      cv.width = w * dpr;
      cv.height = h * dpr;
      cv.style.height = `${h}px`;

      const ctx = cv.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const next = [];
      let x = 0;
      let row = 0;
      let prevProv = null;

      for (let i = 0; i < data.length; i += 1) {
        const item = data[i];
        const gapBefore = prevProv !== null && item.p !== prevProv ? PROV_GAP : 0;
        if (x + gapBefore + markW > w) {
          row += 1;
          x = 0;
        } else {
          x += gapBefore;
        }
        const y = row * (ROW_H + ROW_GAP);
        ctx.fillStyle = WQ_COLOR[item.c] ?? WQ_COLOR["-1"];
        ctx.fillRect(x, y, markW, ROW_H);

        next.push({ x, y, w: markW, h: ROW_H, i });
        x += markW + 1;
        prevProv = item.p;
      }
      hits.current = next;
    };

    const schedule = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(paint);
    };

    schedule();
    const ro = new ResizeObserver(schedule);
    ro.observe(box);
    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
    };
  }, [data]);

  const onMove = (e) => {
    const box = wrap.current;
    if (!box) return;
    const r = box.getBoundingClientRect();
    const mx = e.clientX - r.left;
    const my = e.clientY - r.top;
    const hit = hits.current.find(
      (m) => mx >= m.x && mx <= m.x + m.w && my >= m.y && my <= m.y + m.h
    );
    if (!hit) {
      setTip(null);
      return;
    }
    const item = data[hit.i];
    setTip({
      left: hit.x + hit.w / 2,
      top: hit.y,
      prov: item.p,
      wq: WQ_NAME[item.c] ?? "缺测",
      color: WQ_COLOR[item.c] ?? WQ_COLOR["-1"],
    });
  };

  return (
    <div className="band-wrap" ref={wrap} onMouseMove={onMove} onMouseLeave={() => setTip(null)}>
      <canvas ref={canvas} className="band-canvas" role="img"
        aria-label="全部监测断面按水质类别着色的色带，每格代表一个断面，按省份顺序排列" />
      {tip && (
        <div className="band-tip" style={{ left: tip.left, top: tip.top }}>
          <span className="legend-swatch" style={{ background: tip.color, display: "inline-block", marginRight: 6 }} />
          {tip.prov} · {tip.wq}
        </div>
      )}
    </div>
  );
}

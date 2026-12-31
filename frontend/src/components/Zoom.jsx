// 澜图 · 放大查看
// 三种对象各有一种「放大」方式，但交互契约一致：Esc / 点空白 / ✕ 关闭，打开期间锁底层滚动。
//   1. 位图（matplotlib 静态图、界面截图）→ ImageLightbox，按原始像素显示
//   2. ECharts 图（动态图、Flint 结果）→ OptionLightbox，按视口重绘同一份 option
//   3. Plotly iframe → 走浏览器原生全屏（图本身可交互，重绘反而会丢状态）

import { useEffect, useRef, useState } from "react";
import Chart from "./Chart.jsx";

function useOverlay(onClose) {
  const closeRef = useRef(null);
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);
  return closeRef;
}

function Overlay({ label, children, footer, onClose }) {
  const closeRef = useOverlay(onClose);
  return (
    <div
      className="overlay"
      role="dialog"
      aria-modal="true"
      aria-label={label}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {children}
      <div className="overlay-bar">
        {footer}
        <span className="overlay-hint">Esc 或点击空白处关闭</span>
        <button
          type="button"
          className="overlay-close"
          ref={closeRef}
          onClick={onClose}
          aria-label="关闭放大视图"
        >
          ✕
        </button>
      </div>
    </div>
  );
}

export function ImageLightbox({ src, title, onClose }) {
  return (
    <Overlay label={`${title} 放大视图`} onClose={onClose}
      footer={<span className="overlay-title">{title}</span>}>
      <img className="overlay-img" src={src} alt={title} />
    </Overlay>
  );
}

// 径向图（饼/旭日/雷达）在宽容器里只会把圆放大到高度上限，两侧留下大片空场，
// 所以按图表类型给不同宽度：径向收窄，直角坐标系铺满。
const RADIAL = new Set(["pie", "sunburst", "radar", "gauge", "funnel"]);

function overlaySize(option) {
  const type = option?.series?.[0]?.type;
  const radial = RADIAL.has(type);
  const w = window.innerWidth;
  const h = window.innerHeight;
  return {
    width: Math.round(radial ? Math.min(780, w * 0.62) : Math.min(1500, w * 0.94)),
    height: Math.max(420, Math.round(h * (radial ? 0.7 : 0.66))),
  };
}

export function OptionLightbox({ title, note, option, onClose }) {
  // 尺寸跟随视口：放大要真的多给画布，而不是把小图拉大
  const [size, setSize] = useState(() => overlaySize(option));
  useEffect(() => {
    const onResize = () => setSize(overlaySize(option));
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [option]);

  return (
    <Overlay label={`${title} 放大视图`} onClose={onClose}
      footer={
        <>
          <span className="overlay-title">{title}</span>
          {note && <span className="overlay-note">{note}</span>}
        </>
      }>
      <div className="overlay-chart" style={{ width: size.width }}>
        <Chart height={size.height} option={option} />
      </div>
    </Overlay>
  );
}

// 可点的缩略图：悬停才浮出「放大」，否则静默的可点区域没人会发现
export function ZoomFigure({ src, title, caption, width = 320, onOpen }) {
  return (
    <figure className="thumb" style={{ maxWidth: width }}>
      <button
        type="button"
        className="thumb-btn"
        onClick={onOpen}
        aria-label={`放大查看：${title}`}
        title="点击放大"
      >
        <img src={src} alt={title} loading="lazy" />
      </button>
      {caption !== false && <figcaption>{caption ?? title}</figcaption>}
    </figure>
  );
}

// Plotly 这类自带交互的内容交给浏览器原生全屏，避免重绘丢状态
export function FullscreenButton({ targetRef, label = "全屏查看" }) {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const onChg = () => setOn(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", onChg);
    return () => document.removeEventListener("fullscreenchange", onChg);
  }, []);

  const toggle = async () => {
    const el = targetRef?.current;
    if (!el) return;
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await el.requestFullscreen();
    } catch {
      /* 浏览器拒绝全屏时保持原样，不弹错误 */
    }
  };

  return (
    <button type="button" className="expand-btn" onClick={toggle}
      aria-label={on ? "退出全屏" : label}>
      {on ? "退出全屏" : label}
    </button>
  );
}

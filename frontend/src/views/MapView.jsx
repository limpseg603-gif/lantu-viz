// 澜图 · 中国地图
// 省级分级着色 + 卫星影像底图。平台接口不返回断面经纬度，
// 因此这里只做省级聚合，绝不虚构站点坐标。
//
// 底图三套：高德卫星（国内覆盖完整、加载快，GCJ-02 坐标系）、
// Esri 全球影像（WGS84，与省界无偏移）、素色（仅省界）。
// 省界数据为 WGS84，在高德底图上存在百米级偏移，国省尺度下不可见，切换时在界面上注明。

import { useEffect, useRef, useState } from "react";
import { Map as MLMap, Marker, Popup, NavigationControl, setWorkerUrl } from "maplibre-gl";
// Vite 打包后 MapLibre 默认猜不到 worker 的位置，这里显式指到构建产物里的 worker 文件
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { api, fmtNum, PALETTE, WQ_COLOR, WQ_NAME } from "../lib/api.js";

setWorkerUrl(maplibreWorkerUrl);

const CENTER = [104.2, 34.4];

const BASEMAPS = {
  amap: {
    label: "高德卫星",
    note: "GCJ-02 · 国内覆盖完整",
    // MapLibre 不解析 {s} 子域占位符，必须把各子域写成显式数组
    tiles: [
      "https://webst01.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
      "https://webst02.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
      "https://webst03.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
      "https://webst04.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
    ],
    overlay: [
      "https://webst01.is.autonavi.com/appmaptile?style=8&x={x}&y={y}&z={z}",
      "https://webst02.is.autonavi.com/appmaptile?style=8&x={x}&y={y}&z={z}",
      "https://webst03.is.autonavi.com/appmaptile?style=8&x={x}&y={y}&z={z}",
      "https://webst04.is.autonavi.com/appmaptile?style=8&x={x}&y={y}&z={z}",
    ],
  },
  esri: {
    label: "Esri 影像",
    note: "WGS84 · 与省界无偏移",
    tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
    overlay: null,
  },
  plain: { label: "素色", note: "仅省界", tiles: [], overlay: null },
};

// 优良率 → 色阶：低率用警示色，高率用青碧，避免单一色相的"渐变糊"
function rateColor(v) {
  if (v === null || v === undefined) return "#1B2A40";
  if (v >= 97) return "#3FD8C4";
  if (v >= 92) return "#4FB8E8";
  if (v >= 85) return "#7C8CF8";
  if (v >= 75) return "#F2B441";
  return "#E2445C";
}

// 面积小、标签必然互相压住的地区：缩放到一定级别后再显示
const SMALL_REGIONS = {
  北京市: 5.0, 天津市: 5.0, 上海市: 5.0, 香港特别行政区: 5.2,
  澳门特别行政区: 5.6, 海南省: 4.4, 宁夏回族自治区: 4.4,
};

const RATE_LEGEND = [
  ["> 97%", "#3FD8C4"],
  ["92 ~ 97%", "#4FB8E8"],
  ["85 ~ 92%", "#7C8CF8"],
  ["75 ~ 85%", "#F2B441"],
  ["< 75%", "#E2445C"],
  ["无数据", "#1B2A40"],
];

export default function MapView() {
  const box = useRef(null);
  const map = useRef(null);
  const markers = useRef([]);
  const [values, setValues] = useState(null);
  const [geo, setGeo] = useState(null);
  const [base, setBase] = useState("amap");
  const [picked, setPicked] = useState(null);
  const [detail, setDetail] = useState(null);
  const [mapError, setMapError] = useState("");

  useEffect(() => {
    Promise.all([api.geoValues(), fetch("/api/geo/china").then((r) => r.json())])
      .then(([v, g]) => {
        setValues(v);
        setGeo(g);
      })
      .catch((e) => setMapError(String(e.message || e)));
  }, []);

  useEffect(() => {
    if (!box.current || !values || !geo) return undefined;

    const byName = Object.fromEntries(values.provinces.map((p) => [p.province, p]));

    // 把优良率写进要素属性，绘制时按数值插值取色；
    // 比按省名 match 的长表达式更短，也不会因名字差一个字整层失效
    const geoData = {
      ...geo,
      features: geo.features.map((f) => ({
        ...f,
        properties: {
          ...f.properties,
          rate: byName[f.properties?.name]?.excellent_rate ?? null,
        },
      })),
    };
    const fillExpr = [
      "case", ["==", ["get", "rate"], null], "#1B2A40",
      ["interpolate", ["linear"], ["get", "rate"],
        70, "#E2445C", 85, "#F2B441", 92, "#7C8CF8", 97, "#4FB8E8", 100, "#3FD8C4"],
    ];

    const bm = BASEMAPS[base];
    const sources = { prov: { type: "geojson", data: geoData } };
    const layers = [
      { id: "bg", type: "background", paint: { "background-color": PALETTE.bg } },
    ];

    if (bm.tiles.length) {
      sources.sat = {
        type: "raster", tiles: bm.tiles, tileSize: 256, maxzoom: 18,
        attribution: base === "amap" ? "高德地图" : "Esri · World Imagery",
      };
      layers.push({
        id: "sat", type: "raster", source: "sat",
        paint: { "raster-opacity": 0.85, "raster-saturation": -0.18 },
      });
    }
    if (bm.overlay) {
      sources.lbl = { type: "raster", tiles: bm.overlay, tileSize: 256, maxzoom: 18 };
      layers.push({ id: "lbl", type: "raster", source: "lbl", paint: { "raster-opacity": 0.7 } });
    }

    layers.push(
      {
        id: "prov-fill", type: "fill", source: "prov",
        paint: {
          "fill-color": fillExpr,
          "fill-opacity": bm.tiles.length ? 0.42 : 0.55,
        },
      },
      {
        id: "prov-line", type: "line", source: "prov",
        paint: { "line-color": "#89A6CC", "line-width": 0.9, "line-opacity": 0.9 },
      },
      {
        id: "prov-hover", type: "line", source: "prov",
        paint: { "line-color": PALETTE.accent, "line-width": 2.4 },
        filter: ["==", ["get", "name"], "__none__"],
      },
    );

    const m = new MLMap({
      container: box.current,
      style: { version: 8, sources, layers },
      center: CENTER,
      zoom: 3.6,
      minZoom: 2.2,
      maxZoom: 9,
      attributionControl: { compact: true },
    });
    map.current = m;
    m.addControl(new NavigationControl({ showCompass: false }), "bottom-right");

    // 容器尺寸在首帧后才稳定，主动重算并持续跟随，否则 canvas 会停在初始高度
    const ro = new ResizeObserver(() => m.resize());
    ro.observe(box.current);

    m.on("error", (e) => {
      const msg = e?.error?.message || String(e);
      if (msg) setMapError(msg.slice(0, 160));
    });

    m.on("load", () => {
      m.resize();
      setMapError("");

      // 省名用 DOM 标签而非 text layer：字体跟随页面、不依赖 glyph 服务，
      // 实底标签压在卫星图上依然读得清
      for (const f of geo.features) {
        const name = f.properties?.name;
        const c = f.properties?.center || f.properties?.centroid;
        if (!name || !c) continue;
        const rec = byName[name];
        const el = document.createElement("div");
        el.className = "map-label";
        el.dataset.minZoom = String(SMALL_REGIONS[name] ?? 0);
        el.innerHTML = rec
          ? `<span class="map-label-name">${name.replace(/(省|市|自治区|维吾尔|壮族|回族|特别行政区)/g, "")}</span>
             <span class="map-label-rate">${rec.excellent_rate}%</span>`
          : `<span class="map-label-name">${name.replace(/(省|市|自治区)/g, "")}</span>`;

        markers.current.push(
          new Marker({ element: el, anchor: "center" }).setLngLat(c).addTo(m)
        );
      }

      // 标签显隐跟随缩放：低层级只看省名，层级够高才补占比与小区块
      const syncLabels = () => {
        const z = m.getZoom();
        for (const mk of markers.current) {
          const el = mk.getElement();
          const min = Number(el.dataset.minZoom || 0);
          el.style.display = z >= min ? "" : "none";
          const rate = el.querySelector(".map-label-rate");
          if (rate) rate.style.display = z >= 4.2 ? "" : "none";
        }
      };
      syncLabels();
      m.on("zoomend", syncLabels);

      const popup = new Popup({ closeButton: false, closeOnClick: false, offset: 12 });

      m.on("mousemove", "prov-fill", (e) => {
        m.getCanvas().style.cursor = "pointer";
        const name = e.features?.[0]?.properties?.name;
        m.setFilter("prov-hover", ["==", ["get", "name"], name ?? "__none__"]);
        const rec = byName[name];
        popup.setLngLat(e.lngLat).setHTML(
          rec
            ? `<b>${name}</b><br/>优良率 ${rec.excellent_rate}% · ${rec.stations} 个断面<br/>` +
              `<span style="color:#9AABC6">最差类别 ${WQ_NAME[rec.worst] ?? "—"}</span>`
            : `${name}<br/><span style="color:#9AABC6">无监测数据</span>`
        ).addTo(m);
      });
      m.on("mouseleave", "prov-fill", () => {
        m.getCanvas().style.cursor = "";
        m.setFilter("prov-hover", ["==", ["get", "name"], "__none__"]);
        popup.remove();
      });

      m.on("click", "prov-fill", (e) => {
        const name = e.features?.[0]?.properties?.name;
        const rec = byName[name];
        setPicked({ name, rec });
        if (rec) {
          api.stations({ province: name, limit: 40 })
            .then((d) => setDetail(d))
            .catch(() => setDetail(null));
        } else {
          setDetail({ total: 0, rows: [] });
        }
      });
    });

    return () => {
      ro.disconnect();
      markers.current.forEach((mk) => mk.remove());
      markers.current = [];
      m.remove();
      map.current = null;
    };
  }, [values, geo, base]);

  return (
    <div className="page">
      <div className="map-stage">
        <div className="map-canvas" ref={box} />

        <div className="map-overlay">
          <div className="map-switch">
            {Object.entries(BASEMAPS).map(([k, v]) => (
              <button key={k} aria-pressed={base === k} onClick={() => setBase(k)}>
                {v.label}
              </button>
            ))}
          </div>
          <div className="hint" style={{ marginTop: -6, marginBottom: 10 }}>{BASEMAPS[base].note}</div>

          <h3>{picked ? picked.name : "省级水质状态"}</h3>
          {mapError && (
            <div style={{ fontSize: 11.5, color: "var(--amber)", margin: "4px 0 8px", lineHeight: 1.5 }}>
              底图或图层异常：{mapError}
            </div>
          )}
          {picked ? (
            picked.rec ? (
              <>
                <div className="hint">
                  {picked.rec.stations} 个断面 · 优良率 {picked.rec.excellent_rate}% · 最差 {WQ_NAME[picked.rec.worst]}
                </div>
                <table className="table" style={{ fontSize: 12 }}>
                  <thead>
                    <tr>
                      <th>断面</th>
                      <th>类别</th>
                      <th className="r">氨氮</th>
                      <th className="r">总磷</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(detail?.rows ?? []).slice(0, 10).map((r) => (
                      <tr key={r.station}>
                        <td style={{ maxWidth: 104, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {r.station}
                        </td>
                        <td style={{ color: WQ_COLOR[r.wq_class] }}>{WQ_NAME[r.wq_class]}</td>
                        <td className="r num">{r.ammonia_n ?? "—"}</td>
                        <td className="r num">{r.total_p ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <button className="btn" style={{ marginTop: 10, width: "100%", justifyContent: "center" }}
                  onClick={() => { setPicked(null); setDetail(null); }}>
                  收起
                </button>
              </>
            ) : (
              <>
                <div className="hint">该地区暂无自动监测断面数据</div>
                <button className="btn" onClick={() => { setPicked(null); setDetail(null); }}>收起</button>
              </>
            )
          ) : (
            <div className="hint">
              点击任一省份查看断面明细。平台覆盖 31 个省级行政区，
              港澳台及南海诸岛不在监测范围内。
            </div>
          )}
        </div>

        <div className="map-legend">
          <div style={{ fontSize: 11.5, color: "var(--ink-mute)", marginBottom: 2 }}>优良率</div>
          {RATE_LEGEND.map(([label, color]) => (
            <div key={label} className="legend-item">
              <i className="legend-swatch" style={{ background: color }} />
              <span>{label}</span>
            </div>
          ))}
        </div>
      </div>

      <section className="panel">
        <div className="panel-head">
          <span className="panel-title">省级明细</span>
          <span className="panel-sub">按优良率降序 · 点击行查看断面</span>
        </div>
        <div className="panel-body flush" style={{ maxHeight: 300, overflowY: "auto" }}>
          <table className="table">
            <thead>
              <tr>
                <th>省级行政区</th>
                <th className="r">断面数</th>
                <th className="r">优良率</th>
                <th>最差类别</th>
                <th style={{ width: 220 }}>构成</th>
              </tr>
            </thead>
            <tbody>
              {[...(values?.provinces ?? [])].sort((a, b) => b.excellent_rate - a.excellent_rate).map((p) => (
                <tr key={p.province} style={{ cursor: "pointer" }} onClick={() => setPicked({ name: p.province, rec: p })}>
                  <td>{p.province}</td>
                  <td className="r num">{fmtNum(p.stations)}</td>
                  <td className="r num" style={{ color: rateColor(p.excellent_rate) }}>{p.excellent_rate}%</td>
                  <td style={{ color: WQ_COLOR[p.worst] }}>{WQ_NAME[p.worst]}</td>
                  <td>
                    <span style={{ display: "inline-block", width: 180, height: 6, background: "var(--surface-3)" }}>
                      <span style={{
                        display: "block", height: "100%",
                        width: `${p.excellent_rate}%`, background: rateColor(p.excellent_rate),
                      }} />
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

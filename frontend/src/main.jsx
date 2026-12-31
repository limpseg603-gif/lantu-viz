import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "maplibre-gl/dist/maplibre-gl.css";
// 本项目的样式必须最后加载，才能盖住地图库自带的 .maplibregl-map 定位
import "./styles/tokens.css";
import "./styles/app.css";

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);

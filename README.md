# 澜图 LAN TU · 数据可视化与智能分析系统

> 从「采集 → 清洗 → 分析 → 可视化 → 地图 → Agent → 报告」的闭环 Web 应用：以国家水质自动综合监管平台的公开数据为对象，提供静态 / 动态 / 交互 / 地图四类可视化，并接入 LLM 自主分析。

![澜图图表](docs/figures/lantu_01.png)

## 能力

- **采集**：定时爬虫按四元组去重累积快照，取单元格原始全精度值；单次 1,500+ 条。
- **可视化**：13 张 matplotlib 静态图、8 张 ECharts 动态图、3 张 Plotly 交互图、MapLibre 中国地图（34 省级标签、点击下钻、三底图）。
- **Flint 推荐**：按数据形状推荐图表类型并编译为 ECharts option。
- **Agent**：Harness 技能注册表（14 个技能）+ DeepSeek 工具调用自主分析（6 步 / 90 秒预算，超时回退规则计划）。
- **硬边界**：数字只由代码生成，模型只写定性句，规避大模型编造数据；无密钥时规则路径可用。
- **前端**：React 18 + Vite，暗色水韵主题，五视图（总览 / 地图 / 图表 / Agent / 报告），检查器在 1440 / 768 / 390 三档零失败。

![澜图地图](docs/figures/lantu_02.png)

## 快速开始

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env

cd frontend && npm install && npm run build && cd ..
uvicorn backend.main:app --host 127.0.0.1 --port 8848
# 打开 http://127.0.0.1:8848/
```

开发模式：`cd frontend && npm run dev`（Vite 代理到 8848）。

采集器（可选，每 30 分钟累积快照）：

```bash
python -m backend.collector.crawl --loop --interval 30
```

重生成图表：

```bash
python -m analysis.charts_mpl
python -m analysis.charts_plotly
```

## 目录

```
backend/
  main.py              FastAPI 入口（API + 静态托管 frontend/dist）
  config.py            环境变量 / .env 读取
  dataset.py           快照加载、清洗与聚合
  collector/           定时采集器
  harness/             Agent：意图解析、技能注册表、工具循环、LLM 封装
  viz/flint.py         Flint 图表推荐
analysis/              matplotlib / plotly 图表生成
frontend/              React 18 + Vite（src/ 与 dist/）
data/                  geo（地图边界）、processed（清洗后 CSV）、snapshots（原始快照）
```

## 边界与说明

- 数据快照为公开平台抓取，仅用于研究与展示；仓库内附 3 个近期快照，完整趋势可用采集器继续累积。
- `.env` 不随仓库分发，复制 `.env.example` 后填写自己的 DeepSeek Key。
- 视觉与图表在无 Key 时可正常浏览；LLM 分析在无 Key 时回退规则计划。

## License

[MIT](LICENSE) © 2026 沈屹涵

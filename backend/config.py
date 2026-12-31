"""澜图 · 全局配置

集中管理路径、数据源地址、字段映射。所有模块只从这里取常量，
避免散落的硬编码路径导致换机器后跑不起来。
"""
from __future__ import annotations

import os
from pathlib import Path

# ── 路径 ─────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
PROCESSED_DIR = DATA_DIR / "processed"
GEO_DIR = DATA_DIR / "geo"
CHART_DIR = ROOT / "analysis" / "charts"
LOG_DIR = ROOT / "logs"

for _d in (RAW_DIR, SNAPSHOT_DIR, PROCESSED_DIR, GEO_DIR, CHART_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ── 数据源 ────────────────────────────────────────────
API_URL = "https://szzdjc.cnemc.cn:8070/GJZ/Ajax/Publish.ashx"
REFERER = "https://szzdjc.cnemc.cn:8070/GJZ/Business/Publish/RealDatas.html"
SOURCE_NAME = "国家水质自动综合监管平台"

REQUEST_TIMEOUT = 30
REQUEST_RETRIES = 3
PAGE_SIZE = 100
# 站点记录实际可取 1548 条左右，页数上限给足余量以防平台扩容
MAX_PAGES = 40
SNAPSHOT_INTERVAL_MINUTES = 30

# ── 字段映射（接口 tbody 的列顺序 → 规范列名）──────────
COLUMNS = [
    "province",        # 省份
    "basin",           # 流域
    "station",         # 断面名称
    "monitor_time",    # 监测时间
    "wq_class",        # 水质类别
    "water_temp",      # 水温 ℃
    "ph",              # pH 无量纲
    "dissolved_oxygen",# 溶解氧 mg/L
    "conductivity",    # 电导率 μS/cm
    "turbidity",       # 浊度 NTU
    "codmn",           # 高锰酸盐指数 mg/L
    "ammonia_n",       # 氨氮 mg/L
    "total_p",         # 总磷 mg/L
    "total_n",         # 总氮 mg/L
    "chlorophyll_a",   # 叶绿素α mg/L
    "algae_density",   # 藻密度 cells/L
]

# 指标列（除前 5 列外都是数值指标）
METRIC_COLUMNS = COLUMNS[5:]

# 指标中文名与单位，供图表标注使用
METRIC_META = {
    "water_temp":       ("水温", "℃"),
    "ph":               ("pH", "无量纲"),
    "dissolved_oxygen": ("溶解氧", "mg/L"),
    "conductivity":     ("电导率", "μS/cm"),
    "turbidity":        ("浊度", "NTU"),
    "codmn":            ("高锰酸盐指数", "mg/L"),
    "ammonia_n":        ("氨氮", "mg/L"),
    "total_p":          ("总磷", "mg/L"),
    "total_n":          ("总氮", "mg/L"),
    "chlorophyll_a":    ("叶绿素α", "mg/L"),
    "algae_density":    ("藻密度", "cells/L"),
}

# ── 水质类别（平台编码是数字，展示要罗马数字）──────────
WQ_CLASS_NAME = {
    1: "Ⅰ类", 2: "Ⅱ类", 3: "Ⅲ类", 4: "Ⅳ类", 5: "Ⅴ类", 6: "劣Ⅴ类",
}
WQ_CLASS_ROMAN = {1: "Ⅰ", 2: "Ⅱ", 3: "Ⅲ", 4: "Ⅳ", 5: "Ⅴ", 6: "劣Ⅴ"}
WQ_CLASS_ORDER = [1, 2, 3, 4, 5, 6, -1]
# Ⅰ~Ⅲ 类为"优良水体"，Ⅳ 类为"轻度污染"，Ⅴ 类"中度"，劣Ⅴ "重度"
WQ_GRADE = {
    1: "优良", 2: "优良", 3: "优良",
    4: "轻度污染", 5: "中度污染", 6: "重度污染",
}

# ── 视觉 token（水韵夜蓝）────────────────────────────
# 六级水质色带：从冷青到炽红，色相跨越 160°，保证暗底上可辨识
WQ_COLORS = {
    1: "#3FD8C4",   # Ⅰ类 青碧
    2: "#4FB8E8",   # Ⅱ类 湖蓝
    3: "#7C8CF8",   # Ⅲ类 靛蓝
    4: "#F2B441",   # Ⅳ类 琥珀
    5: "#F27A4E",   # Ⅴ类 橘赭
    6: "#E2445C",   # 劣Ⅴ 朱砂
    -1: "#5B6480",  # 缺测 石灰
}

WQ_COLORS_LIST = [WQ_COLORS[i] for i in (1, 2, 3, 4, 5, 6)]

# 全局暗色主题，matplotlib 与前端共用同一套语义名
THEME = {
    "bg": "#080F1A",          # 页面底 深青墨
    "surface": "#0E1929",     # 卡片面
    "surface_2": "#132135",   # 次级面
    "grid": "#1B2A40",        # 网格线
    "border": "#243450",      # 描边
    "text": "#E6EDF7",        # 主文字
    "text_dim": "#8698B4",    # 次文字
    "text_mute": "#56657F",   # 弱文字
    "accent": "#3FD8C4",      # 主强调 青碧
    "accent_2": "#4FB8E8",    # 次强调 湖蓝
    "amber": "#F2B441",       # 警示 琥珀
    "danger": "#E2445C",      # 危险 朱砂
    "violet": "#A78BFA",      # 辅助 藕荷
}

# 多色序列（用于无需按水质分级的通用图表）
SERIES_COLORS = [
    "#3FD8C4", "#4FB8E8", "#A78BFA", "#F2B441",
    "#F27A4E", "#5AD8A6", "#E2445C", "#7C8CF8",
]

FONT_CN = "Microsoft YaHei"
FONT_EN = "Inter"

# 省级行政区简称（图表轴标签用，避免长名被裁切）
PROVINCE_SHORT = {
    "北京市": "北京", "天津市": "天津", "上海市": "上海", "重庆市": "重庆",
    "河北省": "河北", "山西省": "山西", "辽宁省": "辽宁", "吉林省": "吉林",
    "黑龙江省": "黑龙江", "江苏省": "江苏", "浙江省": "浙江", "安徽省": "安徽",
    "福建省": "福建", "江西省": "江西", "山东省": "山东", "河南省": "河南",
    "湖北省": "湖北", "湖南省": "湖南", "广东省": "广东", "海南省": "海南",
    "四川省": "四川", "贵州省": "贵州", "云南省": "云南", "陕西省": "陕西",
    "甘肃省": "甘肃", "青海省": "青海", "台湾省": "台湾",
    "内蒙古自治区": "内蒙古", "广西壮族自治区": "广西", "西藏自治区": "西藏",
    "宁夏回族自治区": "宁夏", "新疆维吾尔自治区": "新疆",
    "香港特别行政区": "香港", "澳门特别行政区": "澳门",
}


def short_province(name: str) -> str:
    """省级名 → 简称，未收录时退化去除行政后缀。"""
    if name in PROVINCE_SHORT:
        return PROVINCE_SHORT[name]
    for suffix in ("维吾尔自治区", "壮族自治区", "回族自治区", "自治区", "特别行政区", "省", "市"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name

# ── LLM ──────────────────────────────────────────────
# 凭据只从两处取：进程环境变量 > 本项目 .env。
# 不再跨目录读别的工程（那样等于把别人文件里的明文密钥当配置用）。


def _load_dotenv(path: Path) -> dict[str, str]:
    """极简 .env 解析：只认 KEY=VALUE 与 # 注释，不引第三方依赖。"""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        out[key.strip()] = val.strip().strip('"').strip("'")
    return out


_ENV_FILE = ROOT / ".env"
_DOTENV = _load_dotenv(_ENV_FILE)


def _cfg(name: str, default: str = "") -> str:
    return os.getenv(name) or _DOTENV.get(name) or default


LLM_API_KEY = _cfg("DEEPSEEK_API_KEY")
LLM_BASE_URL = _cfg("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = _cfg("DEEPSEEK_MODEL", "deepseek-chat")

# 推理模型（deepseek-flash / deepseek-v4-pro）会先花掉 reasoning_tokens 再出正文，
# 上限给小了会拿到空内容，所以统一给足；普通模型用不完也不额外计费。
LLM_MAX_TOKENS = int(_cfg("LLM_MAX_TOKENS", "900") or 900)
LLM_TIMEOUT = int(_cfg("LLM_TIMEOUT", "60") or 60)
# 自主分析的预算：工具调用次数与整轮墙钟时间上限，防止模型陷入无限探查
AGENT_MAX_TOOL_CALLS = int(_cfg("AGENT_MAX_TOOL_CALLS", "6") or 6)
AGENT_BUDGET_SECONDS = int(_cfg("AGENT_BUDGET_SECONDS", "90") or 90)

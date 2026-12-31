"""澜图 · 技能注册表

能力以技能为单位登记：id、名称、描述、分类、是否需要人工审批、超时。
注册表既能被人读（前端技能面板），也能导出为 LLM tool-calling 的 tools 列表，
两处信息同源，不会出现「面板上写的能力模型不知道」的情况。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from backend.config import LLM_API_KEY


class Category:
    SYSTEM = "system"
    DATA = "data"
    VIZ = "viz"
    INSIGHT = "insight"


@dataclass
class Skill:
    id: str
    name: str
    description: str
    category: str = Category.SYSTEM
    requires_approval: bool = False
    handler: Optional[Callable] = None
    tags: list[str] = field(default_factory=list)
    timeout_seconds: int = 60
    input_schema: dict[str, Any] = field(default_factory=dict)


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> None:
        self._skills[skill.id] = skill

    def get(self, skill_id: str) -> Optional[Skill]:
        return self._skills.get(skill_id)

    def list_all(self) -> list[Skill]:
        return list(self._skills.values())

    def to_openai_tools(self) -> list[dict]:
        """导出为工具列表；审批类技能在这里无可执行副作用，仍需运行期再拦一次。"""
        return [
            {
                "type": "function",
                "function": {
                    "name": s.id.replace(".", "_"),
                    "description": f"{s.name}：{s.description}",
                    "parameters": s.input_schema or {"type": "object", "properties": {}},
                },
            }
            for s in self._skills.values()
        ]

    def to_agent_tools(self) -> list[dict]:
        """交给模型自主调用的工具子集。

        排除 insight.summarize 与 system.clarify：结论必须由事实清单生成，
        若把「写结论」也做成工具，模型就有机会自己编数字；澄清是流程动作，
        不需要模型显式调用。排除 system.report：执行汇总由编排器负责。
        """
        blocked = {"insight.summarize", "system.clarify", "system.report"}
        return [
            t for t in self.to_openai_tools()
            if t["function"]["name"].replace("_", ".", 1) not in blocked
        ]

    def resolve_tool_name(self, tool_name: str) -> Optional[str]:
        """把模型返回的 data_province_rank 还原成注册表里的 data.province_rank。"""
        for skill_id in self._skills:
            if skill_id.replace(".", "_") == tool_name:
                return skill_id
        return None


def _build() -> SkillRegistry:
    from backend.harness import handlers

    reg = SkillRegistry()
    specs = [
        Skill(
            id="system.clarify", name="请求澄清",
            description="问句无法判断要做什么时，停下来请对方补充说明，不做任何业务动作",
            category=Category.SYSTEM, tags=["系统", "澄清"],
        ),
        Skill(
            id="data.sync_snapshot", name="同步平台快照",
            description="立即抓取一次全部断面数据并落盘，会写入本地数据文件",
            category=Category.DATA, requires_approval=True,
            tags=["采集", "写入"], timeout_seconds=180,
        ),
        Skill(
            id="data.overview", name="全国总览统计",
            description="统计断面数、优良率、类别构成、流域与省级分布",
            category=Category.DATA, tags=["统计", "总览"],
        ),
        Skill(
            id="data.province_rank", name="省级排名",
            description="按优良率对各省级行政区排序，并给出最高与最低者",
            category=Category.DATA, tags=["统计", "省级"],
        ),
        Skill(
            id="data.basin_stats", name="流域统计",
            description="计算各流域的断面数、优良率与类别构成",
            category=Category.DATA, tags=["统计", "流域"],
        ),
        Skill(
            id="data.station_extreme", name="断面极值检索",
            description="按指定指标找出浓度最高或最低的断面，并标注其水质类别",
            category=Category.DATA, tags=["统计", "断面", "检索"],
            input_schema={"type": "object", "properties": {
                "metric": {"type": "string", "description": "指标列名，如 ammonia_n、total_p"},
                "top": {"type": "integer", "description": "取前几名，默认 5"},
            }},
        ),
        Skill(
            id="data.compare", name="两地对照",
            description="对比两个省级行政区或两条流域：优良率差、类别构成差、指定指标中位数差",
            category=Category.DATA, tags=["分析", "对比"],
            input_schema={"type": "object", "properties": {
                "dimension": {"type": "string", "enum": ["province", "basin"],
                              "description": "对比维度：province 为省级，basin 为流域"},
                "a": {"type": "string", "description": "第一个对象名，如 浙江省 / 长江流域"},
                "b": {"type": "string", "description": "第二个对象名"},
                "metric": {"type": "string", "description": "对照的指标列名，默认 ammonia_n"},
            }, "required": ["a", "b"]},
        ),
        Skill(
            id="data.cross_corr", name="指标相关性",
            description="计算各指标之间的 Spearman 相关系数，找出超过阈值的指标对，用于回答「是否同源」",
            category=Category.DATA, tags=["分析", "归因", "相关性"],
            input_schema={"type": "object", "properties": {
                "threshold": {"type": "number", "description": "相关系数绝对值阈值，默认 0.4"},
                "metrics": {"type": "array", "items": {"type": "string"},
                            "description": "限定参与计算的指标列名，省略则用全部"},
            }},
        ),
        Skill(
            id="data.anomaly", name="异常断面检测",
            description="按中位数与 MAD 计算跨指标稳健 z 分数，找出明显偏离总体的断面",
            category=Category.DATA, tags=["分析", "异常", "检索"],
            input_schema={"type": "object", "properties": {
                "top": {"type": "integer", "description": "返回前几名，默认 8"},
                "metric": {"type": "string", "description": "只看某个指标，省略则跨全部指标"},
            }},
        ),
        Skill(
            id="data.trend", name="跨快照走势",
            description="按已落盘的历次快照统计优良率与指标中位数，判断在变好还是变坏",
            category=Category.DATA, tags=["分析", "时间序列"],
            input_schema={"type": "object", "properties": {
                "metric": {"type": "string", "description": "观察的指标列名，默认 ammonia_n"},
            }},
        ),
        Skill(
            id="viz.static_chart", name="静态图表引用",
            description="取用已生成的 matplotlib 图表，作为结论的图示证据",
            category=Category.VIZ, tags=["可视化", "静态"],
            input_schema={"type": "object", "properties": {
                "chart_id": {"type": "string", "description": "图表清单中的 id"},
            }},
        ),
        Skill(
            id="viz.flint", name="Flint 智能推荐",
            description="把自然语言问句交给 Flint 推理出图表类型与编码，并编译成可渲染规格",
            category=Category.VIZ, tags=["可视化", "智能推荐"],
            input_schema={"type": "object", "properties": {
                "query": {"type": "string", "description": "图表需求描述"},
            }},
        ),
        Skill(
            id="insight.summarize", name="结论生成",
            description="把各步得到的事实组织成一段可读的中文结论，不新增未计算的数据",
            category=Category.INSIGHT, tags=["洞察", "结论"],
        ),
        Skill(
            id="system.report", name="执行汇总",
            description="汇总本次执行的步骤数与耗时，生成执行报告",
            category=Category.SYSTEM, tags=["系统"],
        ),
    ]
    handlers_map = handlers.HANDLERS
    for sk in specs:
        sk.handler = handlers_map.get(sk.id)
        reg.register(sk)
    return reg


skill_registry = _build()


def llm_available() -> bool:
    return bool(LLM_API_KEY)

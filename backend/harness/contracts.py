"""澜图 · Harness 契约

定义意图、计划、步骤与执行报告四个数据结构。
这四者是编排器与前端事件流之间的唯一接口，字段改动会同时影响两侧。
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@dataclass
class Intent:
    """一次请求被理解成什么。"""
    name: str
    summary: str
    confidence: float = 0.0
    slots: dict[str, Any] = field(default_factory=dict)
    parser: str = "rule"  # rule | llm

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "intent": self.name,
            "summary": self.summary,
            "confidence": round(self.confidence, 2),
            "slots": self.slots,
            "parser": self.parser,
        }


@dataclass
class PlanStep:
    """计划中的一步，绑定到一个已注册技能。"""
    id: str
    skill: str
    description: str
    args: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"id": self.id, "skill": self.skill, "description": self.description}


@dataclass
class ExecutionPlan:
    intent: Intent
    steps: list[PlanStep]

    def to_dict(self) -> dict:
        return {
            "intent": self.intent.name,
            "steps": [s.to_dict() for s in self.steps],
        }


@dataclass
class StepResult:
    """单步执行结果。charts 是可直接展示的图，facts 是喂给结论文案的证据。"""
    summary: str = ""
    charts: list[dict] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"summary": self.summary, "charts": self.charts, "facts": self.facts}


@dataclass
class ExecutionReport:
    started_at: float = field(default_factory=time.time)
    steps_ok: int = 0
    steps_failed: int = 0
    facts: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "elapsed_ms": int((time.time() - self.started_at) * 1000),
            "steps_ok": self.steps_ok,
            "steps_failed": self.steps_failed,
            "facts": self.facts,
        }

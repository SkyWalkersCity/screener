"""EvaluationFlow abstraction. See plan.md §7.0.

A flow is a self-contained bundle: rubric rows, matrix weights, hard-flag rules.
The pipeline/workers are flow-agnostic — adding a product/hr/design flow means
adding one subclass here and registering it, nothing else.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from app.scoring.types import RowResult, Verdict


@dataclass
class RubricRow:
    row_id: str
    matrix: str                # "presence" | "developer_presence" | "skill_match"
    weight: int
    source: str                # "deterministic" | "llm"
    # A rule that takes the full context dict (extraction + profiles + derived facts)
    # and returns a RowResult. `None` means the rule is pure-LLM and is dispatched via
    # the flow's LLM prompt pack.
    rule: Optional[Callable[[dict], RowResult]] = None


@dataclass
class HardFlagRule:
    name: str
    # Function over the final RowResult list; returns True if the hard flag fires.
    predicate: Callable[[List[RowResult]], bool]


class EvaluationFlow(ABC):
    flow_id: str
    matrix_weights: Dict[str, float]          # e.g. {"presence": 0.2, ...}
    rubric: List[RubricRow]
    hard_flag_rules: List[HardFlagRule] = []

    @abstractmethod
    def build_context(self, extraction: dict, profiles: List[dict]) -> dict:
        """Turn raw DB rows into the derived facts every rubric row can read from.
        Flows differ in what they pre-compute (e.g. dev flow counts fork ratios)."""

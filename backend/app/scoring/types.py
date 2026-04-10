"""Scoring primitives. Everything the scoring engine works with."""

from dataclasses import dataclass
from typing import Literal

Verdict = Literal["REWARD", "NEUTRAL", "PENALIZE", "UNAVAILABLE"]

VERDICT_VALUE = {
    "REWARD": 1,
    "NEUTRAL": 0,
    "PENALIZE": -1,
    "UNAVAILABLE": 0,
}


def points_for(verdict: Verdict, weight: int) -> int:
    return VERDICT_VALUE[verdict] * weight


@dataclass
class RowResult:
    row_id: str
    matrix: str
    verdict: Verdict
    weight: int
    points: int
    evidence: str
    source: str

    def to_dict(self) -> dict:
        return {
            "row_id": self.row_id,
            "matrix": self.matrix,
            "verdict": self.verdict,
            "weight": self.weight,
            "points": self.points,
            "evidence": self.evidence,
            "source": self.source,
        }


@dataclass
class Score:
    presence_score: float
    developer_score: float
    skill_score: float
    total: float
    breakdown: list[dict]
    hard_red_flag: bool

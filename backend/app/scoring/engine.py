"""Pure scoring engine. See plan.md §7.4.

score(flow, extraction, profiles) -> Score

The engine is stateless — no DB, no LLM calls (those live inside the rule functions
injected by the flow). This module only normalises and sums.
"""

from collections import defaultdict
from typing import Dict, List

from app.flows.base import EvaluationFlow
from app.scoring.types import RowResult, Score


def _normalize(rows: List[RowResult]) -> float:
    """Convert rows to a 0–100 matrix score.

    UNAVAILABLE rows are excluded from both numerator and denominator.
    """
    active = [r for r in rows if r.verdict != "UNAVAILABLE"]
    if not active:
        return 50.0  # no data => neutral midpoint
    raw = sum(r.points for r in active)
    max_pos = sum(r.weight for r in active)
    min_pos = sum(-r.weight for r in active)
    if max_pos == min_pos:
        return 50.0
    return round(((raw - min_pos) / (max_pos - min_pos)) * 100, 2)


def score(flow: EvaluationFlow, extraction: dict, profiles: List[dict]) -> Score:
    ctx = flow.build_context(extraction, profiles)

    all_rows: List[RowResult] = []
    for rr in flow.rubric:
        if rr.rule:
            result = rr.rule(ctx)
        else:
            # Should never happen — every row has a rule in the developer flow.
            result = RowResult(
                row_id=rr.row_id, matrix=rr.matrix, verdict="UNAVAILABLE",
                weight=rr.weight, points=0, evidence="no rule defined", source="none",
            )
        all_rows.append(result)

    # Group by matrix
    by_matrix: Dict[str, List[RowResult]] = defaultdict(list)
    for r in all_rows:
        by_matrix[r.matrix].append(r)

    matrix_scores: Dict[str, float] = {}
    for matrix_name in flow.matrix_weights:
        matrix_scores[matrix_name] = _normalize(by_matrix.get(matrix_name, []))

    total = round(
        sum(flow.matrix_weights[m] * matrix_scores.get(m, 50.0) for m in flow.matrix_weights),
        2,
    )

    hard_red = any(rule.predicate(all_rows) for rule in flow.hard_flag_rules)

    return Score(
        presence_score=matrix_scores.get("presence", 50.0),
        developer_score=matrix_scores.get("developer_presence", 50.0),
        skill_score=matrix_scores.get("skill_match", 50.0),
        total=total,
        breakdown=[r.to_dict() for r in all_rows],
        hard_red_flag=hard_red,
    )

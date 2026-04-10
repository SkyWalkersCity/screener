from typing import Dict

from app.flows.base import EvaluationFlow
from app.flows.developer import DeveloperFlow

_FLOWS: Dict[str, EvaluationFlow] = {
    "developer": DeveloperFlow(),
}


def get_flow(flow_id: str) -> EvaluationFlow:
    flow = _FLOWS.get(flow_id)
    if not flow:
        raise ValueError(f"unknown flow: {flow_id}")
    return flow

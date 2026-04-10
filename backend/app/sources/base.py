"""SocialSourceService abstraction.

Each source takes a CandidateContext (URLs + extracted fields) and returns a ProfileResult
with a status in {ok, missing, unavailable}:
  - ok:         data successfully fetched
  - missing:    candidate has no profile of this kind (PENALIZE downstream)
  - unavailable: external service failed / circuit open (UNAVAILABLE downstream, shrinks denominator)
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Literal, Optional

Status = Literal["ok", "missing", "unavailable"]


@dataclass
class CandidateContext:
    resume_id: str
    parsed_urls: List[str]
    validated_urls: List[dict]
    skills: List[str] = field(default_factory=list)
    experience: List[dict] = field(default_factory=list)
    candidate_name: Optional[str] = None  # best-effort


@dataclass
class ProfileResult:
    source: str
    status: Status
    payload: dict = field(default_factory=dict)
    error_reason: Optional[str] = None


class SocialSourceService(ABC):
    source_name: str

    @abstractmethod
    def fetch(self, candidate: CandidateContext) -> ProfileResult:
        ...

    @staticmethod
    def _first_url(candidate: CandidateContext, kind: str) -> Optional[str]:
        for v in candidate.validated_urls:
            if v.get("kind") == kind and v.get("owned_by_candidate"):
                return v.get("url")
        return None

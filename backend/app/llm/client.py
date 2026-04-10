"""LLMClient abstraction. Two methods:
- extract_batch: given 1..N resumes, return structured extraction per resume
- judge: given a row_id + context, return {verdict, reason}
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Literal, TypedDict


Verdict = Literal["REWARD", "NEUTRAL", "PENALIZE"]


class ExtractionResult(TypedDict):
    resume_id: str
    validated_urls: List[dict]   # {url, kind, owned_by_candidate, reason}
    skills: List[str]
    experience: List[dict]       # {role, company, start, end, description}
    projects: List[dict]         # {name, description}


@dataclass
class LLMJudgeVerdict:
    verdict: Verdict
    reason: str


class LLMClient(ABC):
    @abstractmethod
    def extract_batch(self, resumes: List[dict]) -> List[ExtractionResult]:
        """Input: [{resume_id, raw_text, parsed_urls}, ...]  — up to 10 items."""

    @abstractmethod
    def judge(self, row_id: str, context: dict) -> LLMJudgeVerdict:
        """Thin rubric judge. Returns {verdict, reason} only."""


def get_llm() -> LLMClient:
    from app.config import settings
    from app.llm.mock import MockLLMClient

    if settings.llm_provider == "gemini":
        from app.llm.gemini import GeminiLLMClient

        return GeminiLLMClient()
    return MockLLMClient()

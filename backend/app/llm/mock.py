"""Deterministic mock LLM for local dev and tests.

Behaviour:
- For each resume, extracts URLs by simple host classification; marks every github/linkedin
  URL as owned_by_candidate, marks the rest as not owned.
- Skills: picks a rotating subset from a canned list based on resume_id hash.
- Judge: returns REWARD with a short canned reason, unless the context asks for PENALIZE explicitly.
"""

import hashlib
from typing import List

from app.llm.client import ExtractionResult, LLMClient, LLMJudgeVerdict
from app.parsers.urls import classify_url


_CANNED_SKILLS = [
    "python", "react", "postgres", "docker", "fastapi", "typescript",
    "rabbitmq", "redis", "aws", "gcp", "kubernetes", "go",
]


def _h(resume_id: str) -> int:
    return int(hashlib.md5(resume_id.encode()).hexdigest(), 16)


class MockLLMClient(LLMClient):
    def extract_batch(self, resumes: List[dict]) -> List[ExtractionResult]:
        out: List[ExtractionResult] = []
        for r in resumes:
            rid = r["resume_id"]
            urls = r.get("parsed_urls", []) or []
            validated = []
            for u in urls:
                kind = classify_url(u)
                owned = kind in ("github", "linkedin", "blog")
                validated.append({
                    "url": u,
                    "kind": kind,
                    "owned_by_candidate": owned,
                    "reason": (
                        f"domain suggests personal {kind} profile"
                        if owned
                        else "looks like a project link, not a personal profile"
                    ),
                })
            h = _h(rid)
            skill_count = 3 + (h % 5)
            start = h % len(_CANNED_SKILLS)
            skills = [
                _CANNED_SKILLS[(start + i) % len(_CANNED_SKILLS)]
                for i in range(skill_count)
            ]
            out.append(ExtractionResult(
                resume_id=rid,
                validated_urls=validated,
                skills=skills,
                experience=[{
                    "role": "Software Engineer",
                    "company": "Example Corp",
                    "start": "2021-01",
                    "end": "2024-01",
                    "description": "Built backend services with Python and Postgres.",
                }],
                projects=[{"name": "Screener", "description": "Resume validator."}],
            ))
        return out

    def judge(self, row_id: str, context: dict) -> LLMJudgeVerdict:
        # Deterministic: row_id hash → verdict
        h = int(hashlib.md5(row_id.encode()).hexdigest(), 16) % 3
        verdict = ["REWARD", "NEUTRAL", "PENALIZE"][h]
        return LLMJudgeVerdict(
            verdict=verdict,  # type: ignore
            reason=f"mock judge for {row_id}: heuristic returned {verdict}",
        )

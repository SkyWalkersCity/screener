"""Gemini implementation of LLMClient."""

import json
from typing import List

import google.generativeai as genai

from app.config import settings
from app.llm.client import ExtractionResult, LLMClient, LLMJudgeVerdict
from app.llm.prompts import (
    EXTRACTION_SYSTEM,
    JUDGE_SYSTEM,
    extraction_user_message,
    judge_user_message,
)


class GeminiLLMClient(LLMClient):
    def __init__(self) -> None:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY not set")
        genai.configure(api_key=settings.gemini_api_key)
        self.model = genai.GenerativeModel(
            settings.gemini_model,
            generation_config={"response_mime_type": "application/json"},
        )

    def _call(self, system: str, user: str) -> str:
        resp = self.model.generate_content([system, user])
        return resp.text or ""

    def extract_batch(self, resumes: List[dict]) -> List[ExtractionResult]:
        text = self._call(EXTRACTION_SYSTEM, extraction_user_message(resumes))
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # Retry once with a stricter reminder.
            text = self._call(
                EXTRACTION_SYSTEM,
                extraction_user_message(resumes) + "\n\nReturn ONLY valid JSON.",
            )
            data = json.loads(text)
        results = data.get("results", [])
        return [ExtractionResult(**r) for r in results]

    def judge(self, row_id: str, context: dict) -> LLMJudgeVerdict:
        text = self._call(JUDGE_SYSTEM, judge_user_message(row_id, context))
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return LLMJudgeVerdict(verdict="NEUTRAL", reason="malformed LLM response")
        verdict = data.get("verdict", "NEUTRAL")
        if verdict not in ("REWARD", "NEUTRAL", "PENALIZE"):
            verdict = "NEUTRAL"
        return LLMJudgeVerdict(verdict=verdict, reason=data.get("reason", ""))

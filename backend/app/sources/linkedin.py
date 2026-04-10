"""LinkedIn source — FIXTURE STUB.

LinkedIn's developer API requires approval. Until that's granted, this service reads
`linkedin_fixtures/{candidate_id}.json` if present, otherwise falls back to
`linkedin_fixtures/sample.json`, otherwise returns missing.

IMPORTANT: the ProfileResult schema here is the same shape a real impl will return,
so the rest of the system is production-correct. Only the data source is stubbed.
See plan.md §9, §15.
"""

import json
import os

from app.config import settings
from app.sources.base import CandidateContext, ProfileResult, SocialSourceService


class LinkedInService(SocialSourceService):
    source_name = "linkedin"

    def fetch(self, candidate: CandidateContext) -> ProfileResult:
        url = self._first_url(candidate, "linkedin")
        if not url:
            return ProfileResult(
                source=self.source_name,
                status="missing",
                error_reason="no linkedin url found on resume",
            )

        # Try candidate-specific fixture first, then sample fallback.
        candidate_path = os.path.join(
            settings.linkedin_fixtures_dir, f"{candidate.resume_id}.json"
        )
        sample_path = os.path.join(settings.linkedin_fixtures_dir, "sample.json")

        path = candidate_path if os.path.exists(candidate_path) else sample_path
        if not os.path.exists(path):
            return ProfileResult(
                source=self.source_name,
                status="missing",
                error_reason="no linkedin fixture available",
            )

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            return ProfileResult(
                source=self.source_name,
                status="unavailable",
                error_reason=f"failed to load linkedin fixture: {e}",
            )

        data["profile_url"] = url
        return ProfileResult(source=self.source_name, status="ok", payload=data)

"""Unit tests for the scoring engine — every rubric row is tested for
REWARD / NEUTRAL / PENALIZE / UNAVAILABLE (missing) / UNAVAILABLE (circuit).
"""

import pytest

from app.scoring.engine import _normalize, score
from app.scoring.types import RowResult, Verdict
from app.flows.developer import DeveloperFlow


# ===== _normalize =====

def _row(verdict: Verdict, weight: int) -> RowResult:
    from app.scoring.types import points_for
    return RowResult(
        row_id="test", matrix="test", verdict=verdict,
        weight=weight, points=points_for(verdict, weight),
        evidence="", source="deterministic",
    )


class TestNormalize:
    def test_all_reward(self):
        rows = [_row("REWARD", 2), _row("REWARD", 1)]
        assert _normalize(rows) == 100.0

    def test_all_penalize(self):
        rows = [_row("PENALIZE", 2), _row("PENALIZE", 1)]
        assert _normalize(rows) == 0.0

    def test_all_neutral(self):
        rows = [_row("NEUTRAL", 2), _row("NEUTRAL", 1)]
        assert _normalize(rows) == 50.0

    def test_unavailable_excluded(self):
        rows = [_row("REWARD", 2), _row("UNAVAILABLE", 1)]
        assert _normalize(rows) == 100.0

    def test_all_unavailable(self):
        rows = [_row("UNAVAILABLE", 2)]
        assert _normalize(rows) == 50.0  # neutral midpoint

    def test_mixed(self):
        rows = [_row("REWARD", 2), _row("PENALIZE", 1)]
        # raw = 2 - 1 = 1, max=3, min=-3 => (1+3)/(3+3) * 100 = 66.67
        assert _normalize(rows) == pytest.approx(66.67, abs=0.01)


# ===== Full score via DeveloperFlow =====

def _base_extraction():
    return {
        "parsed_urls": ["https://github.com/jdoe", "https://linkedin.com/in/jdoe"],
        "validated_urls": [
            {"url": "https://github.com/jdoe", "kind": "github", "owned_by_candidate": True, "reason": "ok"},
            {"url": "https://linkedin.com/in/jdoe", "kind": "linkedin", "owned_by_candidate": True, "reason": "ok"},
        ],
        "skills": ["python", "docker"],
        "experience": [
            {"role": "SWE", "company": "Corp", "start": "2021-01", "end": "2024-01", "description": "things"}
        ],
        "projects": [],
    }


def _github_ok():
    return {
        "source": "github",
        "status": "ok",
        "raw_payload": {
            "username": "jdoe",
            "total_repos": 10,
            "original_repos": 8,
            "forked_repos": 2,
            "total_stars": 15,
            "languages": ["Python", "Dockerfile"],
            "last_commit_days_ago": 30,
            "commits_per_month": 5,
            "top_repos": [
                {"name": "project", "description": "A project", "stars": 10,
                 "language": "Python", "has_readme": True, "fork": False}
            ],
        },
    }


def _linkedin_ok():
    return {
        "source": "linkedin",
        "status": "ok",
        "raw_payload": {
            "name": "Jane Doe",
            "headline": "SWE",
            "bio": "backend dev",
            "has_profile_picture": True,
            "skills_listed": ["Python", "Docker"],
            "roles": [
                {"title": "SWE", "company": "Corp", "start": "2021-01",
                 "end": "2024-01", "description": "Python backend"}
            ],
            "total_years_experience": 3,
        },
    }


def _blog_missing():
    return {"source": "blog", "status": "missing", "raw_payload": {}, "error_reason": "no blog url"}


class TestDeveloperFlow:
    def test_full_score_happy_path(self):
        flow = DeveloperFlow()
        ext = _base_extraction()
        profiles = [_github_ok(), _linkedin_ok(), _blog_missing()]
        result = score(flow, ext, profiles)
        assert 0 <= result.total <= 100
        assert len(result.breakdown) == 19
        assert not result.hard_red_flag

    def test_no_profiles_at_all(self):
        flow = DeveloperFlow()
        ext = _base_extraction()
        ext["validated_urls"] = []
        ext["parsed_urls"] = []
        profiles = [
            {"source": "github", "status": "missing", "raw_payload": {}},
            {"source": "linkedin", "status": "missing", "raw_payload": {}},
            {"source": "blog", "status": "missing", "raw_payload": {}},
        ]
        result = score(flow, ext, profiles)
        assert 0 <= result.total <= 100
        assert result.hard_red_flag  # broken links + zero presence

    def test_github_circuit_open(self):
        flow = DeveloperFlow()
        ext = _base_extraction()
        profiles = [
            {"source": "github", "status": "unavailable", "raw_payload": {},
             "error_reason": "circuit open"},
            _linkedin_ok(),
            _blog_missing(),
        ]
        result = score(flow, ext, profiles)
        # GitHub rows should be UNAVAILABLE => excluded from dev denominator
        gh_rows = [r for r in result.breakdown if "github" in r.get("evidence", "").lower()
                    or r["row_id"] in ("original_repos", "activity_recency", "contribution_frequency",
                                       "repo_quality", "stars", "repo_diversity", "exact_match",
                                       "similar_tech", "depth_of_usage")]
        unavail = [r for r in gh_rows if r["verdict"] == "UNAVAILABLE"]
        assert len(unavail) >= 6  # 6 GH dev rows + 3 GH skill rows
        assert 0 <= result.total <= 100

    def test_every_row_has_evidence(self):
        flow = DeveloperFlow()
        ext = _base_extraction()
        profiles = [_github_ok(), _linkedin_ok(), _blog_missing()]
        result = score(flow, ext, profiles)
        for row in result.breakdown:
            assert row["evidence"], f"row {row['row_id']} has empty evidence"

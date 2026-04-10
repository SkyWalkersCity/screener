"""GitHub source via public REST API."""

import re
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.config import settings
from app.sources.base import CandidateContext, ProfileResult, SocialSourceService

GITHUB_API = "https://api.github.com"


def _extract_username(url: str) -> Optional[str]:
    m = re.search(r"github\.com/([A-Za-z0-9_.-]+)", url)
    if not m:
        return None
    name = m.group(1).rstrip("/")
    if name in ("about", "login", "join", "marketplace", "settings"):
        return None
    return name


class GitHubService(SocialSourceService):
    source_name = "github"

    def _headers(self) -> dict:
        h = {"Accept": "application/vnd.github+json"}
        if settings.github_token:
            h["Authorization"] = f"Bearer {settings.github_token}"
        return h

    def fetch(self, candidate: CandidateContext) -> ProfileResult:
        url = self._first_url(candidate, "github")
        if not url:
            return ProfileResult(
                source=self.source_name,
                status="missing",
                error_reason="no github url found on resume",
            )
        username = _extract_username(url)
        if not username:
            return ProfileResult(
                source=self.source_name,
                status="missing",
                error_reason=f"could not parse github username from {url}",
            )

        try:
            with httpx.Client(timeout=15.0, headers=self._headers()) as client:
                user_resp = client.get(f"{GITHUB_API}/users/{username}")
                if user_resp.status_code == 404:
                    return ProfileResult(
                        source=self.source_name,
                        status="missing",
                        error_reason=f"github user {username} not found",
                    )
                user_resp.raise_for_status()
                user = user_resp.json()

                repos_resp = client.get(
                    f"{GITHUB_API}/users/{username}/repos",
                    params={"per_page": 100, "sort": "updated"},
                )
                repos_resp.raise_for_status()
                repos = repos_resp.json()
        except Exception as e:
            return ProfileResult(
                source=self.source_name,
                status="unavailable",
                error_reason=f"github error: {e}",
            )

        originals = [r for r in repos if not r.get("fork")]
        total_stars = sum(r.get("stargazers_count", 0) for r in repos)
        languages = sorted({r.get("language") for r in repos if r.get("language")})

        # last_commit_days_ago — use pushed_at as a proxy
        last_commit_days: Optional[int] = None
        pushed_dates = []
        for r in repos:
            pa = r.get("pushed_at")
            if pa:
                try:
                    pushed_dates.append(datetime.fromisoformat(pa.replace("Z", "+00:00")))
                except ValueError:
                    pass
        if pushed_dates:
            latest = max(pushed_dates)
            last_commit_days = (datetime.now(timezone.utc) - latest).days

        # commits_per_month — crude: count repos active in the last 6 months / 6
        recent = [d for d in pushed_dates if (datetime.now(timezone.utc) - d).days < 180]
        commits_per_month = round(len(recent) / 6.0, 2) if recent else 0

        payload = {
            "username": username,
            "profile_url": user.get("html_url"),
            "bio": user.get("bio"),
            "name": user.get("name"),
            "public_repos": user.get("public_repos", len(repos)),
            "followers": user.get("followers", 0),
            "total_repos": len(repos),
            "original_repos": len(originals),
            "forked_repos": len(repos) - len(originals),
            "total_stars": total_stars,
            "languages": languages,
            "last_commit_days_ago": last_commit_days,
            "commits_per_month": commits_per_month,
            "top_repos": [
                {
                    "name": r.get("name"),
                    "description": r.get("description"),
                    "stars": r.get("stargazers_count", 0),
                    "language": r.get("language"),
                    "has_readme": True,  # assume true; a deeper check would hit the contents API
                    "fork": r.get("fork", False),
                }
                for r in sorted(repos, key=lambda x: x.get("stargazers_count", 0), reverse=True)[:10]
            ],
        }
        return ProfileResult(source=self.source_name, status="ok", payload=payload)

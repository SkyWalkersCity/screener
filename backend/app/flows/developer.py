"""Developer flow — all 19 rubric rows + matrix weights + hard flag.

Every row returns a RowResult with verdict + weight + points + evidence string.
Rules mirror plan.md §7.3 exactly. Do not edit weights without updating plan.md.
"""

import re
from typing import List

from app.flows.base import EvaluationFlow, HardFlagRule, RubricRow
from app.llm.client import get_llm
from app.scoring.types import RowResult, Verdict, points_for


# ---------- helpers ----------

def _verdict(v: Verdict, weight: int, row_id: str, matrix: str, source: str, evidence: str) -> RowResult:
    return RowResult(
        row_id=row_id,
        matrix=matrix,
        verdict=v,
        weight=weight,
        points=points_for(v, weight),
        evidence=evidence,
        source=source,
    )


def _profile(ctx: dict, source_name: str) -> dict:
    return ctx["profiles_by_source"].get(source_name, {})


def _status(ctx: dict, source_name: str) -> str:
    return _profile(ctx, source_name).get("_status", "missing")


# ---------- Presence (4 rows) ----------

def r_link_validity(ctx: dict) -> RowResult:
    urls = ctx["parsed_urls"]
    if not urls:
        return _verdict("PENALIZE", 1, "link_validity", "presence", "deterministic",
                        "no URLs on resume")
    import httpx
    broken = []
    try:
        with httpx.Client(timeout=8.0, follow_redirects=True) as client:
            for u in urls[:20]:
                try:
                    resp = client.head(u)
                    if resp.status_code >= 400:
                        resp = client.get(u)
                    if resp.status_code >= 400:
                        broken.append(u)
                except Exception:
                    broken.append(u)
    except Exception:
        return RowResult(
            row_id="link_validity", matrix="presence", verdict="UNAVAILABLE",
            weight=1, points=0, evidence="link checker unavailable", source="deterministic",
        )
    if broken:
        return _verdict("PENALIZE", 1, "link_validity", "presence", "deterministic",
                        f"{len(broken)} broken URL(s): {', '.join(broken[:3])}")
    return _verdict("REWARD", 1, "link_validity", "presence", "deterministic",
                    f"all {len(urls)} URLs reachable")


def r_presence_count(ctx: dict) -> RowResult:
    validated = ctx["validated_urls"]
    personal = {v["kind"] for v in validated if v.get("owned_by_candidate")}
    n = len({k for k in personal if k in ("github", "linkedin", "blog")})
    if n >= 2:
        return _verdict("REWARD", 1, "presence_count", "presence", "deterministic",
                        f"{n} platforms: {sorted(personal)}")
    if n == 1:
        return _verdict("NEUTRAL", 1, "presence_count", "presence", "deterministic",
                        f"only 1 platform: {sorted(personal)}")
    return _verdict("PENALIZE", 1, "presence_count", "presence", "deterministic",
                    "no personal platform URLs found")


def r_linkedin_experience_match(ctx: dict) -> RowResult:
    li = _profile(ctx, "linkedin")
    status = _status(ctx, "linkedin")
    if status == "unavailable":
        return RowResult(
            row_id="linkedin_experience_match", matrix="presence", verdict="UNAVAILABLE",
            weight=2, points=0, evidence="linkedin unavailable", source="llm",
        )
    if status == "missing":
        return _verdict("PENALIZE", 2, "linkedin_experience_match", "presence", "deterministic",
                        "no linkedin profile")
    llm = get_llm()
    verdict = llm.judge("linkedin_experience_match", {
        "resume_experience": ctx["experience"],
        "linkedin_roles": li.get("roles", []),
    })
    return _verdict(verdict.verdict, 2, "linkedin_experience_match", "presence", "llm", verdict.reason)


def r_profile_completeness(ctx: dict) -> RowResult:
    # Scored from LinkedIn fixture payload if present, else github profile if present.
    li = _profile(ctx, "linkedin")
    gh = _profile(ctx, "github")
    bio_ok = bool(li.get("bio") or gh.get("bio"))
    dp_ok = bool(li.get("has_profile_picture") or gh.get("profile_url"))
    headline_ok = bool(li.get("headline") or gh.get("name"))
    if bio_ok and dp_ok and headline_ok:
        return _verdict("REWARD", 1, "profile_completeness", "presence", "deterministic",
                        "bio + picture + headline all present")
    return _verdict("NEUTRAL", 1, "profile_completeness", "presence", "deterministic",
                    f"partial (bio={bio_ok}, dp={dp_ok}, headline={headline_ok}) — no penalty per spec")


# ---------- Developer Presence — GitHub (6 rows) ----------

def _gh_unavail(row_id: str, weight: int, matrix: str) -> RowResult:
    return RowResult(
        row_id=row_id, matrix=matrix, verdict="UNAVAILABLE",
        weight=weight, points=0, evidence="github unavailable: circuit open or fetch failed",
        source="deterministic",
    )


def _gh_missing(row_id: str, weight: int, matrix: str) -> RowResult:
    return _verdict("PENALIZE", weight, row_id, matrix, "deterministic",
                    "no github profile on resume")


def r_original_repos(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("original_repos", 2, "developer_presence")
    if status == "missing":
        return _gh_missing("original_repos", 2, "developer_presence")
    gh = _profile(ctx, "github")
    total = gh.get("total_repos", 0)
    originals = gh.get("original_repos", 0)
    if total == 0:
        return _verdict("PENALIZE", 2, "original_repos", "developer_presence", "deterministic",
                        "0 repos")
    ratio = originals / total
    if ratio >= 0.5:
        return _verdict("REWARD", 2, "original_repos", "developer_presence", "deterministic",
                        f"{originals}/{total} original ({ratio:.2f})")
    if ratio < 0.2:
        return _verdict("PENALIZE", 2, "original_repos", "developer_presence", "deterministic",
                        f"only {originals}/{total} original ({ratio:.2f})")
    return _verdict("NEUTRAL", 2, "original_repos", "developer_presence", "deterministic",
                    f"{originals}/{total} original ({ratio:.2f})")


def r_activity_recency(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("activity_recency", 1, "developer_presence")
    if status == "missing":
        return _gh_missing("activity_recency", 1, "developer_presence")
    gh = _profile(ctx, "github")
    days = gh.get("last_commit_days_ago")
    if days is None:
        return _verdict("PENALIZE", 1, "activity_recency", "developer_presence", "deterministic",
                        "no commit history")
    if days < 90:
        return _verdict("REWARD", 1, "activity_recency", "developer_presence", "deterministic",
                        f"last commit {days}d ago")
    if days > 365:
        return _verdict("PENALIZE", 1, "activity_recency", "developer_presence", "deterministic",
                        f"last commit {days}d ago (>365d)")
    return _verdict("NEUTRAL", 1, "activity_recency", "developer_presence", "deterministic",
                    f"last commit {days}d ago")


def r_contribution_frequency(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("contribution_frequency", 1, "developer_presence")
    if status == "missing":
        return _gh_missing("contribution_frequency", 1, "developer_presence")
    gh = _profile(ctx, "github")
    cpm = gh.get("commits_per_month", 0) or 0
    if cpm >= 1:
        return _verdict("REWARD", 1, "contribution_frequency", "developer_presence", "deterministic",
                        f"~{cpm} commits/mo")
    if cpm < 1:
        return _verdict("PENALIZE", 1, "contribution_frequency", "developer_presence", "deterministic",
                        f"~{cpm} commits/mo (<1)")
    return _verdict("NEUTRAL", 1, "contribution_frequency", "developer_presence", "deterministic",
                    f"~{cpm} commits/mo")


def r_repo_quality(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("repo_quality", 1, "developer_presence")
    if status == "missing":
        return _gh_missing("repo_quality", 1, "developer_presence")
    gh = _profile(ctx, "github")
    llm = get_llm()
    verdict = llm.judge("repo_quality", {
        "top_repos": gh.get("top_repos", []),
    })
    return _verdict(verdict.verdict, 1, "repo_quality", "developer_presence", "llm", verdict.reason)


def r_stars(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("stars", 1, "developer_presence")
    if status == "missing":
        return _gh_missing("stars", 1, "developer_presence")
    gh = _profile(ctx, "github")
    stars = gh.get("total_stars", 0)
    if stars >= 10:
        return _verdict("REWARD", 1, "stars", "developer_presence", "deterministic",
                        f"{stars} total stars")
    if stars == 0:
        return _verdict("PENALIZE", 1, "stars", "developer_presence", "deterministic",
                        "0 stars")
    return _verdict("NEUTRAL", 1, "stars", "developer_presence", "deterministic",
                    f"{stars} total stars")


def r_repo_diversity(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("repo_diversity", 1, "developer_presence")
    if status == "missing":
        return _gh_missing("repo_diversity", 1, "developer_presence")
    gh = _profile(ctx, "github")
    n = gh.get("original_repos", 0)
    if n >= 3:
        return _verdict("REWARD", 1, "repo_diversity", "developer_presence", "deterministic",
                        f"{n} non-fork repos")
    if n == 0:
        return _verdict("PENALIZE", 1, "repo_diversity", "developer_presence", "deterministic",
                        "0 non-fork repos")
    return _verdict("NEUTRAL", 1, "repo_diversity", "developer_presence", "deterministic",
                    f"{n} non-fork repos")


# ---------- Developer Presence — LinkedIn (2 rows) ----------

def r_software_roles(ctx: dict) -> RowResult:
    status = _status(ctx, "linkedin")
    if status == "unavailable":
        return RowResult(
            row_id="software_roles", matrix="developer_presence", verdict="UNAVAILABLE",
            weight=2, points=0, evidence="linkedin unavailable", source="llm",
        )
    if status == "missing":
        return _verdict("PENALIZE", 2, "software_roles", "developer_presence", "deterministic",
                        "no linkedin profile")
    li = _profile(ctx, "linkedin")
    llm = get_llm()
    verdict = llm.judge("software_roles", {"roles": li.get("roles", [])})
    return _verdict(verdict.verdict, 2, "software_roles", "developer_presence", "llm", verdict.reason)


def r_experience_depth(ctx: dict) -> RowResult:
    status = _status(ctx, "linkedin")
    if status == "unavailable":
        return RowResult(
            row_id="experience_depth", matrix="developer_presence", verdict="UNAVAILABLE",
            weight=1, points=0, evidence="linkedin unavailable", source="deterministic",
        )
    if status == "missing":
        return _verdict("PENALIZE", 1, "experience_depth", "developer_presence", "deterministic",
                        "no linkedin profile")
    li = _profile(ctx, "linkedin")
    li_years = li.get("total_years_experience") or 0
    # Estimate resume years from experience entries.
    resume_years = 0
    for exp in ctx["experience"]:
        start = exp.get("start", "")
        end = exp.get("end", "")
        m_start = re.match(r"(\d{4})", start or "")
        if end == "present" or end == "":
            from datetime import datetime
            m_end = str(datetime.utcnow().year)
        else:
            mm = re.match(r"(\d{4})", end or "")
            m_end = mm.group(1) if mm else None
        if m_start and m_end:
            resume_years += max(0, int(m_end) - int(m_start.group(1)))
    if abs(li_years - resume_years) <= 1:
        return _verdict("REWARD", 1, "experience_depth", "developer_presence", "deterministic",
                        f"linkedin={li_years}y, resume={resume_years}y (match ±1)")
    return _verdict("PENALIZE", 1, "experience_depth", "developer_presence", "deterministic",
                    f"linkedin={li_years}y vs resume={resume_years}y (mismatch)")


# ---------- Developer Presence — Blogs (2 rows) ----------

def r_authorship(ctx: dict) -> RowResult:
    status = _status(ctx, "blog")
    if status == "unavailable":
        return RowResult(
            row_id="authorship", matrix="developer_presence", verdict="UNAVAILABLE",
            weight=1, points=0, evidence="blog unavailable", source="llm",
        )
    if status == "missing":
        return _verdict("PENALIZE", 1, "authorship", "developer_presence", "deterministic",
                        "no blog url on resume")
    blog = _profile(ctx, "blog")
    llm = get_llm()
    verdict = llm.judge("authorship", {
        "blog_author": blog.get("author"),
        "blog_title": blog.get("title"),
        "blog_excerpt": blog.get("excerpt", "")[:500],
        "candidate_experience": ctx["experience"],
    })
    return _verdict(verdict.verdict, 1, "authorship", "developer_presence", "llm", verdict.reason)


def r_technical_depth(ctx: dict) -> RowResult:
    status = _status(ctx, "blog")
    if status == "unavailable":
        return RowResult(
            row_id="technical_depth", matrix="developer_presence", verdict="UNAVAILABLE",
            weight=2, points=0, evidence="blog unavailable", source="llm",
        )
    if status == "missing":
        return _verdict("PENALIZE", 2, "technical_depth", "developer_presence", "deterministic",
                        "no blog url on resume")
    blog = _profile(ctx, "blog")
    llm = get_llm()
    verdict = llm.judge("technical_depth", {
        "title": blog.get("title"),
        "excerpt": blog.get("excerpt", "")[:2000],
    })
    return _verdict(verdict.verdict, 2, "technical_depth", "developer_presence", "llm", verdict.reason)


# ---------- Skill Match — GitHub (3 rows) ----------

def r_exact_match(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("exact_match", 2, "skill_match")
    if status == "missing":
        return _gh_missing("exact_match", 2, "skill_match")
    gh = _profile(ctx, "github")
    claimed = {s.lower() for s in ctx["skills"]}
    detected = {l.lower() for l in gh.get("languages", []) if l}
    if not claimed:
        return _verdict("NEUTRAL", 2, "exact_match", "skill_match", "deterministic",
                        "no skills claimed on resume")
    overlap = claimed & detected
    ratio = len(overlap) / len(claimed)
    if ratio >= 0.5:
        return _verdict("REWARD", 2, "exact_match", "skill_match", "deterministic",
                        f"{len(overlap)}/{len(claimed)} claimed skills present ({ratio:.2f})")
    if ratio == 0:
        return _verdict("PENALIZE", 2, "exact_match", "skill_match", "deterministic",
                        "none of the claimed skills found in github languages")
    return _verdict("NEUTRAL", 2, "exact_match", "skill_match", "deterministic",
                    f"{len(overlap)}/{len(claimed)} overlap ({ratio:.2f})")


def r_similar_tech(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("similar_tech", 1, "skill_match")
    if status == "missing":
        return _gh_missing("similar_tech", 1, "skill_match")
    gh = _profile(ctx, "github")
    llm = get_llm()
    verdict = llm.judge("similar_tech", {
        "claimed_skills": ctx["skills"],
        "detected_languages": gh.get("languages", []),
    })
    return _verdict(verdict.verdict, 1, "similar_tech", "skill_match", "llm", verdict.reason)


def r_depth_of_usage(ctx: dict) -> RowResult:
    status = _status(ctx, "github")
    if status == "unavailable":
        return _gh_unavail("depth_of_usage", 2, "skill_match")
    if status == "missing":
        return _gh_missing("depth_of_usage", 2, "skill_match")
    gh = _profile(ctx, "github")
    llm = get_llm()
    verdict = llm.judge("depth_of_usage", {
        "claimed_skills": ctx["skills"],
        "top_repos": gh.get("top_repos", []),
    })
    return _verdict(verdict.verdict, 2, "depth_of_usage", "skill_match", "llm", verdict.reason)


# ---------- Skill Match — LinkedIn (2 rows) ----------

def r_skills_listed(ctx: dict) -> RowResult:
    status = _status(ctx, "linkedin")
    if status == "unavailable":
        return RowResult(
            row_id="skills_listed", matrix="skill_match", verdict="UNAVAILABLE",
            weight=1, points=0, evidence="linkedin unavailable", source="deterministic",
        )
    if status == "missing":
        return _verdict("NEUTRAL", 1, "skills_listed", "skill_match", "deterministic",
                        "no linkedin (no penalty per spec)")
    li = _profile(ctx, "linkedin")
    listed = {s.lower() for s in li.get("skills_listed", [])}
    claimed = {s.lower() for s in ctx["skills"]}
    if not claimed:
        return _verdict("NEUTRAL", 1, "skills_listed", "skill_match", "deterministic",
                        "no skills on resume")
    overlap = claimed & listed
    ratio = len(overlap) / len(claimed)
    if ratio >= 0.5:
        return _verdict("REWARD", 1, "skills_listed", "skill_match", "deterministic",
                        f"{len(overlap)}/{len(claimed)} match ({ratio:.2f})")
    return _verdict("NEUTRAL", 1, "skills_listed", "skill_match", "deterministic",
                    f"{len(overlap)}/{len(claimed)} match (no penalty per spec)")


def r_role_alignment(ctx: dict) -> RowResult:
    status = _status(ctx, "linkedin")
    if status == "unavailable":
        return RowResult(
            row_id="role_alignment", matrix="skill_match", verdict="UNAVAILABLE",
            weight=2, points=0, evidence="linkedin unavailable", source="llm",
        )
    if status == "missing":
        return _verdict("PENALIZE", 2, "role_alignment", "skill_match", "deterministic",
                        "no linkedin profile")
    li = _profile(ctx, "linkedin")
    llm = get_llm()
    verdict = llm.judge("role_alignment", {
        "roles": li.get("roles", []),
        "claimed_skills": ctx["skills"],
    })
    return _verdict(verdict.verdict, 2, "role_alignment", "skill_match", "llm", verdict.reason)


# ---------- Hard flag ----------

def _hard_red_flag_predicate(rows: List[RowResult]) -> bool:
    lv = next((r for r in rows if r.row_id == "link_validity"), None)
    pc = next((r for r in rows if r.row_id == "presence_count"), None)
    return bool(lv and pc and lv.verdict == "PENALIZE" and pc.verdict == "PENALIZE")


# ---------- Flow ----------

class DeveloperFlow(EvaluationFlow):
    flow_id = "developer"
    matrix_weights = {
        "presence": 0.20,
        "developer_presence": 0.50,
        "skill_match": 0.30,
    }
    rubric: List[RubricRow] = [
        RubricRow("link_validity", "presence", 1, "deterministic", r_link_validity),
        RubricRow("presence_count", "presence", 1, "deterministic", r_presence_count),
        RubricRow("linkedin_experience_match", "presence", 2, "llm", r_linkedin_experience_match),
        RubricRow("profile_completeness", "presence", 1, "deterministic", r_profile_completeness),

        RubricRow("original_repos", "developer_presence", 2, "deterministic", r_original_repos),
        RubricRow("activity_recency", "developer_presence", 1, "deterministic", r_activity_recency),
        RubricRow("contribution_frequency", "developer_presence", 1, "deterministic", r_contribution_frequency),
        RubricRow("repo_quality", "developer_presence", 1, "llm", r_repo_quality),
        RubricRow("stars", "developer_presence", 1, "deterministic", r_stars),
        RubricRow("repo_diversity", "developer_presence", 1, "deterministic", r_repo_diversity),
        RubricRow("software_roles", "developer_presence", 2, "llm", r_software_roles),
        RubricRow("experience_depth", "developer_presence", 1, "deterministic", r_experience_depth),
        RubricRow("authorship", "developer_presence", 1, "llm", r_authorship),
        RubricRow("technical_depth", "developer_presence", 2, "llm", r_technical_depth),

        RubricRow("exact_match", "skill_match", 2, "deterministic", r_exact_match),
        RubricRow("similar_tech", "skill_match", 1, "llm", r_similar_tech),
        RubricRow("depth_of_usage", "skill_match", 2, "llm", r_depth_of_usage),
        RubricRow("skills_listed", "skill_match", 1, "deterministic", r_skills_listed),
        RubricRow("role_alignment", "skill_match", 2, "llm", r_role_alignment),
    ]
    hard_flag_rules = [
        HardFlagRule("broken_links_and_zero_presence", _hard_red_flag_predicate),
    ]

    def build_context(self, extraction: dict, profiles: List[dict]) -> dict:
        profiles_by_source = {}
        for p in profiles:
            payload = dict(p.get("raw_payload") or {})
            payload["_status"] = p.get("status", "missing")
            profiles_by_source[p.get("source")] = payload
        return {
            "parsed_urls": extraction.get("parsed_urls", []),
            "validated_urls": extraction.get("validated_urls", []),
            "skills": extraction.get("skills", []),
            "experience": extraction.get("experience", []),
            "projects": extraction.get("projects", []),
            "profiles_by_source": profiles_by_source,
        }

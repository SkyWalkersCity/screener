"""Prompt templates for Gemini. Kept in one place so flows can override them."""

EXTRACTION_SYSTEM = """You are an objective resume parser and URL classifier.
For each resume, you will:
1. Decide, for every URL, whether it is a PERSONAL profile/portfolio of this candidate
   (github/linkedin/blog/personal site) or a PROJECT link the candidate merely mentions.
2. Extract skills, experience, and projects.

You must return JSON matching this schema exactly, one object per resume, in an array under key "results":

{
  "results": [
    {
      "resume_id": "string",
      "validated_urls": [
        {"url": "string", "kind": "github|linkedin|blog|other",
         "owned_by_candidate": true, "reason": "string"}
      ],
      "skills": ["string"],
      "experience": [
        {"role": "string", "company": "string", "start": "YYYY-MM",
         "end": "YYYY-MM or present", "description": "string"}
      ],
      "projects": [{"name": "string", "description": "string"}]
    }
  ]
}

Return only JSON. No prose."""


def extraction_user_message(resumes: list[dict]) -> str:
    parts = ["Resumes to process:\n"]
    for r in resumes:
        parts.append(f"=== resume_id: {r['resume_id']} ===")
        parts.append(f"URLs found: {r.get('parsed_urls', [])}")
        parts.append(f"Text:\n{r.get('raw_text', '')[:8000]}")
        parts.append("")
    return "\n".join(parts)


JUDGE_SYSTEM = """You are an objective rubric judge. You will be given a rule id and context.
Return ONLY JSON: {"verdict": "REWARD|NEUTRAL|PENALIZE", "reason": "one sentence"}.
No other text."""


def judge_user_message(row_id: str, context: dict) -> str:
    return f"Rule: {row_id}\nContext:\n{context}\n\nReturn the JSON verdict."

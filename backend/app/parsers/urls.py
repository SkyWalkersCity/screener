import re
from typing import List

URL_RE = re.compile(
    r"(https?://[^\s,;)\]<>\"']+|(?:www\.)[^\s,;)\]<>\"']+)",
    re.IGNORECASE,
)


def extract_urls(text: str) -> List[str]:
    if not text:
        return []
    raw = URL_RE.findall(text)
    cleaned = []
    seen = set()
    for url in raw:
        url = url.rstrip(".,);:!?")
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url
        if url not in seen:
            seen.add(url)
            cleaned.append(url)
    return cleaned


def classify_url(url: str) -> str:
    u = url.lower()
    if "github.com" in u:
        return "github"
    if "linkedin.com" in u:
        return "linkedin"
    if any(s in u for s in ("medium.com", "substack.com", "dev.to", "hashnode", "blog")):
        return "blog"
    return "other"

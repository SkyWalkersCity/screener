"""Blog source. Fetches the first blog URL (if any), pulls title + a rough word count
+ excerpts, so the LLM judges downstream have something to chew on.
"""

import httpx
from bs4 import BeautifulSoup

from app.sources.base import CandidateContext, ProfileResult, SocialSourceService


class BlogService(SocialSourceService):
    source_name = "blog"

    def fetch(self, candidate: CandidateContext) -> ProfileResult:
        url = self._first_url(candidate, "blog")
        if not url:
            return ProfileResult(
                source=self.source_name,
                status="missing",
                error_reason="no blog url found on resume",
            )

        try:
            with httpx.Client(
                timeout=15.0,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 ResumeScreener/1.0"},
            ) as client:
                resp = client.get(url)
                resp.raise_for_status()
                html = resp.text
        except Exception as e:
            return ProfileResult(
                source=self.source_name,
                status="unavailable",
                error_reason=f"blog fetch error: {e}",
            )

        soup = BeautifulSoup(html, "html.parser")
        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        # collect paragraph text
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        full_text = " ".join(paragraphs)
        word_count = len(full_text.split())

        # look for author meta
        author = None
        for meta in soup.find_all("meta"):
            if meta.get("name", "").lower() == "author":
                author = meta.get("content")
                break

        payload = {
            "url": url,
            "title": title,
            "author": author,
            "word_count": word_count,
            "excerpt": full_text[:2000],
        }
        return ProfileResult(source=self.source_name, status="ok", payload=payload)

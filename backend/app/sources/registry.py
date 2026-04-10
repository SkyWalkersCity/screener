"""Keyed by flow_id → list of source classes. Adding a new flow or source is one line."""

from typing import Dict, List, Type

from app.sources.base import SocialSourceService
from app.sources.blog import BlogService
from app.sources.github import GitHubService
from app.sources.linkedin import LinkedInService

SOURCES_BY_FLOW: Dict[str, List[Type[SocialSourceService]]] = {
    "developer": [GitHubService, LinkedInService, BlogService],
    # TODO: product -> [LinkedInService, BlogService, ...]
    # TODO: hr      -> [LinkedInService, ...]
}


def get_sources_for_flow(flow_id: str) -> List[SocialSourceService]:
    classes = SOURCES_BY_FLOW.get(flow_id, [])
    return [cls() for cls in classes]

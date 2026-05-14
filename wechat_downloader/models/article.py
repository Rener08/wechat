from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(slots=True)
class ArticleListItem:
    title: str
    url: str
    publish_time: str
    is_original: bool = False
    read_count: int | None = None


@dataclass(slots=True)
class ArticleRecord:
    title: str
    url: str
    author: str
    publish_time: str
    content_html: str
    content_text: str
    status: str = "success"
    error: Optional[str] = None

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(slots=True)
class AccountInfo:
    account_id: str
    account_name: str
    source_article_url: str
    profile_url: str
    avatar_url: Optional[str] = None
    desc: Optional[str] = None

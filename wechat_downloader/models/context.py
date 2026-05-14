from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .enums import ContextStatus


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class ContextTokenSet:
    account_id: str
    raw_payload: Dict[str, Any]
    acquired_at: str = field(default_factory=utc_now_iso)
    expires_at: Optional[str] = None
    status: ContextStatus = ContextStatus.READY
    last_used_at: Optional[str] = None

    def is_usable(self) -> bool:
        return self.status == ContextStatus.READY

    def touch(self) -> None:
        self.last_used_at = utc_now_iso()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "account_id": self.account_id,
            "raw_payload": self.raw_payload,
            "acquired_at": self.acquired_at,
            "expires_at": self.expires_at,
            "status": self.status.value,
            "last_used_at": self.last_used_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ContextTokenSet":
        return cls(
            account_id=data["account_id"],
            raw_payload=data.get("raw_payload", {}),
            acquired_at=data.get("acquired_at", utc_now_iso()),
            expires_at=data.get("expires_at"),
            status=ContextStatus(data.get("status", ContextStatus.READY.value)),
            last_used_at=data.get("last_used_at"),
        )

from __future__ import annotations

from typing import Any, Dict, Optional

from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.enums import ContextStatus
from wechat_downloader.storage.session_store import SessionStore


class ContextAcquireError(RuntimeError):
    pass


class ContextManager:
    REQUIRED_KEYS = {"key", "uin"}

    def __init__(self, session_store: Optional[SessionStore] = None) -> None:
        self.session_store = session_store or SessionStore()
        self._waiting_account_id: Optional[str] = None

    @property
    def waiting_account_id(self) -> Optional[str]:
        return self._waiting_account_id

    def start_waiting(self, account: AccountInfo) -> None:
        self._waiting_account_id = account.account_id

    def ingest_context_payload(
        self, account_id: str, payload: Dict[str, Any]
    ) -> ContextTokenSet:
        if self._waiting_account_id and account_id != self._waiting_account_id:
            raise ContextAcquireError(
                f"当前等待账号 {self._waiting_account_id}，收到的 payload 属于 {account_id}"
            )

        missing = self.REQUIRED_KEYS.difference(payload.keys())
        if missing:
            raise ContextAcquireError(
                f"payload 缺少必要字段: {', '.join(sorted(missing))}"
            )

        context = ContextTokenSet(
            account_id=account_id,
            raw_payload=payload,
            status=ContextStatus.READY,
        )
        self.session_store.save_context(context)
        self._waiting_account_id = None
        return context

    def get_valid_context(self, account_id: str) -> Optional[ContextTokenSet]:
        context = self.session_store.get_context(account_id)
        if context and context.is_usable():
            return context
        return None

    def invalidate(self, account_id: str) -> None:
        context = self.session_store.get_context(account_id)
        if not context:
            return
        context.status = ContextStatus.INVALID
        self.session_store.save_context(context)

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from wechat_downloader.models.context import ContextTokenSet


class SessionStore:
    def __init__(self, storage_path: Optional[Path] = None) -> None:
        self.storage_path = storage_path or (
            Path.home() / ".wechat_downloader_sessions.json"
        )
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def _read_all(self) -> dict:
        if not self.storage_path.exists():
            return {}
        try:
            return json.loads(self.storage_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def _write_all(self, data: dict) -> None:
        self.storage_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def save_context(self, context: ContextTokenSet) -> None:
        data = self._read_all()
        data[context.account_id] = context.to_dict()
        self._write_all(data)

    def get_context(self, account_id: str) -> Optional[ContextTokenSet]:
        data = self._read_all()
        payload = data.get(account_id)
        if not payload:
            return None
        return ContextTokenSet.from_dict(payload)

    def delete_context(self, account_id: str) -> None:
        data = self._read_all()
        if account_id in data:
            del data[account_id]
            self._write_all(data)

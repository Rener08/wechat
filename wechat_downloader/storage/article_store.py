from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from wechat_downloader.models.article import ArticleRecord


class ArticleStore:
    def __init__(self, storage_path: Optional[Path] = None) -> None:
        self.storage_path = storage_path or (
            Path.home() / ".wechat_downloader_articles.json"
        )
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def _read_all(self) -> Dict[str, Any]:
        if not self.storage_path.exists():
            return {}
        try:
            return json.loads(self.storage_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def _write_all(self, data: Dict[str, Any]) -> None:
        self.storage_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def has_url(self, url: str) -> bool:
        data = self._read_all()
        return url in data

    def mark_downloaded(
        self,
        record: ArticleRecord,
        output_dir: str | None = None,
    ) -> None:
        data = self._read_all()
        data[record.url] = {
            "title": record.title,
            "url": record.url,
            "author": record.author,
            "publish_time": record.publish_time,
            "status": record.status,
            "output_dir": output_dir,
        }
        self._write_all(data)

    def get_by_url(self, url: str) -> Optional[Dict[str, Any]]:
        return self._read_all().get(url)

    def list_recent(self, limit: int = 50) -> Dict[str, Any]:
        data = self._read_all()
        items = list(data.items())
        items = items[-limit:]
        return dict(items)

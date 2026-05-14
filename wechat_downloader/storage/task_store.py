from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


class TaskStore:
    def __init__(self, storage_path: Optional[Path] = None) -> None:
        self.storage_path = storage_path or (
            Path.home() / ".wechat_downloader_tasks.json"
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

    def create_task(self, task_id: str, payload: Dict[str, Any]) -> None:
        data = self._read_all()
        data[task_id] = payload
        self._write_all(data)

    def update_task(self, task_id: str, patch: Dict[str, Any]) -> None:
        data = self._read_all()
        current = data.get(task_id, {})
        current.update(patch)
        data[task_id] = current
        self._write_all(data)

    def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        return self._read_all().get(task_id)

    def list_tasks(self) -> Dict[str, Any]:
        return self._read_all()

    def list_recent_tasks(self, limit: int = 20) -> List[Dict[str, Any]]:
        tasks = list(self._read_all().values())

        def sort_key(item: Dict[str, Any]) -> str:
            return str(item.get("started_at", ""))

        tasks.sort(key=sort_key, reverse=True)
        return tasks[:limit]

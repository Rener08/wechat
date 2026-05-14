from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


class ConfigStore:
    def __init__(self, storage_path: Optional[Path] = None) -> None:
        self.storage_path = storage_path or (
            Path.home() / ".wechat_downloader_config.json"
        )
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> Dict[str, Any]:
        if not self.storage_path.exists():
            return {}
        try:
            return json.loads(self.storage_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def save(self, config: Dict[str, Any]) -> None:
        self.storage_path.write_text(
            json.dumps(config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def update(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        data = self.load()
        data.update(patch)
        self.save(data)
        return data

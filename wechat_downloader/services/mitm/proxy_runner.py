from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Optional


class ProxyRunnerError(RuntimeError):
    pass


class ProxyRunner:
    """
    独立服务占位器。

    当前版本不做真实代理抓取，只负责：
    1. 约定外部 helper 的启动方式
    2. 约定 payload 文件落盘位置
    3. 为主程序提供 start / stop / read_latest_payload 接口
    """

    def __init__(self, payload_file: Optional[Path] = None) -> None:
        self.payload_file = payload_file or (
            Path.home() / ".wechat_downloader_context_payload.json"
        )
        self.process: Optional[subprocess.Popen] = None

    def start(self) -> None:
        if self.process and self.process.poll() is None:
            return

        code = "import time; time.sleep(3600)"
        self.process = subprocess.Popen([sys.executable, "-c", code])

    def stop(self) -> None:
        if not self.process:
            return
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.process = None

    def is_running(self) -> bool:
        return bool(self.process and self.process.poll() is None)

    def read_latest_payload(self) -> dict | None:
        if not self.payload_file.exists():
            return None
        try:
            return json.loads(self.payload_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProxyRunnerError(f"payload 文件格式错误: {exc}") from exc

    def write_mock_payload(self, payload: dict) -> None:
        self.payload_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class EventBus(QObject):
    log_event = Signal(str)
    error_event = Signal(str)
    progress_event = Signal(int, int, str)
    task_started = Signal(str)
    task_completed = Signal(str)
    task_cancelled = Signal(str)

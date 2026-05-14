"""
Lightweight event bus for in-process communication between core engine and GUI.
This avoids hard dependency on PySide for unit tests while providing a familiar
publisher-subscriber interface used by the Wave 1 skeleton.
"""


class Signal:
    def __init__(self):
        self._slots = []

    def connect(self, func):
        if callable(func):
            self._slots.append(func)
        return func

    def emit(self, *args, **kwargs):
        for slot in list(self._slots):
            slot(*args, **kwargs)


class EventBus:
    # Basic signals used by TaskRunner and GUI hooks
    log_event = Signal()
    error_event = Signal()
    progress_event = Signal()
    task_started = Signal()
    task_completed = Signal()
    task_cancelled = Signal()

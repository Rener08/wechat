from __future__ import annotations

from typing import Callable

from wechat_downloader.models.enums import AppState

StateListener = Callable[[AppState, AppState], None]


class InvalidStateTransitionError(RuntimeError):
    pass


class StateController:
    _allowed_transitions: dict[AppState, set[AppState]] = {
        AppState.IDLE: {
            AppState.ARTICLE_URL_READY,
            AppState.FAILED,
        },
        AppState.ARTICLE_URL_READY: {
            AppState.ACCOUNT_RESOLVED,
            AppState.FAILED,
            AppState.IDLE,
        },
        AppState.ACCOUNT_RESOLVED: {
            AppState.WAITING_WECHAT_CONTEXT,
            AppState.FAILED,
            AppState.IDLE,
        },
        AppState.WAITING_WECHAT_CONTEXT: {
            AppState.CONTEXT_READY,
            AppState.FAILED,
            AppState.CANCELLED,
        },
        AppState.CONTEXT_READY: {
            AppState.BATCH_CONFIG_READY,
            AppState.FAILED,
            AppState.IDLE,
        },
        AppState.BATCH_CONFIG_READY: {
            AppState.FETCHING_ARTICLE_LIST,
            AppState.FAILED,
            AppState.IDLE,
        },
        AppState.FETCHING_ARTICLE_LIST: {
            AppState.DOWNLOADING_ARTICLES,
            AppState.FAILED,
            AppState.CANCELLED,
        },
        AppState.DOWNLOADING_ARTICLES: {
            AppState.EXPORTING,
            AppState.FAILED,
            AppState.CANCELLED,
        },
        AppState.EXPORTING: {
            AppState.COMPLETED,
            AppState.FAILED,
            AppState.CANCELLED,
        },
        AppState.COMPLETED: {
            AppState.IDLE,
        },
        AppState.FAILED: {
            AppState.IDLE,
        },
        AppState.CANCELLED: {
            AppState.IDLE,
        },
    }

    def __init__(self, initial_state: AppState = AppState.IDLE) -> None:
        self._state = initial_state
        self._listeners: list[StateListener] = []

    @property
    def state(self) -> AppState:
        return self._state

    def can_transition(self, new_state: AppState) -> bool:
        return new_state in self._allowed_transitions.get(self._state, set())

    def transition(self, new_state: AppState) -> None:
        if not self.can_transition(new_state):
            raise InvalidStateTransitionError(
                f"非法状态迁移: {self._state.value} -> {new_state.value}"
            )
        old_state = self._state
        self._state = new_state
        for listener in self._listeners:
            listener(old_state, new_state)

    def subscribe(self, listener: StateListener) -> None:
        self._listeners.append(listener)

import pytest

from wechat_downloader.gui.state_controller import (
    InvalidStateTransitionError,
    StateController,
)
from wechat_downloader.models.enums import AppState


def test_state_controller_happy_path():
    controller = StateController()

    controller.transition(AppState.ARTICLE_URL_READY)
    controller.transition(AppState.ACCOUNT_RESOLVED)
    controller.transition(AppState.WAITING_WECHAT_CONTEXT)
    controller.transition(AppState.CONTEXT_READY)
    controller.transition(AppState.BATCH_CONFIG_READY)

    assert controller.state == AppState.BATCH_CONFIG_READY


def test_state_controller_invalid_transition():
    controller = StateController()

    with pytest.raises(InvalidStateTransitionError):
        controller.transition(AppState.CONTEXT_READY)

import pytest

from wechat_downloader.core.context_manager import ContextAcquireError, ContextManager
from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.enums import ContextStatus
from wechat_downloader.storage.session_store import SessionStore


def test_context_manager_ingest_and_get(tmp_path):
    store = SessionStore(tmp_path / "sessions.json")
    manager = ContextManager(store)

    account = AccountInfo(
        account_id="biz_123",
        account_name="demo",
        source_article_url="https://example.com?a=1",
        profile_url="https://example.com/profile",
    )

    manager.start_waiting(account)
    context = manager.ingest_context_payload(
        "biz_123",
        {"key": "k1", "uin": "u1", "__biz": "biz_123"},
    )

    assert context.account_id == "biz_123"
    loaded = manager.get_valid_context("biz_123")
    assert loaded is not None
    assert loaded.raw_payload["key"] == "k1"


def test_context_manager_missing_keys(tmp_path):
    store = SessionStore(tmp_path / "sessions.json")
    manager = ContextManager(store)

    account = AccountInfo(
        account_id="biz_123",
        account_name="demo",
        source_article_url="https://example.com?a=1",
        profile_url="https://example.com/profile",
    )

    manager.start_waiting(account)

    with pytest.raises(ContextAcquireError):
        manager.ingest_context_payload("biz_123", {"key": "k1"})


def test_context_manager_invalidate(tmp_path):
    store = SessionStore(tmp_path / "sessions.json")
    manager = ContextManager(store)

    account = AccountInfo(
        account_id="biz_123",
        account_name="demo",
        source_article_url="https://example.com?a=1",
        profile_url="https://example.com/profile",
    )

    manager.start_waiting(account)
    manager.ingest_context_payload("biz_123", {"key": "k1", "uin": "u1"})
    manager.invalidate("biz_123")

    raw = store.get_context("biz_123")
    assert raw is not None
    assert raw.status == ContextStatus.INVALID
    assert manager.get_valid_context("biz_123") is None

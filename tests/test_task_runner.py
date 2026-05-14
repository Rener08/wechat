from pathlib import Path

from wechat_downloader.core.downloader import StubArticleDownloader
from wechat_downloader.core.exporters import ExportManager
from wechat_downloader.core.history_fetcher import StubHistoryFetcher
from wechat_downloader.core.task_runner import TaskRunner
from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.task import BatchTaskConfig
from wechat_downloader.storage.article_store import ArticleStore
from wechat_downloader.storage.task_store import TaskStore


class DummySignal:
    def __init__(self):
        self.calls = []

    def emit(self, *args):
        self.calls.append(args)


class DummyEventBus:
    def __init__(self):
        self.log_event = DummySignal()
        self.error_event = DummySignal()
        self.progress_event = DummySignal()
        self.task_started = DummySignal()
        self.task_completed = DummySignal()
        self.task_cancelled = DummySignal()


def test_task_runner_batch_success(tmp_path):
    bus = DummyEventBus()
    export_manager = ExportManager(tmp_path / "exports")
    task_store = TaskStore(tmp_path / "tasks.json")
    article_store = ArticleStore(tmp_path / "articles.json")

    runner = TaskRunner(
        event_bus=bus,
        history_fetcher=StubHistoryFetcher(),
        article_downloader=StubArticleDownloader(),
        export_manager=export_manager,
        task_store=task_store,
        article_store=article_store,
    )

    account = AccountInfo(
        account_id="biz_123",
        account_name="demo",
        source_article_url="https://example.com",
        profile_url="https://example.com/profile",
    )
    context = ContextTokenSet(
        account_id="biz_123",
        raw_payload={"key": "k1", "uin": "u1"},
    )
    config = BatchTaskConfig(
        wait_seconds=0,
        export_md=True,
        export_html=True,
    )

    task_id = runner.start_batch(account, context, config)
    runner.wait(timeout=3)

    task = task_store.get_task(task_id)
    assert task is not None
    assert task["status"] == "completed"
    assert task["success_count"] >= 1
    assert len(bus.task_started.calls) == 1
    assert len(bus.task_completed.calls) == 1

    exported_root = tmp_path / "exports"
    assert exported_root.exists()
    assert any(exported_root.rglob("*.md"))
    assert any(exported_root.rglob("*.html"))
    assert any(exported_root.rglob("*.txt"))

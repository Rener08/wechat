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


def test_task_detail_flow(tmp_path):
    bus = DummyEventBus()
    output_dir = tmp_path / "exports"
    task_store = TaskStore(tmp_path / "tasks.json")
    article_store = ArticleStore(tmp_path / "articles.json")

    runner = TaskRunner(
        event_bus=bus,
        history_fetcher=StubHistoryFetcher(),
        article_downloader=StubArticleDownloader(),
        export_manager=ExportManager(output_dir),
        task_store=task_store,
        article_store=article_store,
    )

    account = AccountInfo(
        account_id="biz_demo",
        account_name="demo_account",
        source_article_url="https://example.com/source",
        profile_url="https://example.com/profile",
    )
    context = ContextTokenSet(
        account_id="biz_demo",
        raw_payload={"key": "k1", "uin": "u1"},
    )
    config = BatchTaskConfig(
        wait_seconds=0,
        export_md=True,
        export_html=True,
        output_dir=str(output_dir),
        downloader_mode="stub",
        localize_images=False,
    )

    task_id = runner.start_batch(account, context, config)
    runner.wait(timeout=5)

    task = task_store.get_task(task_id)
    assert task is not None
    assert task["task_id"] == task_id
    assert task["status"] == "completed"
    assert task["account_name"] == "demo_account"
    assert task["config"]["output_dir"] == str(output_dir)
    assert task["config"]["downloader_mode"] == "stub"

    recent = task_store.list_recent_tasks(limit=5)
    assert len(recent) >= 1
    assert recent[0]["task_id"] == task_id

    assert output_dir.exists()
    assert any(output_dir.rglob("*.txt"))
    assert any(output_dir.rglob("*.md"))
    assert any(output_dir.rglob("*.html"))

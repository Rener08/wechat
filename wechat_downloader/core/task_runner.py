from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from wechat_downloader.core.downloader import (
    ArticleDownloadError,
    ArticleDownloader,
    StubArticleDownloader,
)
from wechat_downloader.core.exporters import ExportManager
from wechat_downloader.core.history_fetcher import (
    ArticleListFetchError,
    HistoryFetcher,
    StubHistoryFetcher,
)
from wechat_downloader.gui.event_bus import EventBus
from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.task import BatchTaskConfig
from wechat_downloader.storage.article_store import ArticleStore
from wechat_downloader.storage.task_store import TaskStore


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TaskRunner:
    def __init__(
        self,
        event_bus: EventBus,
        history_fetcher: Optional[HistoryFetcher] = None,
        article_downloader: Optional[ArticleDownloader] = None,
        export_manager: Optional[ExportManager] = None,
        task_store: Optional[TaskStore] = None,
        article_store: Optional[ArticleStore] = None,
    ) -> None:
        self.event_bus = event_bus
        self.history_fetcher = history_fetcher or StubHistoryFetcher()
        self.article_downloader = article_downloader or StubArticleDownloader()
        self.export_manager = export_manager or ExportManager(
            Path.home() / "Downloads" / "wechat_downloader_exports"
        )
        self.task_store = task_store or TaskStore()
        self.article_store = article_store or ArticleStore()

        self._thread: Optional[threading.Thread] = None
        self._cancelled = False

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def wait(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout=timeout)

    def cancel(self) -> None:
        self._cancelled = True

    def set_article_downloader(self, downloader: ArticleDownloader) -> None:
        self.article_downloader = downloader

    def set_export_dir(self, output_dir: str | Path) -> None:
        self.export_manager = ExportManager(Path(output_dir))

    def set_history_fetcher(self, history_fetcher: HistoryFetcher) -> None:
        self.history_fetcher = history_fetcher

    def start_batch(
        self,
        account: AccountInfo,
        context: ContextTokenSet,
        config: BatchTaskConfig,
    ) -> str:
        if self.is_running():
            raise RuntimeError("已有任务在运行中")

        if config.output_dir:
            self.set_export_dir(config.output_dir)

        self._cancelled = False
        task_id = f"batch_{int(time.time())}"

        self._thread = threading.Thread(
            target=self._run_batch,
            args=(task_id, account, context, config),
            daemon=True,
        )
        self._thread.start()
        return task_id

    def _run_batch(
        self,
        task_id: str,
        account: AccountInfo,
        context: ContextTokenSet,
        config: BatchTaskConfig,
    ) -> None:
        self.task_store.create_task(
            task_id,
            {
                "task_id": task_id,
                "account_id": account.account_id,
                "account_name": account.account_name,
                "status": "started",
                "started_at": utc_now_iso(),
                "success_count": 0,
                "failed_count": 0,
                "total": 0,
                "config": {
                    "start_date": config.start_date,
                    "end_date": config.end_date,
                    "only_original": config.only_original,
                    "min_read_count": config.min_read_count,
                    "start_page": config.start_page,
                    "max_pages": config.max_pages,
                    "wait_seconds": config.wait_seconds,
                    "export_md": config.export_md,
                    "export_html": config.export_html,
                    "export_docx": config.export_docx,
                    "export_pdf": config.export_pdf,
                    "output_dir": config.output_dir,
                    "downloader_mode": config.downloader_mode,
                    "localize_images": config.localize_images,
                },
            },
        )

        self.event_bus.task_started.emit(task_id)
        self.event_bus.log_event.emit("开始批量任务：抓取文章列表")

        try:
            articles = self.history_fetcher.fetch(account, context, config)
            total = len(articles)

            self.task_store.update_task(
                task_id,
                {
                    "status": "fetch_completed",
                    "total": total,
                },
            )
            self.event_bus.log_event.emit(f"文章列表抓取完成，总数：{total}")

            success_count = 0
            failed_count = 0

            for idx, article in enumerate(articles, start=1):
                if self._cancelled:
                    self.task_store.update_task(
                        task_id,
                        {
                            "status": "cancelled",
                            "finished_at": utc_now_iso(),
                            "success_count": success_count,
                            "failed_count": failed_count,
                        },
                    )
                    self.event_bus.task_cancelled.emit(task_id)
                    self.event_bus.log_event.emit("任务已取消")
                    return

                self.event_bus.progress_event.emit(
                    idx,
                    max(total, 1),
                    f"正在处理：{article.title or article.url}",
                )

                if self.article_store.has_url(article.url):
                    self.event_bus.log_event.emit(
                        f"[{idx}/{total}] 已跳过（已下载）：{article.url}"
                    )
                    self.task_store.update_task(
                        task_id,
                        {
                            "status": "running",
                            "success_count": success_count,
                            "failed_count": failed_count,
                            "last_progress": idx,
                        },
                    )
                    continue

                try:
                    record = self.article_downloader.download(article)
                    exported = self.export_manager.export_article(record, config)
                    success_count += 1

                    self.article_store.mark_downloaded(
                        record,
                        output_dir=config.output_dir,
                    )

                    self.event_bus.log_event.emit(
                        f"[{idx}/{total}] 成功：{record.title} | 导出 {len(exported)} 个文件"
                    )
                except ArticleDownloadError as exc:
                    failed_count += 1
                    self.event_bus.log_event.emit(
                        f"[{idx}/{total}] 下载失败：{article.url} | {exc}"
                    )
                except Exception as exc:
                    failed_count += 1
                    self.event_bus.log_event.emit(
                        f"[{idx}/{total}] 处理异常：{article.url} | {exc}"
                    )

                self.task_store.update_task(
                    task_id,
                    {
                        "status": "running",
                        "success_count": success_count,
                        "failed_count": failed_count,
                        "last_progress": idx,
                    },
                )

                time.sleep(max(0, config.wait_seconds))

            self.task_store.update_task(
                task_id,
                {
                    "status": "completed",
                    "finished_at": utc_now_iso(),
                    "success_count": success_count,
                    "failed_count": failed_count,
                },
            )
            self.event_bus.task_completed.emit(task_id)
            self.event_bus.log_event.emit("批量任务完成")
        except ArticleListFetchError as exc:
            self.task_store.update_task(
                task_id,
                {
                    "status": "failed",
                    "finished_at": utc_now_iso(),
                    "error": str(exc),
                },
            )
            self.event_bus.error_event.emit(str(exc))
        except Exception as exc:
            self.task_store.update_task(
                task_id,
                {
                    "status": "failed",
                    "finished_at": utc_now_iso(),
                    "error": str(exc),
                },
            )
            self.event_bus.error_event.emit(f"任务执行异常: {exc}")

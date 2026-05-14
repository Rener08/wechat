from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QMessageBox,
    QCheckBox,
    QSpinBox,
    QProgressBar,
    QFileDialog,
    QComboBox,
)
from PySide6.QtCore import QTimer

from wechat_downloader.core.account_resolver import (
    PublicArticleAccountResolver,
    ResolveAccountError,
)
from wechat_downloader.core.context_manager import ContextAcquireError, ContextManager
from wechat_downloader.core.downloader import (
    GenericPublicArticleDownloader,
    StubArticleDownloader,
)
from wechat_downloader.core.task_runner import TaskRunner
from wechat_downloader.core.url_batch_loader import (
    ImportedListHistoryFetcher,
    UrlBatchLoadError,
    UrlBatchLoader,
)
from wechat_downloader.gui.event_bus import EventBus
from wechat_downloader.gui.state_controller import (
    InvalidStateTransitionError,
    StateController,
)
from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.article import ArticleListItem
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.enums import AppState
from wechat_downloader.models.task import BatchTaskConfig
from wechat_downloader.services.mitm.addon import (
    PayloadNormalizeError,
    normalize_context_payload,
)
from wechat_downloader.services.mitm.proxy_runner import ProxyRunner
from wechat_downloader.storage.article_store import ArticleStore
from wechat_downloader.storage.config_store import ConfigStore
from wechat_downloader.storage.task_store import TaskStore


LIGHT_STYLE = """
QWidget {
    background: #f6f7fb;
    color: #1f2937;
    font-size: 13px;
}
QLineEdit, QTextEdit, QSpinBox, QComboBox {
    background: white;
    border: 1px solid #d1d5db;
    border-radius: 8px;
    padding: 6px 8px;
}
QPushButton {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 7px 12px;
}
QPushButton:hover {
    background: #eef2ff;
}
QPushButton:disabled {
    color: #9ca3af;
    background: #f3f4f6;
}
QProgressBar {
    border: 1px solid #d1d5db;
    border-radius: 8px;
    text-align: center;
    background: white;
}
QProgressBar::chunk {
    border-radius: 8px;
    background: #22c55e;
}
"""

DARK_STYLE = """
QWidget {
    background: #111827;
    color: #e5e7eb;
    font-size: 13px;
}
QLineEdit, QTextEdit, QSpinBox, QComboBox {
    background: #1f2937;
    border: 1px solid #374151;
    border-radius: 8px;
    padding: 6px 8px;
    color: #f9fafb;
}
QPushButton {
    background: #1f2937;
    border: 1px solid #4b5563;
    border-radius: 8px;
    padding: 7px 12px;
    color: #f9fafb;
}
QPushButton:hover {
    background: #374151;
}
QPushButton:disabled {
    color: #6b7280;
    background: #172033;
}
QProgressBar {
    border: 1px solid #374151;
    border-radius: 8px;
    text-align: center;
    background: #1f2937;
}
QProgressBar::chunk {
    border-radius: 8px;
    background: #22c55e;
}
"""


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("wechat_downloader · hybrid edition")
        self.resize(1180, 1020)

        self.state_controller = StateController()
        self.state_controller.subscribe(self.on_state_changed)

        self.account_resolver = PublicArticleAccountResolver()
        self.context_manager = ContextManager()
        self.proxy_runner = ProxyRunner()

        self.event_bus = EventBus()
        self.task_store = TaskStore()
        self.article_store = ArticleStore()
        self.task_runner = TaskRunner(
            self.event_bus,
            task_store=self.task_store,
            article_store=self.article_store,
        )

        self.url_batch_loader = UrlBatchLoader()

        self.config_store = ConfigStore()
        self.current_account: AccountInfo | None = None
        self.current_task_id: str | None = None
        self.imported_items: list[ArticleListItem] = []
        self.dark_mode = False
        self._last_clipboard = ""
        self._clipboard_timer = QTimer(self)
        self._clipboard_timer.setInterval(1200)
        self._clipboard_timer.timeout.connect(self._poll_clipboard)

        self._build_ui()
        self._bind_events()
        self._load_config()
        self.refresh_recent_tasks()
        self._sync_buttons()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        root.addWidget(QLabel("文章链接"))
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("输入任意一篇公众号文章链接")
        root.addWidget(self.url_input)

        row1 = QHBoxLayout()
        self.btn_resolve = QPushButton("1. 获取公众号 id")
        self.btn_wait = QPushButton("2. 进入等待上下文")
        self.btn_start_helper = QPushButton("启动 helper")
        self.btn_stop_helper = QPushButton("停止 helper")
        row1.addWidget(self.btn_resolve)
        row1.addWidget(self.btn_wait)
        row1.addWidget(self.btn_start_helper)
        row1.addWidget(self.btn_stop_helper)
        root.addLayout(row1)

        self.status_label = QLabel("当前状态：IDLE")
        root.addWidget(self.status_label)

        root.addWidget(QLabel("公开 URL 导入"))
        row_import = QHBoxLayout()
        self.btn_import_url_file = QPushButton("导入 URL 文件（txt/csv）")
        self.btn_clear_imported = QPushButton("清空导入列表")
        self.imported_count_label = QLabel("当前导入：0")
        row_import.addWidget(self.btn_import_url_file)
        row_import.addWidget(self.btn_clear_imported)
        row_import.addWidget(self.imported_count_label)
        root.addLayout(row_import)

        root.addWidget(QLabel("批量配置"))

        row2 = QHBoxLayout()
        self.only_original_checkbox = QCheckBox("只下载原创")
        self.min_read_spin = QSpinBox()
        self.min_read_spin.setMinimum(0)
        self.min_read_spin.setMaximum(100000000)
        self.min_read_spin.setValue(0)

        self.wait_seconds_spin = QSpinBox()
        self.wait_seconds_spin.setMinimum(0)
        self.wait_seconds_spin.setMaximum(30)
        self.wait_seconds_spin.setValue(1)

        row2.addWidget(self.only_original_checkbox)
        row2.addWidget(QLabel("最低阅读量"))
        row2.addWidget(self.min_read_spin)
        row2.addWidget(QLabel("每篇等待秒数"))
        row2.addWidget(self.wait_seconds_spin)
        root.addLayout(row2)

        row3 = QHBoxLayout()
        self.start_date_input = QLineEdit()
        self.start_date_input.setPlaceholderText("开始日期，如 2026-04-01")
        self.end_date_input = QLineEdit()
        self.end_date_input.setPlaceholderText("结束日期，如 2026-04-30")

        self.start_page_spin = QSpinBox()
        self.start_page_spin.setMinimum(1)
        self.start_page_spin.setMaximum(9999)
        self.start_page_spin.setValue(1)

        self.max_pages_spin = QSpinBox()
        self.max_pages_spin.setMinimum(1)
        self.max_pages_spin.setMaximum(9999)
        self.max_pages_spin.setValue(3)

        row3.addWidget(QLabel("开始日期"))
        row3.addWidget(self.start_date_input)
        row3.addWidget(QLabel("结束日期"))
        row3.addWidget(self.end_date_input)
        row3.addWidget(QLabel("起始页"))
        row3.addWidget(self.start_page_spin)
        row3.addWidget(QLabel("最大页数"))
        row3.addWidget(self.max_pages_spin)
        root.addLayout(row3)

        row4 = QHBoxLayout()
        self.output_dir_input = QLineEdit()
        self.output_dir_input.setPlaceholderText("导出目录")
        self.btn_choose_output_dir = QPushButton("选择导出目录")
        self.btn_open_output_dir = QPushButton("打开导出目录")

        self.downloader_mode_combo = QComboBox()
        self.downloader_mode_combo.addItem("stub")
        self.downloader_mode_combo.addItem("public_html")

        self.export_md_checkbox = QCheckBox("导出 MD")
        self.export_md_checkbox.setChecked(True)
        self.export_html_checkbox = QCheckBox("导出 HTML")
        self.export_docx_checkbox = QCheckBox("导出 DOCX")
        self.export_pdf_checkbox = QCheckBox("导出 PDF")
        self.localize_images_checkbox = QCheckBox("图片本地化（公开资源）")

        row4.addWidget(QLabel("导出目录"))
        row4.addWidget(self.output_dir_input)
        row4.addWidget(self.btn_choose_output_dir)
        row4.addWidget(self.btn_open_output_dir)
        row4.addWidget(QLabel("下载器模式"))
        row4.addWidget(self.downloader_mode_combo)
        row4.addWidget(self.export_md_checkbox)
        row4.addWidget(self.export_html_checkbox)
        row4.addWidget(self.export_docx_checkbox)
        row4.addWidget(self.export_pdf_checkbox)
        row4.addWidget(self.localize_images_checkbox)
        root.addLayout(row4)

        row4b = QHBoxLayout()
        self.clipboard_watch_checkbox = QCheckBox("自动监听剪贴板")
        self.theme_dark_checkbox = QCheckBox("深色模式")
        row4b.addWidget(self.clipboard_watch_checkbox)
        row4b.addWidget(self.theme_dark_checkbox)
        row4b.addStretch(1)
        root.addLayout(row4b)

        row5 = QHBoxLayout()
        self.btn_ingest = QPushButton("3. 注入 payload")
        self.btn_start_batch = QPushButton("4. 启动批量任务")
        self.btn_cancel_batch = QPushButton("取消任务")
        self.btn_save_config = QPushButton("保存配置")
        self.btn_reset = QPushButton("重置状态")
        row5.addWidget(self.btn_ingest)
        row5.addWidget(self.btn_start_batch)
        row5.addWidget(self.btn_cancel_batch)
        row5.addWidget(self.btn_save_config)
        row5.addWidget(self.btn_reset)
        root.addLayout(row5)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setValue(0)
        root.addWidget(self.progress_bar)

        root.addWidget(QLabel("最近任务"))
        row6 = QHBoxLayout()
        self.btn_refresh_tasks = QPushButton("刷新最近任务")
        row6.addWidget(self.btn_refresh_tasks)
        root.addLayout(row6)

        self.recent_tasks_view = QTextEdit()
        self.recent_tasks_view.setReadOnly(True)
        self.recent_tasks_view.setMaximumHeight(180)
        root.addWidget(self.recent_tasks_view)

        root.addWidget(QLabel("任务详情"))
        row7 = QHBoxLayout()
        self.task_id_input = QLineEdit()
        self.task_id_input.setPlaceholderText("输入 task_id，例如 batch_1713333333")
        self.btn_view_task_detail = QPushButton("查看任务详情")
        self.btn_open_task_dir = QPushButton("打开任务目录")
        row7.addWidget(self.task_id_input)
        row7.addWidget(self.btn_view_task_detail)
        row7.addWidget(self.btn_open_task_dir)
        root.addLayout(row7)

        self.task_detail_view = QTextEdit()
        self.task_detail_view.setReadOnly(True)
        self.task_detail_view.setMaximumHeight(220)
        root.addWidget(self.task_detail_view)

        root.addWidget(QLabel("解析结果 / 任务日志"))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        root.addWidget(self.log)

        self.payload_label = QLabel("手动注入 payload（JSON）")
        self.payload_label.setVisible(False)
        root.addWidget(self.payload_label)

        self.payload_input = QTextEdit()
        self.payload_input.setPlaceholderText(
            '{\n  "key": "demo_key",\n  "uin": "demo_uin",\n  "__biz": "demo_biz",\n  "source": "manual"\n}'
        )
        self.payload_input.setVisible(False)
        root.addWidget(self.payload_input)

        self.btn_resolve.clicked.connect(self.handle_resolve)
        self.btn_wait.clicked.connect(self.handle_wait_context)
        self.btn_start_helper.clicked.connect(self.handle_start_helper)
        self.btn_stop_helper.clicked.connect(self.handle_stop_helper)
        self.btn_ingest.clicked.connect(self.handle_ingest_payload)
        self.btn_start_batch.clicked.connect(self.handle_start_batch)
        self.btn_cancel_batch.clicked.connect(self.handle_cancel_batch)
        self.btn_save_config.clicked.connect(self.persist_config)
        self.btn_reset.clicked.connect(self.handle_reset)
        self.btn_choose_output_dir.clicked.connect(self.handle_choose_output_dir)
        self.btn_open_output_dir.clicked.connect(self.handle_open_output_dir)
        self.btn_refresh_tasks.clicked.connect(self.refresh_recent_tasks)
        self.btn_view_task_detail.clicked.connect(self.handle_view_task_detail)
        self.btn_open_task_dir.clicked.connect(self.handle_open_task_dir)
        self.btn_import_url_file.clicked.connect(self.handle_import_url_file)
        self.btn_clear_imported.clicked.connect(self.handle_clear_imported)
        self.clipboard_watch_checkbox.stateChanged.connect(
            self.handle_clipboard_watch_toggle
        )
        self.theme_dark_checkbox.stateChanged.connect(self.handle_theme_toggle)

    def _bind_events(self) -> None:
        self.event_bus.log_event.connect(self.append_log)
        self.event_bus.error_event.connect(self.handle_task_error)
        self.event_bus.progress_event.connect(self.handle_progress)
        self.event_bus.task_started.connect(self.handle_task_started)
        self.event_bus.task_completed.connect(self.handle_task_completed)
        self.event_bus.task_cancelled.connect(self.handle_task_cancelled)

    def append_log(self, message: str) -> None:
        self.log.append(message)

    def on_state_changed(self, old_state: AppState, new_state: AppState) -> None:
        self.status_label.setText(f"当前状态：{new_state.value}")
        self.append_log(f"[state] {old_state.value} -> {new_state.value}")

        # 只有在 WAITING_WECHAT_CONTEXT 状态才显示 payload 输入框
        waiting = new_state == AppState.WAITING_WECHAT_CONTEXT
        self.payload_label.setVisible(waiting)
        self.payload_input.setVisible(waiting)

        self._sync_buttons()

    def _sync_buttons(self) -> None:
        s = self.state_controller.state

        self.btn_resolve.setEnabled(
            s
            in {
                AppState.IDLE,
                AppState.ARTICLE_URL_READY,
                AppState.FAILED,
                AppState.COMPLETED,
                AppState.CANCELLED,
            }
        )
        self.btn_wait.setEnabled(s == AppState.ACCOUNT_RESOLVED)
        self.btn_ingest.setEnabled(s == AppState.WAITING_WECHAT_CONTEXT)
        self.btn_start_batch.setEnabled(
            not self.task_runner.is_running()
            and s
            in {
                AppState.BATCH_CONFIG_READY,
                AppState.IDLE,
                AppState.FAILED,
                AppState.COMPLETED,
                AppState.CANCELLED,
            }
        )
        self.btn_cancel_batch.setEnabled(self.task_runner.is_running())

    def _load_config(self) -> None:
        cfg = self.config_store.load()

        self.url_input.setText(cfg.get("last_article_url", ""))
        self.only_original_checkbox.setChecked(bool(cfg.get("only_original", False)))
        self.min_read_spin.setValue(int(cfg.get("min_read_count", 0) or 0))
        self.wait_seconds_spin.setValue(int(cfg.get("wait_seconds", 1)))
        self.start_date_input.setText(cfg.get("start_date", ""))
        self.end_date_input.setText(cfg.get("end_date", ""))
        self.start_page_spin.setValue(int(cfg.get("start_page", 1)))
        self.max_pages_spin.setValue(int(cfg.get("max_pages", 3)))
        self.output_dir_input.setText(
            cfg.get(
                "output_dir",
                str(Path.home() / "Downloads" / "wechat_downloader_exports"),
            )
        )
        self.downloader_mode_combo.setCurrentText(
            cfg.get("downloader_mode", "public_html")
        )
        self.export_md_checkbox.setChecked(bool(cfg.get("export_md", True)))
        self.export_html_checkbox.setChecked(bool(cfg.get("export_html", False)))
        self.export_docx_checkbox.setChecked(bool(cfg.get("export_docx", False)))
        self.export_pdf_checkbox.setChecked(bool(cfg.get("export_pdf", False)))
        self.localize_images_checkbox.setChecked(
            bool(cfg.get("localize_images", False))
        )
        self.theme_dark_checkbox.blockSignals(True)
        self.clipboard_watch_checkbox.blockSignals(True)
        try:
            self.theme_dark_checkbox.setChecked(bool(cfg.get("dark_mode", False)))
            self.clipboard_watch_checkbox.setChecked(
                bool(cfg.get("clipboard_watch", False))
            )
        finally:
            self.theme_dark_checkbox.blockSignals(False)
            self.clipboard_watch_checkbox.blockSignals(False)

        self.dark_mode = self.theme_dark_checkbox.isChecked()
        self.apply_theme(self.dark_mode)
        if self.clipboard_watch_checkbox.isChecked():
            self._last_clipboard = QApplication.clipboard().text().strip()
            self._clipboard_timer.start()

    def persist_config(self) -> None:
        self.config_store.save(
            {
                "last_article_url": self.url_input.text().strip(),
                "only_original": self.only_original_checkbox.isChecked(),
                "min_read_count": self.min_read_spin.value(),
                "wait_seconds": self.wait_seconds_spin.value(),
                "start_date": self.start_date_input.text().strip(),
                "end_date": self.end_date_input.text().strip(),
                "start_page": self.start_page_spin.value(),
                "max_pages": self.max_pages_spin.value(),
                "output_dir": self.output_dir_input.text().strip(),
                "downloader_mode": self.downloader_mode_combo.currentText(),
                "export_md": self.export_md_checkbox.isChecked(),
                "export_html": self.export_html_checkbox.isChecked(),
                "export_docx": self.export_docx_checkbox.isChecked(),
                "export_pdf": self.export_pdf_checkbox.isChecked(),
                "localize_images": self.localize_images_checkbox.isChecked(),
                "clipboard_watch": self.clipboard_watch_checkbox.isChecked(),
                "dark_mode": self.theme_dark_checkbox.isChecked(),
            }
        )
        self.append_log("配置已保存")

    def refresh_recent_tasks(self) -> None:
        tasks = self.task_store.list_recent_tasks(limit=12)
        if not tasks:
            self.recent_tasks_view.setPlainText("暂无任务记录")
            return

        lines: list[str] = []
        for task in tasks:
            lines.append(
                f"{task.get('task_id', '-')}\n"
                f"  状态: {task.get('status', '-')}\n"
                f"  账号: {task.get('account_name', '-')}\n"
                f"  成功/失败: {task.get('success_count', 0)}/{task.get('failed_count', 0)}\n"
                f"  总数: {task.get('total', 0)}\n"
                f"  开始时间: {task.get('started_at', '-')}\n"
            )
        self.recent_tasks_view.setPlainText("\n".join(lines))

    def handle_choose_output_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "选择导出目录",
            self.output_dir_input.text().strip() or str(Path.home()),
        )
        if selected:
            self.output_dir_input.setText(selected)

    def _open_dir(self, dir_path: Path) -> None:
        dir_path.mkdir(parents=True, exist_ok=True)

        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(dir_path)])
            elif os.name == "nt":
                os.startfile(str(dir_path))
            else:
                subprocess.Popen(["xdg-open", str(dir_path)])
        except Exception as exc:
            QMessageBox.information(
                self, "目录", f"目录位置：{dir_path}\n\n打开失败：{exc}"
            )

    def handle_open_output_dir(self) -> None:
        output_dir = Path(self.output_dir_input.text().strip())
        self._open_dir(output_dir)

    def handle_clipboard_watch_toggle(self, state) -> None:
        if bool(state):
            self._last_clipboard = QApplication.clipboard().text().strip()
            self._clipboard_timer.start()
            self.append_log("已开启剪贴板监听")
        else:
            self._clipboard_timer.stop()
            self.append_log("已关闭剪贴板监听")

    def handle_theme_toggle(self, state) -> None:
        self.dark_mode = bool(state)
        self.apply_theme(self.dark_mode)
        self.append_log(
            "已切换为深色模式" if self.dark_mode else "已切换为浅色模式"
        )

    def apply_theme(self, dark: bool) -> None:
        self.setStyleSheet(DARK_STYLE if dark else LIGHT_STYLE)

    def _poll_clipboard(self) -> None:
        if not self.clipboard_watch_checkbox.isChecked():
            return

        text = QApplication.clipboard().text().strip()
        if not text or text == self._last_clipboard:
            return

        self._last_clipboard = text
        if self._looks_like_article_url(text):
            self.url_input.setText(text)
            self.append_log("检测到剪贴板中的公众号文章链接，已自动填入")

    @staticmethod
    def _looks_like_article_url(text: str) -> bool:
        lowered = text.lower()
        return lowered.startswith(("http://", "https://")) and (
            "mp.weixin.qq.com" in lowered or "weixin.qq.com" in lowered
        )

    def _prepare_state_for_resolve(self) -> None:
        if self.state_controller.state in {
            AppState.FAILED,
            AppState.COMPLETED,
            AppState.CANCELLED,
        }:
            self.state_controller.transition(AppState.IDLE)

        if self.state_controller.state == AppState.IDLE:
            self.state_controller.transition(AppState.ARTICLE_URL_READY)

    def handle_resolve(self) -> None:
        article_url = self.url_input.text().strip()
        if not article_url:
            QMessageBox.warning(self, "提示", "请先输入文章链接")
            return

        try:
            self._prepare_state_for_resolve()

            account = self.account_resolver.resolve_from_article_url(article_url)
            self.current_account = account

            self.append_log(
                f"解析成功\n- account_id: {account.account_id}\n"
                f"- account_name: {account.account_name}\n"
                f"- profile_url: {account.profile_url}"
            )
            self.state_controller.transition(AppState.ACCOUNT_RESOLVED)
        except (ResolveAccountError, InvalidStateTransitionError) as exc:
            self.append_log(f"[error] {exc}")
            self._to_failed(str(exc))

    def handle_wait_context(self) -> None:
        if not self.current_account:
            QMessageBox.warning(self, "提示", "当前没有有效 account")
            return

        try:
            self.context_manager.start_waiting(self.current_account)
            self.append_log(
                "已进入 WAITING_WECHAT_CONTEXT，请在外部环境完成上下文获取。"
            )
            self.state_controller.transition(AppState.WAITING_WECHAT_CONTEXT)
        except Exception as exc:
            self.append_log(f"[error] {exc}")
            self._to_failed(str(exc))

    def handle_start_helper(self) -> None:
        try:
            self.proxy_runner.start()
            self.append_log("helper 已启动（当前为占位子进程）")
        except Exception as exc:
            self.append_log(f"[error] 启动 helper 失败: {exc}")

    def handle_stop_helper(self) -> None:
        try:
            self.proxy_runner.stop()
            self.append_log("helper 已停止")
        except Exception as exc:
            self.append_log(f"[error] 停止 helper 失败: {exc}")

    def handle_ingest_payload(self) -> None:
        if not self.current_account:
            QMessageBox.warning(self, "提示", "当前没有有效 account")
            return

        try:
            raw_payload = json.loads(self.payload_input.toPlainText().strip())
            normalized = normalize_context_payload(raw_payload).to_dict()
            context = self.context_manager.ingest_context_payload(
                self.current_account.account_id,
                normalized,
            )

            self.append_log(
                f"上下文已写入\n- account_id: {context.account_id}\n"
                f"- acquired_at: {context.acquired_at}\n"
                f"- keys: {list(context.raw_payload.keys())}"
            )
            self.state_controller.transition(AppState.CONTEXT_READY)
            self.state_controller.transition(AppState.BATCH_CONFIG_READY)
        except (
            json.JSONDecodeError,
            ContextAcquireError,
            PayloadNormalizeError,
            InvalidStateTransitionError,
        ) as exc:
            self.append_log(f"[error] {exc}")
            self._to_failed(str(exc))

    def handle_import_url_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "导入 URL 文件",
            str(Path.home()),
            "Text/CSV Files (*.txt *.csv)",
        )
        if not file_path:
            return

        try:
            items = self.url_batch_loader.load(file_path)
            deduped: list[ArticleListItem] = []
            skipped = 0

            for item in items:
                if self.article_store.has_url(item.url):
                    skipped += 1
                    continue
                deduped.append(item)

            self.imported_items = deduped
            self.imported_count_label.setText(f"当前导入：{len(self.imported_items)}")
            self.append_log(
                f"URL 导入完成：{file_path}\n"
                f"- 有效条数：{len(items)}\n"
                f"- 已过滤已下载：{skipped}\n"
                f"- 当前待处理：{len(self.imported_items)}"
            )
        except UrlBatchLoadError as exc:
            QMessageBox.warning(self, "导入失败", str(exc))

    def handle_clear_imported(self) -> None:
        self.imported_items = []
        self.imported_count_label.setText("当前导入：0")
        self.append_log("已清空导入 URL 列表")

    def build_batch_config(self) -> BatchTaskConfig:
        min_read = self.min_read_spin.value()
        config = BatchTaskConfig(
            start_date=self.start_date_input.text().strip() or None,
            end_date=self.end_date_input.text().strip() or None,
            only_original=self.only_original_checkbox.isChecked(),
            min_read_count=min_read if min_read > 0 else None,
            start_page=self.start_page_spin.value(),
            max_pages=self.max_pages_spin.value(),
            wait_seconds=self.wait_seconds_spin.value(),
            export_md=self.export_md_checkbox.isChecked(),
            export_html=self.export_html_checkbox.isChecked(),
            export_docx=self.export_docx_checkbox.isChecked(),
            export_pdf=self.export_pdf_checkbox.isChecked(),
            output_dir=self.output_dir_input.text().strip() or None,
            downloader_mode=self.downloader_mode_combo.currentText(),
            localize_images=self.localize_images_checkbox.isChecked(),
        )
        return config

    def _apply_downloader_mode(self, mode: str) -> None:
        if mode == "public_html":
            self.task_runner.set_article_downloader(GenericPublicArticleDownloader())
            self.append_log("当前下载器模式：public_html（仅适用于公开可访问页面）")
        else:
            self.task_runner.set_article_downloader(StubArticleDownloader())
            self.append_log("当前下载器模式：stub")

    def _build_imported_mode_context(self) -> tuple[AccountInfo, ContextTokenSet]:
        account = AccountInfo(
            account_id="imported_urls",
            account_name="imported_urls",
            source_article_url="",
            profile_url="",
            avatar_url=None,
            desc="imported public url mode",
        )
        context = ContextTokenSet(
            account_id="imported_urls",
            raw_payload={"key": "public_mode", "uin": "public_mode"},
        )
        return account, context

    def _build_single_article_mode_context(self) -> tuple[AccountInfo, ContextTokenSet]:
        """单篇文章直接下载模式（公开页面，无需密钥）"""
        if not self.current_account:
            raise ValueError("当前没有解析到的 account")

        # 使用当前解析的 account，但创建一个 dummy context
        context = ContextTokenSet(
            account_id=self.current_account.account_id,
            raw_payload={"key": "single_article_public", "uin": "public_mode"},
        )
        return self.current_account, context

    def handle_start_batch(self) -> None:
        try:
            self.persist_config()
            config = self.build_batch_config()
            self._apply_downloader_mode(config.downloader_mode)

            if self.imported_items:
                # 情况 1: 有导入的 URL 文件
                account, context = self._build_imported_mode_context()
                self.task_runner.set_history_fetcher(
                    ImportedListHistoryFetcher(self.imported_items)
                )
                self.append_log(
                    f"进入公开 URL 导入模式，待处理条数：{len(self.imported_items)}"
                )
            elif self.current_account:
                # 情况 2: 有当前文章链接
                # 检查是否有有效上下文（密钥）
                context = self.context_manager.get_valid_context(
                    self.current_account.account_id
                )

                if context:
                    # 2a. 有密钥 -> 走批量目录下载模式
                    account = self.current_account
                elif config.downloader_mode == "public_html":
                    # 2b. 没有密钥，但使用 public_html 模式 -> 直接下载单篇文章
                    account, context = self._build_single_article_mode_context()
                    article_item = ArticleListItem(
                        title=self.current_account.account_name,
                        url=self.current_account.source_article_url,
                        publish_time="",
                    )
                    self.task_runner.set_history_fetcher(
                        ImportedListHistoryFetcher([article_item])
                    )
                    self.append_log("进入单篇文章直接下载模式（公开页面）")
                else:
                    QMessageBox.warning(
                        self,
                        "提示",
                        "当前没有有效上下文，请先注入 payload 或切换为 public_html 模式",
                    )
                    return
            else:
                QMessageBox.warning(
                    self, "提示", "当前没有有效 account，且未导入 URL 文件"
                )
                return

            if self.state_controller.state in {
                AppState.IDLE,
                AppState.FAILED,
                AppState.COMPLETED,
                AppState.CANCELLED,
            }:
                self.state_controller = StateController()
                self.state_controller.subscribe(self.on_state_changed)

            self.state_controller.transition(AppState.ARTICLE_URL_READY)
            self.state_controller.transition(AppState.ACCOUNT_RESOLVED)
            self.state_controller.transition(AppState.WAITING_WECHAT_CONTEXT)
            self.state_controller.transition(AppState.CONTEXT_READY)
            self.state_controller.transition(AppState.BATCH_CONFIG_READY)
            self.state_controller.transition(AppState.FETCHING_ARTICLE_LIST)

            task_id = self.task_runner.start_batch(account, context, config)
            self.current_task_id = task_id
            self.task_id_input.setText(task_id)
            self._sync_buttons()
        except InvalidStateTransitionError:
            pass
        except Exception as exc:
            self.append_log(f"[error] 启动批量任务失败: {exc}")
            self._to_failed(str(exc))

    def handle_cancel_batch(self) -> None:
        self.task_runner.cancel()
        self.append_log("已请求取消任务")
        self._sync_buttons()

    def handle_view_task_detail(self) -> None:
        task_id = self.task_id_input.text().strip()
        if not task_id:
            QMessageBox.information(self, "提示", "请先输入 task_id")
            return

        task = self.task_store.get_task(task_id)
        if not task:
            QMessageBox.information(self, "提示", f"未找到任务：{task_id}")
            return

        self.task_detail_view.setPlainText(
            json.dumps(task, ensure_ascii=False, indent=2)
        )

    def handle_open_task_dir(self) -> None:
        task_id = self.task_id_input.text().strip()
        if not task_id:
            QMessageBox.information(self, "提示", "请先输入 task_id")
            return

        task = self.task_store.get_task(task_id)
        if not task:
            QMessageBox.information(self, "提示", f"未找到任务：{task_id}")
            return

        config = task.get("config", {})
        output_dir = config.get("output_dir") or self.output_dir_input.text().strip()
        if not output_dir:
            QMessageBox.information(self, "提示", "任务中没有记录输出目录")
            return

        self._open_dir(Path(output_dir))

    def handle_task_started(self, task_name: str) -> None:
        self.append_log(f"[task_started] {task_name}")
        self.progress_bar.setValue(0)
        self.current_task_id = task_name
        self.task_id_input.setText(task_name)
        self.refresh_recent_tasks()

    def handle_progress(self, current: int, total: int, message: str) -> None:
        self.progress_bar.setMaximum(max(total, 1))
        self.progress_bar.setValue(current)
        self.append_log(f"[progress] {current}/{total} {message}")

        try:
            if self.state_controller.state == AppState.FETCHING_ARTICLE_LIST:
                self.state_controller.transition(AppState.DOWNLOADING_ARTICLES)
        except InvalidStateTransitionError:
            pass

    def handle_task_completed(self, task_name: str) -> None:
        self.append_log(f"[task_completed] {task_name}")
        try:
            if self.state_controller.state == AppState.DOWNLOADING_ARTICLES:
                self.state_controller.transition(AppState.EXPORTING)
            if self.state_controller.state == AppState.EXPORTING:
                self.state_controller.transition(AppState.COMPLETED)
        except InvalidStateTransitionError:
            pass
        self.refresh_recent_tasks()
        self._sync_buttons()

    def handle_task_cancelled(self, task_name: str) -> None:
        self.append_log(f"[task_cancelled] {task_name}")
        try:
            self.state_controller.transition(AppState.CANCELLED)
        except InvalidStateTransitionError:
            pass
        self.refresh_recent_tasks()
        self._sync_buttons()

    def handle_task_error(self, message: str) -> None:
        self.append_log(f"[task_error] {message}")
        self.refresh_recent_tasks()
        self._to_failed(message)

    def handle_reset(self) -> None:
        try:
            self.state_controller = StateController()
            self.state_controller.subscribe(self.on_state_changed)
            self.current_account = None
            self.current_task_id = None
            self.imported_items = []
            self.imported_count_label.setText("当前导入：0")
            self.context_manager._waiting_account_id = None
            self.progress_bar.setValue(0)
            self.status_label.setText("当前状态：IDLE")
            self.task_detail_view.clear()
            self.append_log("[reset] 状态已重置")
            self._sync_buttons()
        except Exception as exc:
            self.append_log(f"[error] reset failed: {exc}")

    def _to_failed(self, msg: str) -> None:
        try:
            if self.state_controller.state != AppState.FAILED:
                self.state_controller.transition(AppState.FAILED)
        except InvalidStateTransitionError:
            pass
        QMessageBox.critical(self, "错误", msg)

    def closeEvent(self, event) -> None:
        try:
            self.persist_config()
            self._clipboard_timer.stop()
            self.proxy_runner.stop()
        except Exception:
            pass
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

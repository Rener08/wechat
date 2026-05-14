"""
主窗口 UI —— 与截图界面高度还原
PyQt5 实现
"""

import os
import sys
import threading
import time
from datetime import datetime

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QPushButton, QCheckBox, QRadioButton,
    QTextEdit, QSpinBox, QButtonGroup, QDateEdit, QFileDialog,
    QMessageBox, QSplitter, QFrame, QGroupBox, QApplication
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QDate
from PyQt5.QtGui import QColor, QPalette, QFont, QIcon

from downloader import ArticleDownloader, BatchDownloader, is_valid_wechat_url, make_dir
from exporters import ArticleExporter


# ─── 深色样式表 ──────────────────────────────────
DARK_STYLE = """
QWidget { background-color: #2b2b2b; color: #e0e0e0; }
QLineEdit, QTextEdit, QSpinBox, QDateEdit {
    background: #3c3f41; border: 1px solid #555; border-radius: 4px; color: #e0e0e0; padding: 4px;
}
QPushButton {
    background: #4c4f52; border: 1px solid #666; border-radius: 4px; padding: 5px 10px; color: #e0e0e0;
}
QPushButton:hover { background: #5c5f62; }
QPushButton#btn_primary { background: #07C160; color: white; border: none; }
QPushButton#btn_primary:hover { background: #06ad56; }
QPushButton#btn_secondary { background: #3b6ea8; color: white; border: none; }
QPushButton#btn_secondary:hover { background: #2d5d9e; }
QCheckBox::indicator, QRadioButton::indicator { width: 14px; height: 14px; }
QGroupBox { border: 1px solid #555; border-radius: 4px; margin-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
"""

LIGHT_STYLE = """
QWidget { background-color: #f5f5f5; color: #333; }
QLineEdit, QTextEdit, QSpinBox, QDateEdit {
    background: white; border: 1px solid #ccc; border-radius: 4px; padding: 4px;
}
QPushButton {
    background: #e8e8e8; border: 1px solid #bbb; border-radius: 4px; padding: 5px 10px;
}
QPushButton:hover { background: #d8d8d8; }
QPushButton#btn_primary { background: #07C160; color: white; border: none; }
QPushButton#btn_primary:hover { background: #06ad56; }
QPushButton#btn_secondary { background: #1677ff; color: white; border: none; }
QPushButton#btn_secondary:hover { background: #0958d9; }
"""


# ─── 工作线程 ─────────────────────────────────────
class DownloadWorker(QThread):
    log_signal = pyqtSignal(str)
    progress_signal = pyqtSignal(int, int)   # current, total
    finished_signal = pyqtSignal()

    def __init__(self, task_fn):
        super().__init__()
        self.task_fn = task_fn

    def run(self):
        try:
            self.task_fn()
        except Exception as e:
            self.log_signal.emit(f'[异常] {e}')
        finally:
            self.finished_signal.emit()


# ─── 主窗口 ───────────────────────────────────────
class MainWindow(QMainWindow):

    VERSION = '4.4'
    DEFAULT_SAVE_DIR = os.path.join(os.path.expanduser('~'), 'WechatArticles')

    def __init__(self):
        super().__init__()
        self.dark_mode = False
        self.worker: DownloadWorker = None
        self.batch_dl = BatchDownloader(wait_sec=3)
        self._clipboard_timer = QTimer()
        self._last_clipboard = ''
        self._article_list = []   # 批量下载时的文章列表

        self._init_ui()
        self._apply_style()

    # ── UI 构建 ──────────────────────────────────
    def _init_ui(self):
        self.setWindowTitle(f'微信公众号文章批量下载工具{self.VERSION} by:长风998')
        self.setMinimumSize(980, 620)
        self.resize(1000, 660)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        root.addLayout(self._build_url_row())
        root.addLayout(self._build_settings_row())
        root.addLayout(self._build_format_row())
        root.addLayout(self._build_options_row())
        root.addLayout(self._build_time_row())
        root.addWidget(self._build_log_area())

    def _build_url_row(self):
        layout = QHBoxLayout()

        lbl = QLabel('微信文章链接：')
        lbl.setFixedWidth(100)
        layout.addWidget(lbl)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText('https://mp.weixin.qq.com/s/...')
        self.url_input.setMinimumHeight(32)
        layout.addWidget(self.url_input, 1)

        self.btn_download_single = QPushButton('文章下载')
        self.btn_download_single.setFixedSize(90, 32)
        self.btn_download_single.clicked.connect(self._on_download_single)
        layout.addWidget(self.btn_download_single)

        self.btn_get_id = QPushButton('1.获取公众号id')
        self.btn_get_id.setFixedSize(120, 32)
        self.btn_get_id.clicked.connect(self._on_get_account_id)
        layout.addWidget(self.btn_get_id)

        self.btn_batch = QPushButton('2.批量下载文章')
        self.btn_batch.setObjectName('btn_primary')
        self.btn_batch.setFixedSize(120, 32)
        self.btn_batch.clicked.connect(self._on_batch_download)
        layout.addWidget(self.btn_batch)

        return layout

    def _build_settings_row(self):
        layout = QHBoxLayout()

        lbl_settings = QLabel('下载设置：')
        lbl_settings.setFixedWidth(100)
        layout.addWidget(lbl_settings)

        layout.addStretch(1)

        self.btn_open_dir = QPushButton('打开下载目录')
        self.btn_open_dir.setFixedSize(110, 30)
        self.btn_open_dir.clicked.connect(self._on_open_dir)
        layout.addWidget(self.btn_open_dir)

        self.btn_tip = QPushButton('♡ 打赏作者')
        self.btn_tip.setFixedSize(100, 30)
        self.btn_tip.clicked.connect(self._on_tip)
        layout.addWidget(self.btn_tip)

        self.btn_export_data = QPushButton('2.导出文章数据')
        self.btn_export_data.setObjectName('btn_secondary')
        self.btn_export_data.setFixedSize(120, 30)
        self.btn_export_data.clicked.connect(self._on_export_data)
        layout.addWidget(self.btn_export_data)

        return layout

    def _build_format_row(self):
        layout = QHBoxLayout()
        layout.setSpacing(16)

        self.chk_html  = self._chk('导出HTML文件',  True,  enabled=False)
        self.chk_word  = self._chk('导出WORD',      True)
        self.chk_pdf   = self._chk('导出PDF',       True)
        self.chk_md    = self._chk('导出MD文件',    True)
        self.chk_mhtml = self._chk('导出MHTML文件', True)

        for w in (self.chk_html, self.chk_word, self.chk_pdf, self.chk_md, self.chk_mhtml):
            layout.addWidget(w)

        layout.addStretch(1)

        lbl_dark = QLabel('打开暗黑模式')
        self.toggle_dark = QPushButton('○')
        self.toggle_dark.setFixedSize(42, 22)
        self.toggle_dark.setCheckable(True)
        self.toggle_dark.clicked.connect(self._on_toggle_dark)
        layout.addWidget(lbl_dark)
        layout.addWidget(self.toggle_dark)

        return layout

    def _build_options_row(self):
        layout = QHBoxLayout()
        layout.setSpacing(16)

        self.chk_date_prefix   = self._chk('文件开头添加日期', False)
        self.chk_comments      = self._chk('下载评论',        True)
        self.chk_comment_reply = self._chk('下载评论回复',    True)
        self.chk_media         = self._chk('下载图片/音频/视频', True)
        self.chk_monitor_clip  = self._chk('自动监听剪切板',  False)
        self.chk_original_only = self._chk('只下载原创',      False)
        self.chk_mcp           = self._chk('启动MCP',         False)

        for w in (self.chk_date_prefix, self.chk_comments, self.chk_comment_reply,
                  self.chk_media, self.chk_monitor_clip, self.chk_original_only, self.chk_mcp):
            layout.addWidget(w)

        layout.addStretch(1)
        self.chk_monitor_clip.stateChanged.connect(self._on_monitor_clip_toggle)
        return layout

    def _build_time_row(self):
        outer = QHBoxLayout()
        outer.setSpacing(20)

        # 等待时间
        outer.addWidget(QLabel('等待时间（秒）：'))
        self.spin_wait = QSpinBox()
        self.spin_wait.setRange(1, 60)
        self.spin_wait.setValue(10)
        self.spin_wait.setFixedWidth(70)
        self.spin_wait.valueChanged.connect(lambda v: setattr(self.batch_dl, 'wait_sec', v))
        outer.addWidget(self.spin_wait)

        outer.addWidget(QLabel('选择时间：'))

        self.radio_all   = QRadioButton('全部')
        self.radio_today = QRadioButton('当天')
        self.radio_month = QRadioButton('一个月内')
        self.radio_year  = QRadioButton('一年内')
        self.radio_custom= QRadioButton('自定义')
        self.radio_all.setChecked(True)

        self.time_group = QButtonGroup(self)
        for r in (self.radio_all, self.radio_today, self.radio_month, self.radio_year, self.radio_custom):
            self.time_group.addButton(r)
            outer.addWidget(r)

        self.date_from = QDateEdit(QDate(2000, 1, 1))
        self.date_from.setCalendarPopup(True)
        self.date_from.setFixedWidth(110)
        outer.addWidget(self.date_from)

        outer.addWidget(QLabel('~'))

        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.setFixedWidth(110)
        outer.addWidget(self.date_to)

        outer.addStretch(1)

        # 超过阅读量
        outer.addWidget(QLabel('下载超过阅读量的文章：'))
        self.spin_read = QSpinBox()
        self.spin_read.setRange(0, 9999999)
        self.spin_read.setValue(0)
        self.spin_read.setFixedWidth(90)
        outer.addWidget(self.spin_read)

        # 起始页数
        outer.addWidget(QLabel('开始下载页数：'))
        self.spin_page = QSpinBox()
        self.spin_page.setRange(-1, 9999)
        self.spin_page.setValue(-1)
        self.spin_page.setFixedWidth(70)
        outer.addWidget(self.spin_page)

        return outer

    def _build_log_area(self):
        frame = QFrame()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)

        header = QHBoxLayout()
        header.addWidget(QLabel('日志：'))
        self.btn_clear_log = QPushButton('清空日志')
        self.btn_clear_log.setFixedSize(80, 24)
        self.btn_clear_log.clicked.connect(lambda: self.log_area.clear())
        self.btn_stop = QPushButton('停止下载')
        self.btn_stop.setFixedSize(80, 24)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._on_stop)
        self.btn_choose_dir = QPushButton('选择保存目录')
        self.btn_choose_dir.setFixedSize(100, 24)
        self.btn_choose_dir.clicked.connect(self._on_choose_dir)
        header.addWidget(self.btn_clear_log)
        header.addWidget(self.btn_stop)
        header.addWidget(self.btn_choose_dir)
        header.addStretch(1)
        self.lbl_save_dir = QLabel(f'保存至: {self.DEFAULT_SAVE_DIR}')
        self.lbl_save_dir.setStyleSheet('color: #888; font-size: 11px;')
        header.addWidget(self.lbl_save_dir)
        layout.addLayout(header)

        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setMinimumHeight(220)
        self.log_area.setFont(QFont('Consolas', 9))
        layout.addWidget(self.log_area)

        # 初始提示
        self._log(
            '使用教程：如果需要批量下载公众号历史文章，先获取公众号id，'
            '然后在微信打开复制的链接，等公众号页面加载后，软件会自动获取密钥\n'
            f'官网地址：https://github.com/qiye45/wechatDownload\n'
            f'保存目录：{self.DEFAULT_SAVE_DIR}'
        )

        return frame

    # ── 辅助 ─────────────────────────────────────
    def _chk(self, text, checked=True, enabled=True) -> QCheckBox:
        cb = QCheckBox(text)
        cb.setChecked(checked)
        cb.setEnabled(enabled)
        return cb

    @property
    def save_dir(self) -> str:
        return getattr(self, '_save_dir', self.DEFAULT_SAVE_DIR)

    @save_dir.setter
    def save_dir(self, v):
        self._save_dir = v
        self.lbl_save_dir.setText(f'保存至: {v}')

    def _log(self, msg: str):
        self.log_area.append(f'[{datetime.now().strftime("%H:%M:%S")}] {msg}')
        self.log_area.verticalScrollBar().setValue(
            self.log_area.verticalScrollBar().maximum()
        )

    def _get_formats(self) -> dict:
        return {
            'html' : self.chk_html.isChecked(),
            'word' : self.chk_word.isChecked(),
            'pdf'  : self.chk_pdf.isChecked(),
            'md'   : self.chk_md.isChecked(),
            'mhtml': self.chk_mhtml.isChecked(),
        }

    def _apply_style(self):
        qapp = QApplication.instance()
        qapp.setStyleSheet(DARK_STYLE if self.dark_mode else LIGHT_STYLE)

    def _set_busy(self, busy: bool):
        for btn in (self.btn_download_single, self.btn_get_id, self.btn_batch, self.btn_export_data):
            btn.setEnabled(not busy)
        self.btn_stop.setEnabled(busy)

    # ── 事件处理 ─────────────────────────────────
    def _on_toggle_dark(self):
        self.dark_mode = self.toggle_dark.isChecked()
        self.toggle_dark.setText('●' if self.dark_mode else '○')
        self._apply_style()

    def _on_choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, '选择保存目录', self.save_dir)
        if d:
            self.save_dir = d
            self._log(f'保存目录已更改为: {d}')

    def _on_open_dir(self):
        make_dir(self.save_dir)
        import subprocess, platform
        if platform.system() == 'Windows':
            os.startfile(self.save_dir)
        elif platform.system() == 'Darwin':
            subprocess.Popen(['open', self.save_dir])
        else:
            subprocess.Popen(['xdg-open', self.save_dir])

    def _on_stop(self):
        self.batch_dl.stop()
        self._log('[用户] 已请求停止下载...')

    def _on_tip(self):
        QMessageBox.information(self, '打赏作者',
            '感谢您的支持！\n请访问 https://github.com/qiye45/wechatDownload 获取更多信息')

    def _on_monitor_clip_toggle(self, state):
        if state == Qt.Checked:
            self._clipboard_timer.timeout.connect(self._check_clipboard)
            self._clipboard_timer.start(1000)
            self._log('[监听] 已开启剪切板监听，复制微信文章链接将自动填入')
        else:
            self._clipboard_timer.stop()
            self._log('[监听] 已关闭剪切板监听')

    def _check_clipboard(self):
        try:
            text = QApplication.clipboard().text().strip()
            if text and text != self._last_clipboard and is_valid_wechat_url(text):
                self._last_clipboard = text
                self.url_input.setText(text)
                self._log(f'[剪切板] 检测到微信链接: {text[:60]}...')
        except Exception:
            pass

    # ── 单篇下载 ─────────────────────────────────
    def _on_download_single(self):
        url = self.url_input.text().strip()
        if not url:
            self._log('[错误] 请先填入微信文章链接')
            return
        if not is_valid_wechat_url(url):
            self._log('[错误] 链接格式不正确，请确认是 mp.weixin.qq.com 开头的链接')
            return

        make_dir(self.save_dir)
        formats = self._get_formats()
        dl_images = self.chk_media.isChecked()
        add_date  = self.chk_date_prefix.isChecked()

        def task():
            from downloader import ArticleDownloader, ImageDownloader, sanitize_filename
            downloader = ArticleDownloader(wait_sec=self.spin_wait.value())
            article = downloader.download(url, self._log)

            folder = ''
            if add_date and article.publish_time:
                folder = article.publish_time[:10].replace('-', '') + '_'
            folder += sanitize_filename(article.title) or 'article'
            article_dir = os.path.join(self.save_dir, folder)
            make_dir(article_dir)

            img_map = {}
            if dl_images and article.images:
                self._log(f'[图片] 开始下载 {len(article.images)} 张图片...')
                img_dl = ImageDownloader()
                img_map = img_dl.download_all(article, article_dir, self._log)

            exporter = ArticleExporter()
            exporter.export(article, article_dir, formats, img_map, self._log)
            self._log(f'[完成] 文章已保存至: {article_dir}')

        self._run_worker(task)

    # ── 获取公众号 ID ─────────────────────────────
    def _on_get_account_id(self):
        url = self.url_input.text().strip()
        self._log(
            '[获取公众号ID]\n'
            '步骤1：在微信中打开目标公众号的主页\n'
            '步骤2：点击右上角"..."菜单 → 复制链接\n'
            '步骤3：将链接粘贴到上方输入框，本软件将自动解析 __biz 参数\n'
        )
        if url and 'profile_ext' in url and '__biz=' in url:
            info = self.batch_dl.get_account_info_from_url(url, self._log)
            if info:
                self._log(f'[成功] 公众号 biz: {info.get("__biz")}\n'
                          f'       请点击"2.批量下载文章"开始下载')
        else:
            self._log('[提示] 请将公众号主页链接（含 __biz 参数）粘贴到输入框后再点击此按钮')

    # ── 批量下载 ─────────────────────────────────
    def _on_batch_download(self):
        url = self.url_input.text().strip()
        if not url:
            self._log('[错误] 请填入公众号主页链接或文章链接')
            return

        # 如果是文章链接，先当做单篇下载
        if is_valid_wechat_url(url) and 'profile_ext' not in url:
            self._log('[提示] 检测到单篇文章链接，请先点击"1.获取公众号id"后再批量下载\n'
                      '       或直接点击"文章下载"下载本篇文章')
            return

        info = self.batch_dl.get_account_info_from_url(url, self._log)
        if not info:
            return

        make_dir(self.save_dir)
        biz      = info['__biz']
        formats  = self._get_formats()
        dl_images = self.chk_media.isChecked()
        add_date  = self.chk_date_prefix.isChecked()

        # 重置停止标志
        self.batch_dl._stop_event.clear()

        def task():
            self._log(f'[批量] 正在获取文章列表（biz={biz}）...')
            articles = self.batch_dl.fetch_article_list(biz, count=20, log_fn=self._log)

            if not articles:
                self._log(
                    '[提示] 未能获取文章列表。\n'
                    '       微信公众号接口需要有效的 Cookie/Token。\n'
                    '       请在浏览器登录 mp.weixin.qq.com 后将 Cookie 配置到程序中。\n'
                    '       详见 README.md 中的"Cookie 配置"说明。'
                )
                return

            self._log(f'[批量] 共获取 {len(articles)} 篇文章，开始下载...')
            self.batch_dl.download_articles(
                articles,
                self.save_dir,
                formats,
                download_images=dl_images,
                add_date_prefix=add_date,
                log_fn=self._log,
                progress_fn=lambda c, t: self._log(f'[进度] {c}/{t}'),
            )

        self._run_worker(task)

    # ── 导出文章数据 ─────────────────────────────
    def _on_export_data(self):
        import json as _json
        if not self._article_list:
            self._log('[提示] 暂无文章数据，请先批量获取文章列表')
            return
        path, _ = QFileDialog.getSaveFileName(self, '保存文章数据', '', 'JSON Files (*.json)')
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                _json.dump(self._article_list, f, ensure_ascii=False, indent=2)
            self._log(f'[导出] 文章数据已保存至: {path}')

    # ── 工作线程管理 ─────────────────────────────
    def _run_worker(self, task_fn):
        if self.worker and self.worker.isRunning():
            self._log('[提示] 当前已有任务在运行，请等待完成或点击停止')
            return

        self._set_busy(True)
        self.worker = DownloadWorker(task_fn)
        self.worker.log_signal.connect(self._log)
        self.worker.finished_signal.connect(lambda: self._set_busy(False))
        self.worker.start()

    # ── 关闭事件 ─────────────────────────────────
    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            reply = QMessageBox.question(
                self, '确认退出', '下载任务正在进行中，确定要退出吗？',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if reply == QMessageBox.No:
                event.ignore()
                return
            self.batch_dl.stop()
            self.worker.wait(2000)
        event.accept()

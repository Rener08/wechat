# wechat_downloader

一个面向桌面工作流的微信公众号批量下载器工程。

当前版本保留了分层架构和状态机主干，同时吸收了更实用的成品交互，重点覆盖这些主线：

1. 文章链接 -> 解析公众号标识
2. 进入等待上下文状态
3. 接收并校验上下文 payload
4. 批量任务调度
5. 文章导出
6. 任务历史记录
7. GUI 配置持久化

---

## 当前能力

### 已完成
- PySide6 桌面 GUI
- 状态机驱动流程
- `AccountResolver` 接口与 `StubAccountResolver`
- `PublicArticleAccountResolver` 公开页面解析占位
- `ContextManager` 与本地 session 持久化
- `TaskRunner` 后台批量任务
- `StubHistoryFetcher`
- `StubArticleDownloader`
- `GenericPublicArticleDownloader`
- HTML / Markdown / TXT 导出
- 可选 DOCX / PDF 导出
- 公开图片本地化开关
- 深色模式
- 剪贴板监听
- 最近任务面板
- 任务详情查看
- 打开导出目录
- 配置持久化
- pytest 基础测试
- URL 批量导入（TXT/CSV）
- `ArticleStore` 去重记录

### 当前仍是占位 / 安全骨架
- 真实上下文来源未接入
- 真实公众号目录翻页未接入
- 真实私有页面解析未接入
- 多账号会话管理未接入
- DOCX / PDF 依赖未安装时会自动跳过

---

## 目录结构

```text
wechat_downloader/
├─ requirements.txt
├─ pyproject.toml
├─ README.md
├─ wechat_downloader/
│  ├─ __init__.py
│  ├─ app.py
│  ├─ models/
│  │  ├─ __init__.py
│  │  ├─ enums.py
│  │  ├─ account.py
│  │  ├─ context.py
│  │  ├─ article.py
│  │  └─ task.py
│  ├─ core/
│  │  ├─ __init__.py
│  │  ├─ account_resolver.py
│  │  ├─ context_manager.py
│  │  ├─ history_fetcher.py
│  │  ├─ downloader.py
│  │  ├─ exporters.py
│  │  ├─ task_runner.py
│  │  └─ url_batch_loader.py
│  ├─ gui/
│  │  ├─ __init__.py
│  │  ├─ state_controller.py
│  │  └─ event_bus.py
│  ├─ services/
│  │  └─ mitm/
│  │     ├─ __init__.py
│  │     ├─ addon.py
│  │     └─ proxy_runner.py
│  └─ storage/
│     ├─ __init__.py
│     ├─ config_store.py
│     ├─ session_store.py
│     ├─ task_store.py
│     └─ article_store.py
└─ tests/
   ├─ test_state_controller.py
   ├─ test_context_manager.py
   ├─ test_task_runner.py
   ├─ test_exporters.py
   ├─ test_task_store.py
   ├─ test_app_config_store.py
   ├─ test_task_detail_flow.py
   ├─ test_public_downloader.py
   ├─ test_url_batch_loader.py
   └─ test_article_store.py
```

---

## 安装

建议使用 Python 3.12。

```bash
python -m venv .venv
source .venv/bin/activate   # Windows 请改用 .venv\Scripts\activate
pip install -r requirements.txt
```

---

## 运行

```bash
python -m wechat_downloader.app
```

如果你要启用 DOCX / PDF 导出，建议额外安装：

```bash
pip install python-docx weasyprint
# 或安装 pdfkit + wkhtmltopdf
```

---

## 测试

```bash
cd wechat_downloader
pytest -q
```

---

## 当前推荐的开发节奏

### 第一阶段
先用：
- `StubAccountResolver`
- 手动注入 payload
- `StubHistoryFetcher`
- `StubArticleDownloader`

把状态机、任务链和导出链完全跑通。

### 第二阶段
替换为真实实现：
- `PublicArticleAccountResolver`
- `ContextManager` 的 payload 来源
- `HistoryFetcher`
- `ArticleDownloader`

### 第三阶段
增强外围能力：
- 图片本地化细化
- DOCX / PDF 导出
- 任务历史 UI
- 多账号会话
- 打包分发

---

## 设计原则

- GUI 不承载抓取细节
- 上下文获取层必须独立
- 批量任务必须可取消、可追踪
- 配置和任务记录必须落地
- 先跑通主干，再做格式和体验优化

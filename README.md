# 微信公众号文章批量下载工具

Python 复刻版，界面还原截图，功能完整。

---

## 功能

| 功能 | 说明 |
|------|------|
| 单篇下载 | 粘贴任意微信文章链接，一键下载 |
| 批量下载 | 通过公众号主页链接批量获取历史文章 |
| 多格式导出 | HTML / WORD(.docx) / PDF / Markdown / MHTML |
| 图片下载 | 自动下载文章内所有图片并本地化 |
| 剪切板监听 | 复制微信链接自动填入 |
| 暗黑模式 | 一键切换 |
| 自定义时间范围 | 全部/当天/一月/一年/自定义区间 |

---

## 安装依赖

```bash
pip install PyQt5 requests beautifulsoup4 python-docx html2text lxml Pillow
# PDF 导出（可选，任选其一）
pip install weasyprint
# 或
pip install pdfkit  # 需要额外安装 wkhtmltopdf
```

---

## 运行

```bash
cd wechat_downloader
python main.py
```

---

## 单篇文章下载

1. 在微信中打开文章
2. 点击右上角 `...` → **复制链接**
3. 粘贴到输入框
4. 点击 **文章下载**

---

## 批量下载（需要 Cookie）

微信公众号历史文章列表接口需要登录态 Cookie。

### 获取 Cookie 步骤

1. 用 Chrome 登录 `https://mp.weixin.qq.com`（公众号后台）
2. 按 F12 → Network → 找任意请求 → 复制 Cookie 头
3. 在代码 `downloader.py` 中调用：

```python
batch_dl.set_cookies_from_string("your_cookie_string_here")
```

### 获取公众号 BIZ

1. 在微信中打开目标公众号
2. 点击右上角 `...` → **复制链接**
3. 链接格式：`https://mp.weixin.qq.com/mp/profile_ext?action=home&__biz=MjM5...`
4. 粘贴到输入框 → 点击 **1.获取公众号id**
5. 再点击 **2.批量下载文章**

---

## 项目结构

```
wechat_downloader/
├── main.py          # 启动入口
├── main_window.py   # PyQt5 主窗口
├── downloader.py    # 下载核心逻辑
├── exporters.py     # 多格式导出
└── README.md
```

---

## 导出格式说明

| 格式 | 依赖 | 备注 |
|------|------|------|
| HTML | 无 | 含样式，可直接浏览器打开 |
| WORD | python-docx | 含图片、标题层级 |
| PDF  | weasyprint 或 reportlab | 优先 weasyprint |
| MD   | html2text | 图片路径本地化 |
| MHTML | 无 | 单文件，含内嵌图片 |

---

## 注意事项

- 本工具仅供学习研究，请遵守微信服务条款
- 不要过快频繁请求，建议等待时间设置 ≥ 5 秒
- 如遇访问限制，适当增加等待时间

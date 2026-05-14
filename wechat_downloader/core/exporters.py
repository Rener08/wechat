from __future__ import annotations

import html
import re
from pathlib import Path
from typing import List, Tuple
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from wechat_downloader.models.article import ArticleRecord
from wechat_downloader.models.task import BatchTaskConfig


def safe_filename(name: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\r\n]', "_", name).strip(" .")
    if not cleaned:
        cleaned = "untitled"
    return cleaned[:max_len]


def render_html(article: ArticleRecord) -> str:
    title = html.escape(article.title)
    author = html.escape(article.author)
    publish_time = html.escape(article.publish_time)
    url = html.escape(article.url)

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
  <style>
    body {{
      max-width: 860px;
      margin: 40px auto;
      padding: 0 16px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      line-height: 1.8;
    }}
    .meta {{
      color: #666;
      margin-bottom: 24px;
      padding-bottom: 12px;
      border-bottom: 1px solid #eee;
    }}
    img {{
      max-width: 100%;
      height: auto;
    }}
  </style>
</head>
<body>
  <h1>{title}</h1>
  <div class="meta">
    <div>作者：{author}</div>
    <div>发布时间：{publish_time}</div>
    <div>原文链接：<a href="{url}">{url}</a></div>
  </div>
  {article.content_html}
</body>
</html>"""


def render_markdown(article: ArticleRecord) -> str:
    soup = BeautifulSoup(article.content_html, "lxml")

    lines = [f"# {article.title}", ""]
    lines.append(f"- 作者：{article.author}")
    lines.append(f"- 发布时间：{article.publish_time}")
    lines.append(f"- 原文链接：{article.url}")
    lines.append("")

    for node in soup.find_all(["h1", "h2", "h3", "p", "blockquote", "li", "img"]):
        text = node.get_text(" ", strip=True)

        if node.name == "h1" and text:
            lines.extend([f"# {text}", ""])
        elif node.name == "h2" and text:
            lines.extend([f"## {text}", ""])
        elif node.name == "h3" and text:
            lines.extend([f"### {text}", ""])
        elif node.name == "blockquote" and text:
            lines.extend([f"> {text}", ""])
        elif node.name == "li" and text:
            lines.append(f"- {text}")
        elif node.name == "img":
            src = node.get("src") or node.get("data-src") or ""
            if src:
                lines.extend([f"![]({src})", ""])
        elif text:
            lines.extend([text, ""])

    return "\n".join(lines).strip() + "\n"


def render_txt(article: ArticleRecord) -> str:
    return (
        f"{article.title}\n\n"
        f"作者：{article.author}\n"
        f"发布时间：{article.publish_time}\n"
        f"原文链接：{article.url}\n\n"
        f"{article.content_text}\n"
    )


def _guess_image_ext(url: str) -> str:
    path = urlparse(url).path.lower()
    for ext in [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"]:
        if path.endswith(ext):
            return ext
    return ".jpg"


def _download_public_image(url: str, save_path: Path, timeout: int = 15) -> bool:
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                )
            },
        )
        resp.raise_for_status()
        save_path.write_bytes(resp.content)
        return True
    except Exception:
        return False


def localize_public_images(
    article: ArticleRecord, article_dir: Path
) -> Tuple[str, int]:
    """
    仅处理公开可访问图片 URL。
    下载失败时保留原始链接。
    """
    soup = BeautifulSoup(article.content_html, "lxml")
    images_dir = article_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    localized_count = 0

    for idx, img in enumerate(soup.find_all("img"), start=1):
        src = img.get("src") or img.get("data-src") or ""
        if not src:
            continue
        if not src.startswith(("http://", "https://")):
            continue

        ext = _guess_image_ext(src)
        filename = f"img_{idx:03d}{ext}"
        save_path = images_dir / filename

        ok = _download_public_image(src, save_path)
        if ok:
            img["src"] = f"images/{filename}"
            if img.has_attr("data-src"):
                del img["data-src"]
            localized_count += 1

    body = soup.body
    if body is not None:
        content_html = "".join(str(x) for x in body.contents)
    else:
        content_html = str(soup)

    return content_html, localized_count


class ExportManager:
    def __init__(self, output_dir: Path) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export_article(
        self, article: ArticleRecord, config: BatchTaskConfig
    ) -> List[Path]:
        article_dir = self.output_dir / safe_filename(article.title)
        article_dir.mkdir(parents=True, exist_ok=True)

        exported: List[Path] = []
        working_article = ArticleRecord(
            title=article.title,
            url=article.url,
            author=article.author,
            publish_time=article.publish_time,
            content_html=article.content_html,
            content_text=article.content_text,
            status=article.status,
            error=article.error,
        )

        if getattr(config, "localize_images", False):
            localized_html, localized_count = localize_public_images(
                working_article, article_dir
            )
            working_article.content_html = localized_html

        txt_path = article_dir / f"{safe_filename(working_article.title)}.txt"
        txt_path.write_text(render_txt(working_article), encoding="utf-8")
        exported.append(txt_path)

        if config.export_md:
            md_path = article_dir / f"{safe_filename(working_article.title)}.md"
            md_path.write_text(render_markdown(working_article), encoding="utf-8")
            exported.append(md_path)

        if config.export_html:
            html_path = article_dir / f"{safe_filename(working_article.title)}.html"
            html_path.write_text(render_html(working_article), encoding="utf-8")
            exported.append(html_path)

        if getattr(config, "export_docx", False):
            docx_path = self._export_docx(working_article, article_dir)
            if docx_path is not None:
                exported.append(docx_path)

        if getattr(config, "export_pdf", False):
            pdf_path = self._export_pdf(working_article, article_dir)
            if pdf_path is not None:
                exported.append(pdf_path)

        return exported

    def _export_docx(
        self, article: ArticleRecord, article_dir: Path
    ) -> Path | None:
        try:
            from docx import Document
            from docx.shared import Inches
        except ImportError:
            return None

        doc = Document()
        doc.add_heading(article.title or "无标题", level=1)

        meta = doc.add_paragraph()
        meta.add_run(f"作者: {article.author or '未知'}  ")
        meta.add_run(f"发布时间: {article.publish_time or '未知'}")
        doc.add_paragraph(f"原文链接: {article.url}")

        soup = BeautifulSoup(article.content_html, "lxml")
        for node in soup.find_all(["h1", "h2", "h3", "p", "blockquote", "img", "li"]):
            text = node.get_text(" ", strip=True)

            if node.name in {"h1", "h2", "h3"} and text:
                doc.add_heading(text, level=int(node.name[1]))
            elif node.name == "blockquote" and text:
                doc.add_paragraph(text, style="Quote")
            elif node.name == "li" and text:
                doc.add_paragraph(text, style="List Bullet")
            elif node.name == "img":
                src = node.get("src") or node.get("data-src") or ""
                if src.startswith("data:image/"):
                    continue
                local_path = self._resolve_local_image_path(article_dir, src)
                if local_path and local_path.exists():
                    try:
                        doc.add_picture(str(local_path), width=Inches(5.8))
                    except Exception:
                        pass
            elif text:
                doc.add_paragraph(text)

        path = article_dir / f"{safe_filename(article.title)}.docx"
        doc.save(path)
        return path

    def _export_pdf(self, article: ArticleRecord, article_dir: Path) -> Path | None:
        html_text = render_html(article)
        path = article_dir / f"{safe_filename(article.title)}.pdf"

        try:
            from weasyprint import HTML as WeasyHTML
        except ImportError:
            WeasyHTML = None

        if WeasyHTML is not None:
            try:
                WeasyHTML(string=html_text, base_url=str(article_dir)).write_pdf(path)
                return path
            except Exception:
                pass

        try:
            import pdfkit

            pdfkit.from_string(html_text, str(path))
            return path
        except Exception:
            return None

    @staticmethod
    def _resolve_local_image_path(article_dir: Path, src: str) -> Path | None:
        if not src:
            return None
        if src.startswith("images/"):
            return article_dir / src
        if src.startswith("./images/"):
            return article_dir / src[2:]
        return None

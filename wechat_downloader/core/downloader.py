from __future__ import annotations

import abc
import re
from datetime import datetime
from typing import Optional

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from wechat_downloader.models.article import ArticleListItem, ArticleRecord


class ArticleDownloadError(RuntimeError):
    pass


def build_session() -> requests.Session:
    session = requests.Session()

    retry = Retry(
        total=2,
        connect=2,
        read=2,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET", "HEAD"]),
    )
    adapter = HTTPAdapter(max_retries=retry)

    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        }
    )
    return session


class ArticleDownloader(abc.ABC):
    @abc.abstractmethod
    def download(self, item: ArticleListItem) -> ArticleRecord:
        raise NotImplementedError


class StubArticleDownloader(ArticleDownloader):
    def download(self, item: ArticleListItem) -> ArticleRecord:
        html = f"""
        <article>
            <h1>{item.title}</h1>
            <p>这是一个占位正文，用于跑通批量下载链路。</p>
            <p>原始链接：{item.url}</p>
        </article>
        """.strip()

        text = f"{item.title}\n\n这是一个占位正文，用于跑通批量下载链路。\n原始链接：{item.url}"

        return ArticleRecord(
            title=item.title,
            url=item.url,
            author="stub_author",
            publish_time=item.publish_time,
            content_html=html,
            content_text=text,
            status="success",
            error=None,
        )


class GenericPublicArticleDownloader(ArticleDownloader):
    """
    仅用于公开可访问页面。
    不包含登录态、私有接口、动态上下文或受限资源访问逻辑。
    """

    def __init__(
        self,
        timeout: int = 20,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.timeout = timeout
        self.session = session or build_session()

    def download(self, item: ArticleListItem) -> ArticleRecord:
        try:
            resp = self.session.get(
                item.url, timeout=self.timeout, allow_redirects=True
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise ArticleDownloadError(f"请求失败: {item.url} | {exc}") from exc

        resp.encoding = resp.apparent_encoding or resp.encoding or "utf-8"
        html_text = resp.text
        soup = BeautifulSoup(html_text, "lxml")

        title = self._extract_title(soup) or item.title or "未命名文章"
        author = self._extract_author(soup) or "未知作者"
        publish_time = (
            self._extract_publish_time(html_text) or item.publish_time or "未知时间"
        )

        body = self._extract_body(soup)
        if body is None:
            raise ArticleDownloadError(f"未识别到正文区域: {item.url}")

        self._clean_body(body)
        self._normalize_images(body)

        content_html = self._body_to_html(body)
        content_text = body.get_text("\n", strip=True)

        return ArticleRecord(
            title=title,
            url=resp.url,
            author=author,
            publish_time=publish_time,
            content_html=content_html,
            content_text=content_text,
            status="success",
            error=None,
        )

    @staticmethod
    def _extract_title(soup: BeautifulSoup) -> str:
        selectors = [
            "h1.rich_media_title",
            "h1",
        ]
        for selector in selectors:
            node = soup.select_one(selector)
            if node:
                text = node.get_text(" ", strip=True)
                if text:
                    return text

        meta = soup.find("meta", attrs={"property": "og:title"})
        if meta and meta.get("content"):
            return str(meta.get("content")).strip()

        title_tag = soup.find("title")
        if title_tag:
            text = title_tag.get_text(" ", strip=True)
            if text:
                return text

        return ""

    @staticmethod
    def _extract_author(soup: BeautifulSoup) -> str:
        selectors = [
            "#js_name",
            ".profile_meta_value",
            "a.rich_media_meta_link",
        ]
        for selector in selectors:
            node = soup.select_one(selector)
            if node:
                text = node.get_text(" ", strip=True)
                if text:
                    return text

        meta = soup.find("meta", attrs={"name": "author"})
        if meta and meta.get("content"):
            return str(meta.get("content")).strip()

        return ""

    @staticmethod
    def _extract_publish_time(html_text: str) -> str:
        patterns = [
            r'publish_time\s*=\s*"([^"]+)"',
            r'"publish_time"\s*:\s*"([^"]+)"',
            r"var\s+ct\s*=\s*\"?(\d{10})\"?",
        ]
        for pattern in patterns:
            match = re.search(pattern, html_text)
            if not match:
                continue

            value = match.group(1).strip()
            if value.isdigit() and len(value) == 10:
                try:
                    return datetime.fromtimestamp(int(value)).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                except ValueError:
                    return value
            return value

        return ""

    @staticmethod
    def _extract_body(soup: BeautifulSoup):
        selectors = [
            "#js_content",
            "article",
            "main",
            "body",
        ]
        for selector in selectors:
            node = soup.select_one(selector)
            if node is not None:
                return node
        return None

    @staticmethod
    def _clean_body(body) -> None:
        for bad in body.find_all(["script", "style", "noscript"]):
            bad.decompose()

    @staticmethod
    def _normalize_images(body) -> None:
        for img in body.find_all("img"):
            src = img.get("data-src") or img.get("src") or ""
            src = src.strip()

            if src.startswith("//"):
                src = "https:" + src

            if src:
                img["src"] = src

            if img.has_attr("data-src") and img.get("src") == img.get("data-src"):
                del img["data-src"]

    @staticmethod
    def _body_to_html(body) -> str:
        if getattr(body, "name", "") == "body":
            return "".join(str(child) for child in body.contents)
        return str(body)

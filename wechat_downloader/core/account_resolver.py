from __future__ import annotations

import abc
import re
from typing import Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from wechat_downloader.models.account import AccountInfo


class ResolveAccountError(RuntimeError):
    pass


SAFE_QUERY_KEYS = {
    "__biz",
    "mid",
    "idx",
    "sn",
    "chksm",
    "scene",
    "subscene",
    "sessionid",
    "clicktime",
    "enterid",
    "from",
    "biz",
}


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


def normalize_article_url(url: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)

    cleaned: list[tuple[str, str]] = []
    for key in SAFE_QUERY_KEYS:
        for value in query.get(key, []):
            cleaned.append((key, value))

    normalized_query = urlencode(cleaned, doseq=True)
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            normalized_query,
            "",
        )
    )


class AccountResolver(abc.ABC):
    @abc.abstractmethod
    def resolve_from_article_url(self, article_url: str) -> AccountInfo:
        raise NotImplementedError


class StubAccountResolver(AccountResolver):
    """
    安全占位实现：
    - 不依赖私有接口
    - 只从文章 URL 中尽可能提取 __biz
    - 生成一个可展示的 profile_url 占位字段
    """

    def resolve_from_article_url(self, article_url: str) -> AccountInfo:
        if not article_url.startswith(("http://", "https://")):
            raise ResolveAccountError("文章链接格式无效")

        parsed = urlparse(article_url)
        query = parse_qs(parsed.query)
        biz = query.get("__biz", [None])[0]

        if not biz:
            match = re.search(r"__biz=([^&]+)", article_url)
            biz = match.group(1) if match else None

        if not biz:
            raise ResolveAccountError("未能从文章链接中解析出公众号标识 __biz")

        profile_url = (
            f"https://mp.weixin.qq.com/mp/profile_ext?__biz={biz}#wechat_redirect"
        )
        account_name = f"stub_account_{biz[:8]}"

        return AccountInfo(
            account_id=biz,
            account_name=account_name,
            source_article_url=article_url,
            profile_url=profile_url,
            avatar_url=None,
            desc="stub resolver result",
        )


class PublicArticleAccountResolver(AccountResolver):
    """
    公开页面真实解析版：
    1. 跟随短链跳转到最终文章 URL
    2. 从最终 URL / 页面 HTML 中提取 __biz
    3. 规范化文章链接
    4. 尝试从公开 HTML 中提取公众号名称
    """

    def __init__(
        self,
        timeout: int = 15,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.timeout = timeout
        self.session = session or build_session()

    def resolve_from_article_url(self, article_url: str) -> AccountInfo:
        self._validate_url(article_url)

        final_url, html = self._resolve_final_url_and_html(article_url)
        biz = self._extract_biz(final_url)

        if not biz and html:
            biz = self._extract_biz_from_html(html)

        if not biz:
            raise ResolveAccountError("未能从公开链接或页面中解析出公众号标识 __biz")

        normalized_url = normalize_article_url(final_url)
        account_name = self._extract_account_name_from_html(html) if html else ""
        if not account_name:
            account_name = f"account_{biz[:8]}"

        profile_url = (
            f"https://mp.weixin.qq.com/mp/profile_ext?__biz={biz}#wechat_redirect"
        )

        return AccountInfo(
            account_id=biz,
            account_name=account_name,
            source_article_url=normalized_url,
            profile_url=profile_url,
            avatar_url=None,
            desc="public resolver result",
        )

    @staticmethod
    def _validate_url(article_url: str) -> None:
        parsed = urlparse(article_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ResolveAccountError("文章链接格式无效")

    def _resolve_final_url_and_html(self, article_url: str) -> tuple[str, str]:
        try:
            resp = self.session.get(
                article_url,
                allow_redirects=True,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or resp.encoding or "utf-8"
            return resp.url, resp.text
        except requests.RequestException:
            return article_url, ""

    @staticmethod
    def _extract_biz(url: str) -> str:
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        biz = query.get("__biz", [""])[0]
        return biz.strip()

    @staticmethod
    def _extract_biz_from_html(html_text: str) -> str:
        patterns = [
            r'__biz=([^"&]+)',
            r'"__biz"\s*:\s*"([^"]+)"',
            r"var\s+biz\s*=\s*['\"]([^'\"]+)['\"]",
        ]
        for pattern in patterns:
            match = re.search(pattern, html_text)
            if match:
                return match.group(1).strip()
        return ""

    @staticmethod
    def _extract_account_name_from_html(html_text: str) -> str:
        if not html_text:
            return ""

        soup = BeautifulSoup(html_text, "lxml")

        selectors = [
            "#js_name",
            ".profile_meta_value",
            ".account_nickname_inner",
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

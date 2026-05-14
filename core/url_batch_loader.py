from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Iterable, List

from wechat_downloader.models.article import ArticleListItem
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.task import BatchTaskConfig


class UrlBatchLoadError(RuntimeError):
    pass


def normalize_public_url(url: str) -> str:
    return url.strip()


def is_valid_public_url(url: str) -> bool:
    parsed = None
    try:
        from urllib.parse import urlparse

        parsed = urlparse(url)
    except Exception:
        parsed = None
    return bool(parsed and parsed.scheme in {"http", "https"} and parsed.netloc)


class UrlBatchLoader:
    def load(self, path: str | Path) -> List[ArticleListItem]:
        path = Path(path)
        if not path.exists():
            raise UrlBatchLoadError(f"文件不存在: {path}")
        suffix = path.suffix.lower()
        if suffix == ".txt":
            return self.load_from_txt(path)
        if suffix == ".csv":
            return self.load_from_csv(path)
        raise UrlBatchLoadError(f"暂不支持的文件类型: {suffix}")

    def load_from_txt(self, path: Path) -> List[ArticleListItem]:
        content = path.read_text(encoding="utf-8")
        lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
        urls = [normalize_public_url(ln) for ln in lines if is_valid_public_url(ln)]
        return self._to_items(urls)

    def load_from_csv(self, path: Path) -> List[ArticleListItem]:
        urls: List[str] = []
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames:
                raise UrlBatchLoadError("CSV 缺少表头")
            url_field = None
            for candidate in ["url", "URL", "link", "Link", "链接"]:
                if candidate in reader.fieldnames:
                    url_field = candidate
                    break
            if url_field is None:
                raise UrlBatchLoadError("CSV 需要包含 url / link / 链接 之一作为列名")
            for row in reader:
                val = (row.get(url_field) or "").strip()
                if val and is_valid_public_url(val):
                    urls.append(normalize_public_url(val))
        return self._to_items(urls)

    def _to_items(self, urls: Iterable[str]) -> List[ArticleListItem]:
        seen = set()
        items: List[ArticleListItem] = []
        for url in urls:
            if url in seen:
                continue
            seen.add(url)
            items.append(ArticleListItem(title="", url=url, publish_time=""))
        if not items:
            raise UrlBatchLoadError("没有读取到有效 URL")
        return items


class ImportedListHistoryFetcher:
    """Adapter to feed pre-imported URL list as a history fetcher."""

    def __init__(self, items: List[ArticleListItem]) -> None:
        self.items = items

    def fetch(
        self, account: AccountInfo, context: ContextTokenSet, config: BatchTaskConfig
    ) -> List[ArticleListItem]:
        return list(self.items)

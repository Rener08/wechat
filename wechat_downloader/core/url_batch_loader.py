from __future__ import annotations

import abc
import csv
from pathlib import Path
from typing import Iterable, List
from urllib.parse import urlparse

from wechat_downloader.core.history_fetcher import HistoryFetcher
from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.article import ArticleListItem
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.task import BatchTaskConfig


class UrlBatchLoadError(RuntimeError):
    pass


def normalize_public_url(url: str) -> str:
    return url.strip()


def is_valid_public_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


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

    def load_from_txt(self, path: str | Path) -> List[ArticleListItem]:
        path = Path(path)
        raw_lines = path.read_text(encoding="utf-8").splitlines()
        urls = [normalize_public_url(line) for line in raw_lines if line.strip()]
        return self._to_items(urls)

    def load_from_csv(self, path: str | Path) -> List[ArticleListItem]:
        path = Path(path)
        urls: list[str] = []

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
                value = (row.get(url_field) or "").strip()
                if value:
                    urls.append(normalize_public_url(value))

        return self._to_items(urls)

    def _to_items(self, urls: Iterable[str]) -> List[ArticleListItem]:
        seen: set[str] = set()
        items: list[ArticleListItem] = []

        for url in urls:
            if not is_valid_public_url(url):
                continue
            if url in seen:
                continue
            seen.add(url)

            items.append(
                ArticleListItem(
                    title="",
                    url=url,
                    publish_time="",
                    is_original=False,
                    read_count=None,
                )
            )

        if not items:
            raise UrlBatchLoadError("没有读取到有效 URL")

        return items


class ImportedListHistoryFetcher(HistoryFetcher):
    """
    用导入的 URL 列表直接替代目录抓取器。
    """

    def __init__(self, items: List[ArticleListItem]) -> None:
        self.items = items

    def fetch(
        self,
        account: AccountInfo,
        context: ContextTokenSet,
        config: BatchTaskConfig,
    ) -> List[ArticleListItem]:
        return list(self.items)

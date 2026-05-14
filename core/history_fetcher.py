from __future__ import annotations

from typing import List

import abc

from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.article import ArticleListItem
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.task import BatchTaskConfig


class ArticleListFetchError(RuntimeError):
    pass


class HistoryFetcher(abc.ABC):
    @abc.abstractmethod
    def fetch(
        self, account: AccountInfo, context: ContextTokenSet, config: BatchTaskConfig
    ) -> List[ArticleListItem]:
        raise NotImplementedError


class StubHistoryFetcher(HistoryFetcher):
    def fetch(
        self, account: AccountInfo, context: ContextTokenSet, config: BatchTaskConfig
    ) -> List[ArticleListItem]:
        # Basic stub: return two fake items with simple filters support
        if getattr(context, "is_usable", lambda: True)() is False:
            raise ArticleListFetchError("上下文不可用，无法抓取文章列表")

        items = [
            ArticleListItem(
                title=f"{account.account_name} 第 1 页文章 A",
                url="https://example.com/a",
                publish_time="2026-04-01 10:00:00",
                is_original=True,
                read_count=1000,
            ),
            ArticleListItem(
                title=f"{account.account_name} 第 1 页文章 B",
                url="https://example.com/b",
                publish_time="2026-04-02 11:00:00",
                is_original=False,
                read_count=400,
            ),
        ]

        filtered = items
        if getattr(config, "only_original", False):
            filtered = [x for x in filtered if x.is_original]
        if getattr(config, "min_read_count", None) is not None:
            filtered = [
                x for x in filtered if (x.read_count or 0) >= config.min_read_count
            ]
        return filtered

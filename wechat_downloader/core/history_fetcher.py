from __future__ import annotations

import abc
from datetime import datetime
from typing import List

from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.article import ArticleListItem
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.task import BatchTaskConfig


class ArticleListFetchError(RuntimeError):
    pass


class HistoryFetcher(abc.ABC):
    @abc.abstractmethod
    def fetch(
        self,
        account: AccountInfo,
        context: ContextTokenSet,
        config: BatchTaskConfig,
    ) -> List[ArticleListItem]:
        raise NotImplementedError


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None

    value = value.strip()
    fmts = [
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
    ]
    for fmt in fmts:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


class StubHistoryFetcher(HistoryFetcher):
    """
    分页 + 过滤骨架版：
    - 模拟多页目录
    - 支持 start_page / max_pages
    - 支持 start_date / end_date
    - 支持 only_original / min_read_count
    """

    def fetch(
        self,
        account: AccountInfo,
        context: ContextTokenSet,
        config: BatchTaskConfig,
    ) -> List[ArticleListItem]:
        if not context.is_usable():
            raise ArticleListFetchError("上下文不可用，无法抓取文章列表")

        start_page = max(1, config.start_page)
        page_count = config.max_pages if config.max_pages is not None else 3
        page_count = max(1, page_count)

        selected_items: list[ArticleListItem] = []

        for page_no in range(start_page, start_page + page_count):
            selected_items.extend(self._mock_fetch_page(account, page_no))

        selected_items = self._apply_filters(selected_items, config)
        return selected_items

    def _mock_fetch_page(
        self, account: AccountInfo, page_no: int
    ) -> List[ArticleListItem]:
        base_day = (page_no - 1) * 3 + 1

        return [
            ArticleListItem(
                title=f"{account.account_name} 第 {page_no} 页文章 A",
                url=f"https://example.com/{account.account_id}/p{page_no}-a",
                publish_time=f"2026-04-{base_day:02d} 10:00:00",
                is_original=(page_no % 2 == 1),
                read_count=500 * page_no,
            ),
            ArticleListItem(
                title=f"{account.account_name} 第 {page_no} 页文章 B",
                url=f"https://example.com/{account.account_id}/p{page_no}-b",
                publish_time=f"2026-04-{base_day + 1:02d} 11:00:00",
                is_original=True,
                read_count=1200 * page_no,
            ),
            ArticleListItem(
                title=f"{account.account_name} 第 {page_no} 页文章 C",
                url=f"https://example.com/{account.account_id}/p{page_no}-c",
                publish_time=f"2026-04-{base_day + 2:02d} 12:00:00",
                is_original=False,
                read_count=3000 * page_no,
            ),
        ]

    def _apply_filters(
        self,
        items: List[ArticleListItem],
        config: BatchTaskConfig,
    ) -> List[ArticleListItem]:
        filtered = items

        if config.only_original:
            filtered = [x for x in filtered if x.is_original]

        if config.min_read_count is not None:
            filtered = [
                x for x in filtered if (x.read_count or 0) >= config.min_read_count
            ]

        start_dt = _parse_dt(config.start_date)
        end_dt = _parse_dt(config.end_date)

        if start_dt or end_dt:
            tmp: list[ArticleListItem] = []
            for item in filtered:
                item_dt = _parse_dt(item.publish_time)
                if item_dt is None:
                    continue
                if start_dt and item_dt < start_dt:
                    continue
                if end_dt and item_dt > end_dt:
                    continue
                tmp.append(item)
            filtered = tmp

        return filtered

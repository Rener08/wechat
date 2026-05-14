from wechat_downloader.core.url_batch_loader import (
    ImportedListHistoryFetcher,
    UrlBatchLoadError,
    UrlBatchLoader,
)
from wechat_downloader.models.account import AccountInfo
from wechat_downloader.models.context import ContextTokenSet
from wechat_downloader.models.task import BatchTaskConfig


def test_url_batch_loader_from_txt(tmp_path):
    txt_file = tmp_path / "urls.txt"
    txt_file.write_text(
        "\n".join(
            [
                "https://example.com/a",
                "https://example.com/b",
                "https://example.com/a",  # 重复
                "not-a-url",  # 非法
                "",
            ]
        ),
        encoding="utf-8",
    )

    loader = UrlBatchLoader()
    items = loader.load(txt_file)

    assert len(items) == 2
    assert items[0].url == "https://example.com/a"
    assert items[1].url == "https://example.com/b"


def test_url_batch_loader_from_csv(tmp_path):
    csv_file = tmp_path / "urls.csv"
    csv_file.write_text(
        "url\nhttps://example.com/a\nhttps://example.com/b\nhttps://example.com/a\n",
        encoding="utf-8",
    )

    loader = UrlBatchLoader()
    items = loader.load(csv_file)

    assert len(items) == 2
    assert items[0].url == "https://example.com/a"
    assert items[1].url == "https://example.com/b"


def test_url_batch_loader_csv_with_chinese_header(tmp_path):
    csv_file = tmp_path / "urls_zh.csv"
    csv_file.write_text(
        "链接\nhttps://example.com/a\nhttps://example.com/c\n",
        encoding="utf-8",
    )

    loader = UrlBatchLoader()
    items = loader.load(csv_file)

    assert len(items) == 2
    assert items[0].url == "https://example.com/a"
    assert items[1].url == "https://example.com/c"


def test_url_batch_loader_empty_invalid(tmp_path):
    txt_file = tmp_path / "invalid.txt"
    txt_file.write_text(
        "\n".join(
            [
                "not-a-url",
                "ftp://example.com/a",
                "",
            ]
        ),
        encoding="utf-8",
    )

    loader = UrlBatchLoader()

    try:
        loader.load(txt_file)
        assert False, "应该抛出 UrlBatchLoadError"
    except UrlBatchLoadError as exc:
        assert "没有读取到有效 URL" in str(exc)


def test_imported_list_history_fetcher_returns_items():
    items = UrlBatchLoader()._to_items(
        [
            "https://example.com/a",
            "https://example.com/b",
        ]
    )
    fetcher = ImportedListHistoryFetcher(items)

    account = AccountInfo(
        account_id="imported_urls",
        account_name="imported_urls",
        source_article_url="",
        profile_url="",
    )
    context = ContextTokenSet(
        account_id="imported_urls",
        raw_payload={"key": "public_mode", "uin": "public_mode"},
    )
    config = BatchTaskConfig()

    result = fetcher.fetch(account, context, config)

    assert len(result) == 2
    assert result[0].url == "https://example.com/a"
    assert result[1].url == "https://example.com/b"

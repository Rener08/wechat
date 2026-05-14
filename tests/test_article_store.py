from wechat_downloader.models.article import ArticleRecord
from wechat_downloader.storage.article_store import ArticleStore


def test_article_store_mark_and_has_url(tmp_path):
    store = ArticleStore(tmp_path / "articles.json")

    record = ArticleRecord(
        title="文章 A",
        url="https://example.com/a",
        author="tester",
        publish_time="2026-04-17 10:00:00",
        content_html="<article><p>正文</p></article>",
        content_text="正文",
    )

    assert store.has_url("https://example.com/a") is False

    store.mark_downloaded(record, output_dir=str(tmp_path / "exports"))

    assert store.has_url("https://example.com/a") is True

    saved = store.get_by_url("https://example.com/a")
    assert saved is not None
    assert saved["title"] == "文章 A"
    assert saved["author"] == "tester"
    assert saved["output_dir"] == str(tmp_path / "exports")


def test_article_store_get_missing(tmp_path):
    store = ArticleStore(tmp_path / "articles.json")
    assert store.get_by_url("https://example.com/missing") is None


def test_article_store_list_recent(tmp_path):
    store = ArticleStore(tmp_path / "articles.json")

    for idx in range(3):
        record = ArticleRecord(
            title=f"文章 {idx}",
            url=f"https://example.com/{idx}",
            author="tester",
            publish_time="2026-04-17 10:00:00",
            content_html="<article><p>正文</p></article>",
            content_text="正文",
        )
        store.mark_downloaded(record, output_dir=str(tmp_path / "exports"))

    recent = store.list_recent(limit=2)
    assert len(recent) == 2

    keys = list(recent.keys())
    assert keys[0] == "https://example.com/1"
    assert keys[1] == "https://example.com/2"

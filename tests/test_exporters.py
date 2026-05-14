from pathlib import Path

from wechat_downloader.core.exporters import ExportManager, safe_filename
from wechat_downloader.models.article import ArticleRecord
from wechat_downloader.models.task import BatchTaskConfig


def test_safe_filename_basic():
    assert safe_filename('a/b:c*?"<>|') == "a_b_c______"
    assert safe_filename("   ") == "untitled"


def test_export_manager_basic(tmp_path):
    manager = ExportManager(tmp_path / "exports")

    article = ArticleRecord(
        title="测试文章",
        url="https://example.com/a",
        author="tester",
        publish_time="2026-04-17 10:00:00",
        content_html="<article><p>正文内容</p></article>",
        content_text="正文内容",
    )
    config = BatchTaskConfig(
        export_md=True,
        export_html=True,
        output_dir=str(tmp_path / "exports"),
    )

    exported = manager.export_article(article, config)

    assert len(exported) == 3
    assert any(p.suffix == ".txt" for p in exported)
    assert any(p.suffix == ".md" for p in exported)
    assert any(p.suffix == ".html" for p in exported)

    article_dir = tmp_path / "exports" / "测试文章"
    assert article_dir.exists()
    assert (article_dir / "测试文章.txt").exists()
    assert (article_dir / "测试文章.md").exists()
    assert (article_dir / "测试文章.html").exists()


def test_export_manager_localize_images(monkeypatch, tmp_path):
    manager = ExportManager(tmp_path / "exports")

    article = ArticleRecord(
        title="图片文章",
        url="https://example.com/img",
        author="tester",
        publish_time="2026-04-17 10:00:00",
        content_html='<article><p>正文</p><img src="https://example.com/test.jpg" /></article>',
        content_text="正文",
    )
    config = BatchTaskConfig(
        export_md=True,
        export_html=True,
        output_dir=str(tmp_path / "exports"),
        localize_images=True,
    )

    class DummyResponse:
        content = b"fake-image-bytes"

        def raise_for_status(self):
            return None

    def fake_get(url, timeout=15, headers=None):
        return DummyResponse()

    monkeypatch.setattr("wechat_downloader.core.exporters.requests.get", fake_get)

    exported = manager.export_article(article, config)
    assert len(exported) == 3

    article_dir = tmp_path / "exports" / "图片文章"
    images_dir = article_dir / "images"
    assert images_dir.exists()
    assert any(images_dir.iterdir())

    html_file = article_dir / "图片文章.html"
    html_text = html_file.read_text(encoding="utf-8")
    assert "images/img_001.jpg" in html_text

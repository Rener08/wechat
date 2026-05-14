from wechat_downloader.core.account_resolver import PublicArticleAccountResolver
from wechat_downloader.core.downloader import GenericPublicArticleDownloader
from wechat_downloader.models.article import ArticleListItem


class DummyResponse:
    def __init__(self, url: str, text: str, status_code: int = 200):
        self.url = url
        self.text = text
        self.status_code = status_code
        self.encoding = "utf-8"
        self.apparent_encoding = "utf-8"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class DummySession:
    def __init__(self, response: DummyResponse):
        self.response = response

    def get(self, *args, **kwargs):
        return self.response


def test_public_article_account_resolver_extracts_biz_and_name():
    html = """
    <html>
      <head><meta name="author" content="测试公众号"></head>
      <body><span id="js_name">测试公众号</span></body>
    </html>
    """
    resp = DummyResponse(
        url="https://mp.weixin.qq.com/s?__biz=biz_123&mid=1&idx=1&sn=abc&scene=1&foo=bar",
        text=html,
    )
    resolver = PublicArticleAccountResolver(session=DummySession(resp))

    info = resolver.resolve_from_article_url("https://mp.weixin.qq.com/s/short-link")

    assert info.account_id == "biz_123"
    assert info.account_name == "测试公众号"
    assert "__biz=biz_123" in info.source_article_url
    assert "foo=bar" not in info.source_article_url
    assert info.profile_url.startswith("https://mp.weixin.qq.com/mp/profile_ext")


def test_generic_public_article_downloader_extracts_content():
    html = """
    <html>
      <head>
        <title>标题备用</title>
        <meta name="author" content="作者甲">
      </head>
      <body>
        <script>var publish_time = "2026-04-17 10:00:00";</script>
        <h1 class="rich_media_title">正式标题</h1>
        <div id="js_content">
          <p>第一段</p>
          <img data-src="//img.example.com/a.jpg" />
          <script>console.log("remove me")</script>
        </div>
      </body>
    </html>
    """
    resp = DummyResponse(
        url="https://example.com/article-1",
        text=html,
    )
    downloader = GenericPublicArticleDownloader(session=DummySession(resp))

    item = ArticleListItem(
        title="fallback title",
        url="https://example.com/article-1",
        publish_time="",
    )
    record = downloader.download(item)

    assert record.title == "正式标题"
    assert record.author == "作者甲"
    assert record.publish_time == "2026-04-17 10:00:00"
    assert "第一段" in record.content_text
    assert "https://img.example.com/a.jpg" in record.content_html
    assert "console.log" not in record.content_html


def test_generic_public_article_downloader_fallback_publish_time():
    html = """
    <html>
      <body>
        <article><p>正文</p></article>
      </body>
    </html>
    """
    resp = DummyResponse(
        url="https://example.com/article-2",
        text=html,
    )
    downloader = GenericPublicArticleDownloader(session=DummySession(resp))

    item = ArticleListItem(
        title="文章 B",
        url="https://example.com/article-2",
        publish_time="2026-04-18 09:00:00",
    )
    record = downloader.download(item)

    assert record.publish_time == "2026-04-18 09:00:00"
    assert "正文" in record.content_text

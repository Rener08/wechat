from __future__ import annotations

from urllib.parse import parse_qs, urlparse
import re

from wechat_downloader.models.account import AccountInfo


class ResolveAccountError(RuntimeError):
    pass


class PublicAccountResolver:
    """A safe, purely URL-based resolver for public accounts from article URLs.
    This avoids network access and returns a plausible profile URL based on __biz.
    """

    def resolve_from_article_url(self, article_url: str) -> AccountInfo:
        if not article_url.startswith(("http://", "https://")):
            raise ResolveAccountError("文章链接格式无效")

        biz = None
        parsed = urlparse(article_url)
        q = parse_qs(parsed.query)
        if "__biz" in q:
            biz = q["__biz"][0]
        if not biz:
            m = re.search(r"__biz=([^&]+)", article_url)
            biz = m.group(1) if m else None
        if not biz:
            raise ResolveAccountError("未能从文章链接中解析出公众号标识 __biz")

        profile_url = (
            f"https://mp.weixin.qq.com/mp/profile_ext?__biz={biz}#wechat_redirect"
        )
        account_name = f"public_{biz[:8]}"
        return AccountInfo(
            account_id=biz,
            account_name=account_name,
            source_article_url=article_url,
            profile_url=profile_url,
            avatar_url=None,
            desc="public resolver (URL-based)",
        )

# quick_test.py
"""快速测试脚本：测试单个微信文章URL的下载能力"""

import sys
from pathlib import Path

# 将项目根目录加入路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from wechat_downloader.core.account_resolver import (
    PublicArticleAccountResolver,
    ResolveAccountError,
)
from wechat_downloader.core.downloader import (
    GenericPublicArticleDownloader,
    ArticleDownloadError,
)
from wechat_downloader.core.exporters import ExportManager
from wechat_downloader.models.article import ArticleListItem
from wechat_downloader.models.task import BatchTaskConfig


def test_url(url: str):
    print(f"测试URL: {url}")
    print("=" * 60)

    # 1. 测试账号解析
    print("\n1. 解析公众号信息...")
    resolver = PublicArticleAccountResolver()
    try:
        account = resolver.resolve_from_article_url(url)
        print(f"   成功!")
        print(f"   - account_id: {account.account_id}")
        print(f"   - account_name: {account.account_name}")
        print(f"   - profile_url: {account.profile_url}")
    except ResolveAccountError as e:
        print(f"   失败: {e}")
        return
    except Exception as e:
        print(f"   异常: {e}")
        return

    # 2. 测试文章下载
    print("\n2. 下载文章内容...")
    downloader = GenericPublicArticleDownloader()
    item = ArticleListItem(
        title="",
        url=url,
        publish_time="",
    )
    try:
        record = downloader.download(item)
        print(f"   成功!")
        print(f"   - 标题: {record.title}")
        print(f"   - 作者: {record.author}")
        print(f"   - 发布时间: {record.publish_time}")
        print(f"   - 正文长度: {len(record.content_text)} 字符")
        print(f"   - 正文预览: {record.content_text[:200]}...")
    except ArticleDownloadError as e:
        print(f"   失败: {e}")
        return
    except Exception as e:
        print(f"   异常: {type(e).__name__}: {e}")
        return

    # 3. 测试导出
    print("\n3. 导出文章...")
    output_dir = Path.home() / "Downloads" / "wechat_test"
    export_manager = ExportManager(output_dir)
    config = BatchTaskConfig(
        export_md=True,
        export_html=True,
    )
    try:
        exported = export_manager.export_article(record, config)
        print(f"   成功!")
        for path in exported:
            print(f"   - {path}")
    except Exception as e:
        print(f"   失败: {e}")

    print("\n" + "=" * 60)
    print("测试完成!")


if __name__ == "__main__":
    url = "https://mp.weixin.qq.com/s/fPt2dpXNXgQch-fvsceOdQ"
    test_url(url)

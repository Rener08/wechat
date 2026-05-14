# direct_download.py
"""直接下载单个微信文章，不需要密钥流程"""

import sys
from pathlib import Path

project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from wechat_downloader.core.downloader import GenericPublicArticleDownloader
from wechat_downloader.core.exporters import ExportManager
from wechat_downloader.models.article import ArticleListItem
from wechat_downloader.models.task import BatchTaskConfig


def download_article(url: str, output_dir: str = None):
    print(f"正在下载: {url}")
    print("=" * 60)

    # 创建下载器
    downloader = GenericPublicArticleDownloader()

    # 构建文章项
    item = ArticleListItem(
        title="",
        url=url,
        publish_time="",
    )

    try:
        # 下载文章
        record = downloader.download(item)
        print(f"✓ 下载成功")
        print(f"  标题: {record.title}")
        print(f"  作者: {record.author}")
        print(f"  时间: {record.publish_time}")
        print(f"  正文长度: {len(record.content_text)} 字符")

        # 导出
        if output_dir is None:
            output_dir = str(Path.home() / "Downloads" / "wechat_articles")

        export_manager = ExportManager(output_dir)
        config = BatchTaskConfig(
            export_md=True,
            export_html=True,
            localize_images=False,
        )

        exported = export_manager.export_article(record, config)
        print(f"\n✓ 导出成功:")
        for path in exported:
            print(f"  {path}")

        return True

    except Exception as e:
        print(f"✗ 失败: {type(e).__name__}: {e}")
        return False


if __name__ == "__main__":
    # 测试你提供的链接
    url = "https://mp.weixin.qq.com/s/CknnoDXaUJ4pM53DA5Swag"
    download_article(url)

    print("\n" + "=" * 60)
    print("按 Enter 键退出...")
    input()

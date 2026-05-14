"""
微信公众号文章下载核心模块
支持单篇下载、批量下载、多格式导出
"""

import os
import re
import time
import json
import hashlib
import requests
import threading
from datetime import datetime
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup

# ─── 常量 ─────────────────────────────────────────
DEFAULT_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/120.0.0.0 Safari/537.36'
    ),
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Referer': 'https://mp.weixin.qq.com/',
}

WECHAT_ARTICLE_PATTERN = re.compile(
    r'https?://mp\.weixin\.qq\.com/s[/?][\w\-=&]+', re.IGNORECASE
)


# ─── 工具函数 ──────────────────────────────────────
def is_valid_wechat_url(url: str) -> bool:
    return bool(WECHAT_ARTICLE_PATTERN.match(url.strip()))


def sanitize_filename(name: str, max_len: int = 80) -> str:
    name = re.sub(r'[\\/:*?"<>|]', '_', name)
    name = name.strip('. ')
    return name[:max_len] if len(name) > max_len else name


def make_dir(path: str):
    os.makedirs(path, exist_ok=True)


def url_to_filename(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()[:12]


# ─── 文章数据结构 ──────────────────────────────────
class Article:
    def __init__(self):
        self.title: str = ''
        self.author: str = ''
        self.account_name: str = ''
        self.publish_time: str = ''
        self.url: str = ''
        self.content_html: str = ''
        self.content_text: str = ''
        self.digest: str = ''
        self.cover_url: str = ''
        self.read_count: int = 0
        self.like_count: int = 0
        self.images: list = []       # [(url, local_path), ...]
        self.comments: list = []     # [Comment, ...]

    def to_dict(self) -> dict:
        return {
            'title': self.title,
            'author': self.author,
            'account_name': self.account_name,
            'publish_time': self.publish_time,
            'url': self.url,
            'digest': self.digest,
            'read_count': self.read_count,
            'like_count': self.like_count,
        }


class Comment:
    def __init__(self):
        self.nickname: str = ''
        self.content: str = ''
        self.create_time: str = ''
        self.like_count: int = 0
        self.replies: list = []   # [Comment, ...]


# ─── 下载器 ───────────────────────────────────────
class ArticleDownloader:
    """
    单篇文章下载器
    """

    def __init__(self, session: requests.Session = None, wait_sec: int = 3):
        self.session = session or self._make_session()
        self.wait_sec = wait_sec

    # ── Session ──────────────────────────────────
    def _make_session(self) -> requests.Session:
        s = requests.Session()
        s.headers.update(DEFAULT_HEADERS)
        s.timeout = 30
        return s

    def set_cookies(self, cookies: dict):
        """设置 Cookie，用于访问需要登录的内容"""
        self.session.cookies.update(cookies)

    # ── 主下载入口 ────────────────────────────────
    def download(self, url: str, log_fn=None) -> Article:
        """
        下载单篇文章，返回 Article 对象
        log_fn: 日志回调 fn(str)
        """
        def log(msg):
            if log_fn:
                log_fn(msg)

        article = Article()
        article.url = url

        log(f'[开始] 正在请求: {url}')
        try:
            resp = self.session.get(url, timeout=30)
            resp.raise_for_status()
            resp.encoding = 'utf-8'
        except requests.RequestException as e:
            log(f'[错误] 请求失败: {e}')
            raise

        soup = BeautifulSoup(resp.text, 'lxml')
        self._parse_meta(article, soup, resp.text)
        self._parse_content(article, soup)
        log(f'[完成] 标题: {article.title}  作者: {article.author}')
        return article

    # ── 解析 ─────────────────────────────────────
    def _parse_meta(self, article: Article, soup: BeautifulSoup, html: str):
        # 标题
        title_tag = (
            soup.find('h1', id='activity-name') or
            soup.find('h1', class_='rich_media_title') or
            soup.find('meta', attrs={'property': 'og:title'})
        )
        if title_tag:
            if title_tag.name == 'meta':
                article.title = title_tag.get('content', '').strip()
            else:
                article.title = title_tag.get_text(strip=True)

        # 作者
        author_tag = (
            soup.find('span', id='js_name') or
            soup.find('a', id='js_name') or
            soup.find('meta', attrs={'name': 'author'})
        )
        if author_tag:
            if author_tag.name == 'meta':
                article.author = author_tag.get('content', '').strip()
            else:
                article.author = author_tag.get_text(strip=True)

        # 公众号名称
        account_tag = soup.find('strong', class_='profile_nickname')
        if account_tag:
            article.account_name = account_tag.get_text(strip=True)

        # 发布时间 —— 从 JS 变量中提取
        time_patterns = [
            r'var\s+ct\s*=\s*["\']?(\d+)["\']?',
            r'"publish_time"\s*:\s*(\d+)',
            r'createTime\s*=\s*(\d+)',
        ]
        for pat in time_patterns:
            m = re.search(pat, html)
            if m:
                ts = int(m.group(1))
                article.publish_time = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
                break

        # 封面图
        cover = soup.find('meta', attrs={'property': 'og:image'})
        if cover:
            article.cover_url = cover.get('content', '')

        # 摘要
        digest = soup.find('meta', attrs={'name': 'description'})
        if digest:
            article.digest = digest.get('content', '').strip()

        # 阅读/点赞（这些通常需要 AJAX 请求，此处从 JS 变量尝试提取）
        for pat, attr in [
            (r'read_num\s*[:=]\s*(\d+)', 'read_count'),
            (r'like_num\s*[:=]\s*(\d+)', 'like_count'),
        ]:
            m = re.search(pat, html)
            if m:
                setattr(article, attr, int(m.group(1)))

    def _parse_content(self, article: Article, soup: BeautifulSoup):
        content_div = (
            soup.find('div', id='js_content') or
            soup.find('div', class_='rich_media_content')
        )
        if not content_div:
            article.content_html = ''
            article.content_text = ''
            return

        # 收集图片链接
        for img in content_div.find_all('img'):
            src = img.get('data-src') or img.get('src') or ''
            if src:
                article.images.append(src)

        article.content_html = str(content_div)
        article.content_text = content_div.get_text(separator='\n', strip=True)


# ─── 图片下载 ─────────────────────────────────────
class ImageDownloader:
    def __init__(self, session: requests.Session = None):
        self.session = session or requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def download_all(self, article: Article, save_dir: str, log_fn=None) -> dict:
        """
        下载文章中所有图片，返回 {原始URL: 本地路径} 映射
        """
        def log(msg):
            if log_fn:
                log_fn(msg)

        mapping = {}
        img_dir = os.path.join(save_dir, 'images')
        make_dir(img_dir)

        for i, url in enumerate(article.images, 1):
            try:
                ext = self._guess_ext(url)
                filename = f'img_{i:03d}{ext}'
                local_path = os.path.join(img_dir, filename)
                resp = self.session.get(url, timeout=20)
                resp.raise_for_status()
                with open(local_path, 'wb') as f:
                    f.write(resp.content)
                mapping[url] = local_path
                log(f'  [图片] {i}/{len(article.images)} 已保存: {filename}')
            except Exception as e:
                log(f'  [图片] 下载失败: {url[:60]}... {e}')
        return mapping

    def _guess_ext(self, url: str) -> str:
        path = urlparse(url).path
        ext = os.path.splitext(path)[1].lower()
        return ext if ext in ('.jpg', '.jpeg', '.png', '.gif', '.webp') else '.jpg'


# ─── 批量下载器 ───────────────────────────────────
class BatchDownloader:
    """
    批量下载公众号历史文章
    需要先通过 get_account_articles() 获取文章列表
    """

    # 微信公众号历史消息接口（需要 Cookie/Token）
    HISTORY_API = 'https://mp.weixin.qq.com/mp/profile_ext'

    def __init__(self, session: requests.Session = None, wait_sec: int = 5):
        self.session = session or requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.wait_sec = wait_sec
        self._stop_event = threading.Event()
        self.article_downloader = ArticleDownloader(self.session, wait_sec)

    def stop(self):
        self._stop_event.set()

    def is_stopped(self):
        return self._stop_event.is_set()

    def set_cookies_from_string(self, cookie_str: str):
        """从浏览器复制的 Cookie 字符串解析并设置"""
        for part in cookie_str.split(';'):
            part = part.strip()
            if '=' in part:
                k, v = part.split('=', 1)
                self.session.cookies.set(k.strip(), v.strip())

    def get_account_info_from_url(self, url: str, log_fn=None) -> dict:
        """
        从公众号历史消息页面 URL 提取 biz 等参数
        URL 格式: https://mp.weixin.qq.com/mp/profile_ext?action=home&__biz=xxx&scene=124
        """
        def log(msg):
            if log_fn:
                log_fn(msg)

        parsed = urlparse(url)
        params = {}
        for part in parsed.query.split('&'):
            if '=' in part:
                k, v = part.split('=', 1)
                params[k] = v

        biz = params.get('__biz', '')
        if not biz:
            log('[错误] URL 中未找到 __biz 参数，请确认是公众号主页链接')
            return {}

        log(f'[信息] 公众号 biz: {biz}')
        return {'__biz': biz, 'scene': params.get('scene', '124')}

    def fetch_article_list(
        self,
        biz: str,
        count: int = 10,
        offset: int = 0,
        token: str = '',
        log_fn=None,
    ) -> list:
        """
        获取公众号文章列表（需要有效的 Cookie 和 token）
        返回文章 URL 列表
        """
        def log(msg):
            if log_fn:
                log_fn(msg)

        params = {
            'action': 'getmsg',
            '__biz': biz,
            'f': 'json',
            'offset': offset,
            'count': count,
            'is_ok': 1,
            'scene': 124,
            'uin': '',
            'key': '',
            'pass_ticket': '',
            'wxtoken': token,
        }

        try:
            resp = self.session.get(self.HISTORY_API, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            log(f'[错误] 获取文章列表失败: {e}')
            log('[提示] 请确保已在微信中打开公众号主页并复制链接，且 Cookie 有效')
            return []

        if data.get('ret') != 0:
            log(f'[错误] 接口返回错误: {data.get("errmsg", "未知错误")}')
            return []

        general_msg_list = data.get('general_msg_list', '{}')
        if isinstance(general_msg_list, str):
            try:
                general_msg_list = json.loads(general_msg_list)
            except Exception:
                return []

        articles = []
        for item in general_msg_list.get('list', []):
            comm_msg = item.get('comm_msg_info', {})
            app_msg = item.get('app_msg_ext_info', {})
            if app_msg:
                url = app_msg.get('content_url', '').replace('&amp;', '&')
                if url:
                    articles.append({
                        'url': url,
                        'title': app_msg.get('title', ''),
                        'digest': app_msg.get('digest', ''),
                        'publish_time': comm_msg.get('datetime', 0),
                    })
                # 多图文的其他文章
                for sub in app_msg.get('multi_app_msg_item_list', []):
                    sub_url = sub.get('content_url', '').replace('&amp;', '&')
                    if sub_url:
                        articles.append({
                            'url': sub_url,
                            'title': sub.get('title', ''),
                            'digest': sub.get('digest', ''),
                            'publish_time': comm_msg.get('datetime', 0),
                        })
        log(f'[信息] 本次获取到 {len(articles)} 篇文章')
        return articles

    def download_articles(
        self,
        article_infos: list,
        save_dir: str,
        export_formats: dict,
        download_images: bool = True,
        add_date_prefix: bool = False,
        log_fn=None,
        progress_fn=None,
    ):
        """
        批量下载文章
        article_infos: [{'url': ..., 'title': ...}, ...]
        export_formats: {'html': True, 'word': True, 'pdf': False, 'md': True, 'mhtml': False}
        """
        from exporters import ArticleExporter

        def log(msg):
            if log_fn:
                log_fn(msg)

        exporter = ArticleExporter()
        total = len(article_infos)

        for idx, info in enumerate(article_infos, 1):
            if self.is_stopped():
                log('[停止] 用户已中断下载')
                break

            url = info.get('url', '')
            if not url:
                continue

            log(f'\n[{idx}/{total}] 开始下载: {info.get("title", url[:40])}')

            try:
                article = self.article_downloader.download(url, log_fn)

                # 决定保存文件夹名
                folder_name = ''
                if add_date_prefix and article.publish_time:
                    date_str = article.publish_time[:10].replace('-', '')
                    folder_name = f'{date_str}_'
                folder_name += sanitize_filename(article.title or url_to_filename(url))
                article_dir = os.path.join(save_dir, folder_name)
                make_dir(article_dir)

                # 下载图片
                img_map = {}
                if download_images and article.images:
                    log(f'  [图片] 共 {len(article.images)} 张，开始下载...')
                    img_dl = ImageDownloader(self.session)
                    img_map = img_dl.download_all(article, article_dir, log_fn)

                # 导出各格式
                exporter.export(article, article_dir, export_formats, img_map, log_fn)

                if progress_fn:
                    progress_fn(idx, total)

            except Exception as e:
                log(f'[错误] 下载失败: {e}')

            # 等待间隔
            if idx < total and not self.is_stopped():
                log(f'  [等待] {self.wait_sec} 秒后继续...')
                time.sleep(self.wait_sec)

        log(f'\n[完成] 全部 {total} 篇文章处理完毕，保存至: {save_dir}')

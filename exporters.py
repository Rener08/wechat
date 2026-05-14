"""
多格式导出模块
支持: HTML / WORD / PDF / Markdown / MHTML
"""

import os
import re
import base64
import time
from datetime import datetime


# ─── 主导出器 ─────────────────────────────────────
class ArticleExporter:

    def export(
        self,
        article,
        save_dir: str,
        formats: dict,
        img_map: dict = None,
        log_fn=None,
    ):
        """
        根据 formats 字典导出文章
        formats = {'html': True, 'word': True, 'pdf': False, 'md': True, 'mhtml': False}
        img_map = {原始URL: 本地路径}
        """
        def log(msg):
            if log_fn:
                log_fn(msg)

        img_map = img_map or {}
        base_name = _safe_name(article.title) or 'article'

        if formats.get('html'):
            try:
                path = HTMLExporter().export(article, save_dir, base_name, img_map)
                log(f'  [HTML] 已保存: {os.path.basename(path)}')
            except Exception as e:
                log(f'  [HTML] 导出失败: {e}')

        if formats.get('md'):
            try:
                path = MarkdownExporter().export(article, save_dir, base_name, img_map)
                log(f'  [MD]   已保存: {os.path.basename(path)}')
            except Exception as e:
                log(f'  [MD]   导出失败: {e}')

        if formats.get('word'):
            try:
                path = WordExporter().export(article, save_dir, base_name, img_map)
                log(f'  [WORD] 已保存: {os.path.basename(path)}')
            except Exception as e:
                log(f'  [WORD] 导出失败: {e}')

        if formats.get('pdf'):
            try:
                path = PDFExporter().export(article, save_dir, base_name, img_map)
                log(f'  [PDF]  已保存: {os.path.basename(path)}')
            except Exception as e:
                log(f'  [PDF]  导出失败: {e}')

        if formats.get('mhtml'):
            try:
                path = MHTMLExporter().export(article, save_dir, base_name, img_map)
                log(f'  [MHTML] 已保存: {os.path.basename(path)}')
            except Exception as e:
                log(f'  [MHTML] 导出失败: {e}')


# ─── HTML ─────────────────────────────────────────
class HTMLExporter:
    TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  body {{ max-width: 800px; margin: 0 auto; padding: 20px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; line-height: 1.8; color: #333; }}
  .article-header {{ border-bottom: 2px solid #07C160; padding-bottom: 16px; margin-bottom: 24px; }}
  h1.title {{ font-size: 1.8em; font-weight: bold; margin-bottom: 12px; color: #000; }}
  .meta {{ font-size: 0.9em; color: #888; }}
  .meta span {{ margin-right: 16px; }}
  .content img {{ max-width: 100%; height: auto; display: block; margin: 12px auto; border-radius: 4px; }}
  .content p {{ margin: 0.8em 0; }}
  blockquote {{ border-left: 4px solid #07C160; margin: 12px 0; padding: 8px 16px; background: #f6f6f6; }}
</style>
</head>
<body>
<div class="article-header">
  <h1 class="title">{title}</h1>
  <div class="meta">
    <span>作者: {author}</span>
    <span>公众号: {account}</span>
    <span>发布时间: {publish_time}</span>
  </div>
</div>
<div class="content">
{content}
</div>
<hr>
<p style="font-size:0.8em;color:#aaa;text-align:center">原文链接: <a href="{url}">{url}</a></p>
</body>
</html>"""

    def export(self, article, save_dir: str, base_name: str, img_map: dict) -> str:
        content = _replace_img_src(article.content_html, img_map, relative=True)
        html = self.TEMPLATE.format(
            title=article.title or '无标题',
            author=article.author or '未知',
            account=article.account_name or '',
            publish_time=article.publish_time or '',
            content=content,
            url=article.url,
        )
        path = os.path.join(save_dir, f'{base_name}.html')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(html)
        return path


# ─── Markdown ─────────────────────────────────────
class MarkdownExporter:
    def export(self, article, save_dir: str, base_name: str, img_map: dict) -> str:
        try:
            import html2text
            converter = html2text.HTML2Text()
            converter.ignore_links = False
            converter.ignore_images = False
            converter.body_width = 0
            content_md = converter.handle(article.content_html)
        except ImportError:
            content_md = _html_to_simple_md(article.content_html)

        # 替换图片路径
        for orig_url, local_path in img_map.items():
            rel_path = os.path.relpath(local_path, save_dir).replace('\\', '/')
            content_md = content_md.replace(orig_url, rel_path)

        lines = [
            f'# {article.title}',
            '',
            f'**作者**: {article.author}  ',
            f'**公众号**: {article.account_name}  ',
            f'**发布时间**: {article.publish_time}  ',
            f'**原文链接**: [{article.url}]({article.url})',
            '',
            '---',
            '',
            content_md,
        ]
        path = os.path.join(save_dir, f'{base_name}.md')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        return path


# ─── WORD ─────────────────────────────────────────
class WordExporter:
    def export(self, article, save_dir: str, base_name: str, img_map: dict) -> str:
        try:
            from docx import Document
            from docx.shared import Pt, RGBColor, Inches
            from docx.enum.text import WD_ALIGN_PARAGRAPH
        except ImportError:
            raise ImportError('请安装 python-docx: pip install python-docx')

        doc = Document()

        # 设置标题
        title_para = doc.add_heading(article.title or '无标题', level=1)
        title_para.alignment = WD_ALIGN_PARAGRAPH.LEFT

        # 元信息
        meta_para = doc.add_paragraph()
        meta_para.add_run(f'作者: {article.author}   ').bold = False
        meta_para.add_run(f'公众号: {article.account_name}   ')
        meta_para.add_run(f'发布时间: {article.publish_time}')
        meta_para.style = doc.styles['Normal']

        doc.add_paragraph()  # 空行

        # 正文：按段落解析
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(article.content_html, 'lxml')

        for elem in soup.find_all(['p', 'h2', 'h3', 'h4', 'blockquote', 'img', 'section']):
            tag = elem.name
            text = elem.get_text(strip=True)

            if tag in ('h2', 'h3', 'h4'):
                level = int(tag[1])
                if text:
                    doc.add_heading(text, level=level)

            elif tag == 'blockquote':
                if text:
                    para = doc.add_paragraph(text, style='Quote')

            elif tag == 'img':
                src = elem.get('data-src') or elem.get('src') or ''
                local = img_map.get(src)
                if local and os.path.exists(local):
                    try:
                        doc.add_picture(local, width=Inches(5.5))
                    except Exception:
                        pass

            elif tag in ('p', 'section'):
                # 检查是否含图片
                for img in elem.find_all('img'):
                    src = img.get('data-src') or img.get('src') or ''
                    local = img_map.get(src)
                    if local and os.path.exists(local):
                        try:
                            doc.add_picture(local, width=Inches(5.5))
                        except Exception:
                            pass
                if text:
                    doc.add_paragraph(text)

        # 原文链接
        doc.add_paragraph()
        link_para = doc.add_paragraph(f'原文链接: {article.url}')
        link_para.runs[0].font.size = Pt(9)
        link_para.runs[0].font.color.rgb = RGBColor(0xAA, 0xAA, 0xAA)

        path = os.path.join(save_dir, f'{base_name}.docx')
        doc.save(path)
        return path


# ─── PDF ──────────────────────────────────────────
class PDFExporter:
    """
    优先使用 weasyprint，若没有则降级为纯文字 PDF（reportlab）
    """
    def export(self, article, save_dir: str, base_name: str, img_map: dict) -> str:
        # 先生成 HTML 内容（带内嵌图片 base64）
        html_content = self._build_html(article, img_map, save_dir)
        path = os.path.join(save_dir, f'{base_name}.pdf')

        # 方案1: weasyprint
        try:
            from weasyprint import HTML as WP_HTML
            WP_HTML(string=html_content, base_url=save_dir).write_pdf(path)
            return path
        except ImportError:
            pass

        # 方案2: pdfkit (需要 wkhtmltopdf)
        try:
            import pdfkit
            pdfkit.from_string(html_content, path)
            return path
        except Exception:
            pass

        # 方案3: reportlab 纯文字版
        self._export_reportlab(article, path)
        return path

    def _build_html(self, article, img_map, save_dir):
        from exporters import HTMLExporter
        content = _replace_img_src(article.content_html, img_map, relative=True)
        # 将本地图片转为 base64 以便 PDF 渲染
        def embed_img(match):
            src = match.group(1)
            if not src.startswith('http') and os.path.exists(os.path.join(save_dir, src)):
                try:
                    with open(os.path.join(save_dir, src), 'rb') as f:
                        data = base64.b64encode(f.read()).decode()
                    return f'src="data:image/jpeg;base64,{data}"'
                except Exception:
                    pass
            return match.group(0)
        content = re.sub(r'src="([^"]+)"', embed_img, content)
        return HTMLExporter.TEMPLATE.format(
            title=article.title or '无标题',
            author=article.author or '',
            account=article.account_name or '',
            publish_time=article.publish_time or '',
            content=content,
            url=article.url,
        )

    def _export_reportlab(self, article, path: str):
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import cm
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
        except ImportError:
            raise ImportError('请安装 reportlab: pip install reportlab')

        doc_pdf = SimpleDocTemplate(path, pagesize=A4,
                                    leftMargin=2*cm, rightMargin=2*cm,
                                    topMargin=2*cm, bottomMargin=2*cm)
        styles = getSampleStyleSheet()
        story = [
            Paragraph(f'<b>{article.title}</b>', styles['Heading1']),
            Spacer(1, 0.3*cm),
            Paragraph(f'作者: {article.author} | {article.publish_time}', styles['Normal']),
            Spacer(1, 0.5*cm),
        ]
        for line in article.content_text.split('\n'):
            line = line.strip()
            if line:
                story.append(Paragraph(line, styles['Normal']))
                story.append(Spacer(1, 0.2*cm))
        doc_pdf.build(story)


# ─── MHTML ────────────────────────────────────────
class MHTMLExporter:
    """将文章及资源打包为 .mhtml 格式（可在浏览器直接打开）"""

    def export(self, article, save_dir: str, base_name: str, img_map: dict) -> str:
        import email.mime.multipart as mp
        import email.mime.text as mt
        import email.mime.image as mi
        import mimetypes

        msg = mp.MIMEMultipart('related', type='text/html')
        msg['Subject'] = article.title
        msg['Date'] = article.publish_time
        msg['Snapshot-Content-Location'] = article.url

        # HTML 主体
        html_exporter = HTMLExporter()
        content = _replace_img_src(article.content_html, img_map, relative=False, cid=True)
        html_body = HTMLExporter.TEMPLATE.format(
            title=article.title or '',
            author=article.author or '',
            account=article.account_name or '',
            publish_time=article.publish_time or '',
            content=content,
            url=article.url,
        )
        html_part = mt.MIMEText(html_body, 'html', 'utf-8')
        html_part['Content-Location'] = article.url
        msg.attach(html_part)

        # 附加图片
        for orig_url, local_path in img_map.items():
            if not os.path.exists(local_path):
                continue
            mime_type, _ = mimetypes.guess_type(local_path)
            if not mime_type:
                mime_type = 'image/jpeg'
            main_type, sub_type = mime_type.split('/', 1)
            with open(local_path, 'rb') as f:
                img_data = f.read()
            img_part = mi.MIMEImage(img_data, _subtype=sub_type)
            cid = f'img_{abs(hash(orig_url)) % 10**8}'
            img_part['Content-ID'] = f'<{cid}>'
            img_part['Content-Location'] = orig_url
            msg.attach(img_part)

        path = os.path.join(save_dir, f'{base_name}.mhtml')
        with open(path, 'wb') as f:
            f.write(msg.as_bytes())
        return path


# ─── 工具函数 ──────────────────────────────────────
def _safe_name(name: str, max_len: int = 60) -> str:
    if not name:
        return 'article'
    name = re.sub(r'[\\/:*?"<>|]', '_', name).strip('. ')
    return name[:max_len]


def _replace_img_src(
    html: str,
    img_map: dict,
    relative: bool = True,
    base_dir: str = '',
    cid: bool = False,
) -> str:
    """将 HTML 中的图片 src 替换为本地路径或 cid:"""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, 'lxml')
    for img in soup.find_all('img'):
        orig = img.get('data-src') or img.get('src') or ''
        local = img_map.get(orig)
        if local:
            if cid:
                cid_val = f'img_{abs(hash(orig)) % 10**8}'
                img['src'] = f'cid:{cid_val}'
            elif relative and base_dir:
                img['src'] = os.path.relpath(local, base_dir).replace('\\', '/')
            else:
                img['src'] = local
            if 'data-src' in img.attrs:
                del img['data-src']
    return str(soup)


def _html_to_simple_md(html: str) -> str:
    """简单 HTML → Markdown 转换（不依赖 html2text）"""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, 'lxml')
    lines = []
    for elem in soup.find_all(['p', 'h2', 'h3', 'img', 'blockquote']):
        tag = elem.name
        text = elem.get_text(strip=True)
        if tag == 'h2':
            lines.append(f'## {text}')
        elif tag == 'h3':
            lines.append(f'### {text}')
        elif tag == 'blockquote':
            lines.append(f'> {text}')
        elif tag == 'img':
            src = elem.get('data-src') or elem.get('src') or ''
            lines.append(f'![]({src})')
        elif text:
            lines.append(text)
        lines.append('')
    return '\n'.join(lines)

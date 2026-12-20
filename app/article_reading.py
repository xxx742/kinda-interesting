"""Deterministic RSS reading projection. Raw titles, spans and hashes stay canonical."""
import html
from difflib import SequenceMatcher
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs


def safe_link(value):
    value = html.unescape(value or '').strip()
    try:
        u = urlsplit(value)
        if u.scheme not in ('https', 'http') or not u.hostname or u.username or u.password or any(ord(c) < 32 for c in value):
            return None
        if u.hostname == 'mp.weixin.qq.com' and u.path == '/s':
            q = parse_qs(u.query)
            if not all(q.get(k) for k in ('__biz', 'mid', 'idx', 'sn')):
                return None
        return value
    except ValueError:
        return None


class Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []; self.links = []; self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'): self.skip += 1
        if tag in ('p', 'div', 'section', 'br', 'h1', 'h2', 'h3'): self.parts.append('\n\n')
        if tag == 'a' and not self.skip:
            url = safe_link(dict(attrs).get('href'))
            if url and url not in self.links: self.links.append(url)
    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.skip: self.skip -= 1
        if tag in ('p', 'div', 'section'): self.parts.append('\n\n')
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)


def clean(value):
    """Bounded second-layer decoding of provider-escaped markup; never execute HTML."""
    links = []
    for _ in range(3):
        value = html.unescape(value or '')
        if not re.search(r'<\s*/?\s*(?:a|p|div|section|br|img|script|style)\b', value, re.I): break
        parser = Text(); parser.feed(value); parser.close()
        value = ''.join(parser.parts)
        links.extend(parser.links)
    # HTMLParser drops a truncated opening tag at EOF; strip residual fragments too.
    value = re.sub(r'<(?:a|img)\b[^>]*$', '', value, flags=re.I)
    value = re.sub(r'\n[ \t]*\n+', '\n\n', value).strip()
    return value, list(dict.fromkeys(links))


def compact(value):
    return re.sub(r'[\s…]+', '', value).casefold()


def recover(title, text, source_name):
    """Detect body echoes using content agreement/paragraph structure, not length alone."""
    original_title = title
    title, _ = clean(title)
    title = re.sub(r'^\[' + re.escape(source_name) + r'\]\s*', '', title)
    body, links = clean(text)
    cleaned_text = body
    body = re.sub(r'\n\n作者[:：]\s*' + re.escape(source_name) + r'\s*\n\n查看原文\s*→\s*$', '', body).strip()
    t, b = compact(title), compact(body)
    paragraphs = [p.strip() for p in body.split('\n\n') if p.strip()]
    sentences = re.findall(r'[^。！？!?]+[。！？!?]', title)
    duplicate = bool(t and b and (b.startswith(t) or t.startswith(b)) and len(t) >= max(40, len(b) * .45))
    # AGI Hunt's text-post feeds have no distinct headline. Other publishers need
    # exact multi-paragraph duplication, rather than this source-format signal.
    structural = len(paragraphs) >= 3 and len(t) > len(compact(paragraphs[0])) + 20
    no_body_echo = not b and source_name == 'AGI Hunt' and (len(sentences) >= 3 or title.count('\n\n') >= 2)
    if not duplicate and source_name == 'AGI Hunt' and structural and t[:24] == b[:24] and max(len(t),len(b)) < 6000:
        duplicate = SequenceMatcher(None,t,b,autojunk=False).ratio() >= .85
    malformed = (duplicate and (structural or len(sentences) >= 3)) or no_body_echo
    if no_body_echo:
        body = title; paragraphs = [p.strip() for p in body.split('\n\n') if p.strip()]
        if len(paragraphs) == 1: paragraphs = [s.strip() for s in re.split(r'(?<=[。！？!?])\s+', body) if s.strip()]
    display = None
    if malformed:
        first = re.split(r'(?<=[。！？!?])', body)[0].strip() if body else ''
        display = first[:72] + ('…' if len(first) > 72 else '')
        display = display or source_name + ' · 标题待核实'
    return {'version': 'rss-reading-v1', 'display_title': display or title,
            'title_kind': 'SOURCE_EXCERPT' if malformed else 'SOURCE_TITLE',
            'original_title': original_title, 'body_recovered_from_title': no_body_echo,
            'body_available': bool(body), 'paragraphs': paragraphs,
            'links': links, 'changed': malformed or cleaned_text != text or not body,
            'boundary': 'RSS 原页完整性未独立核验；摘录标题不代表原始标题。' if malformed else 'RSS 原页完整性未独立核验。'}


def project(item):
    if item.get('kind') != 'article' or item['source']['system'] not in ('WeChatRSS', 'ArticleRSS'): return
    title, text = item['title'], item['content']['text']
    if len(title) < 80 and text and not re.search(r'(?:<|&lt;)\s*a\b',text,re.I): return
    reading = recover(title,text,item['source']['name'])
    if reading['changed'] and not reading['body_recovered_from_title']:
        blocks = []
        for e in item.get('evidence',[]):
            if e.get('kind') != 'text': continue
            start,end = e['locator']['start'],e['locator']['end']
            value,_ = clean(text[start:end])
            if value and value not in ('作者: '+item['source']['name'],'查看原文 →'):
                blocks.append({'id':e['id'],'text':value})
        reading['blocks'] = blocks
    item['_article_reading'] = reading

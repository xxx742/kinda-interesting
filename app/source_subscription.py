"""Read-only public discovery. The caller saves a verified row separately."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from html.parser import HTMLParser
import re
import ssl
from threading import BoundedSemaphore
from time import monotonic
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit
from xml.etree.ElementTree import ParseError, fromstring as xml_fromstring

from reader_settings import safe_url, validate_channel
from podcast_processing import MAX_PAGE_BYTES, ProcessingError, _request
from publisher_sync import SourceRefused, apple_feed_identity, apple_lookup, parse_channel

CHECK_SECONDS = 10
TIMEOUT = '检查超时。对方网站响应太慢，请稍后再试，或换一个订阅地址。'
CERTIFICATE = '对方网站的安全证书有问题（如已过期），暂时无法读取。'
NO_FEED = '这个网站没有公开 RSS。'
NOT_FEED = '这个地址返回的是网页，无法读取为 RSS。'
APPLE_HOST = 'podcasts.apple.com'
XYZ_HOSTS = {'xiaoyuzhoufm.com', 'www.xiaoyuzhoufm.com'}
FEED_TYPES = {'application/rss+xml', 'application/atom+xml'}
CHECKS = ThreadPoolExecutor(max_workers=8, thread_name_prefix='source-check')
SLOTS = BoundedSemaphore(8)


def bounded(payload):
    # Leave room to deliver the response within the 10-second UI budget.
    deadline = monotonic() + CHECK_SECONDS * 0.95
    if not SLOTS.acquire(blocking=False):
        raise ValueError('正在检查的来源较多，请稍后再试。')
    future = CHECKS.submit(check, payload, deadline)
    future.add_done_callback(lambda _: SLOTS.release())
    try:
        return future.result(timeout=max(0, deadline - monotonic()))
    except FutureTimeout as ex:
        raise ValueError(TIMEOUT) from ex


def public_feed(url):
    try:
        return safe_url(url)
    except ValueError as ex:
        if '/episode/' in str(url):
            raise ValueError('单集链接无法用于订阅。请粘贴节目主页或订阅地址。') from ex
        raise ValueError('请使用公开的 HTTPS 订阅地址，且地址中不能带口令或查询参数。') from ex


def human_error(ex):
    if isinstance(ex, TimeoutError):
        return TIMEOUT
    if isinstance(ex, ssl.SSLCertVerificationError):
        return CERTIFICATE
    if isinstance(ex, SourceRefused):
        return NOT_FEED
    if isinstance(ex, (ParseError, ValueError)):
        return '这个地址没有返回可读取的 RSS。'
    status = re.match(r'HTTP (\d{3})\b', str(ex))
    if status:
        code = int(status[1])
        if code in (401, 403):
            return '这个地址需要登录或访问权限，无法公开读取。'
        if code in (404, 410):
            return '找不到这个地址，可能已迁移或关闭。'
    if 'DNS resolution failed' in str(ex):
        return '找不到这个网站，请检查地址。'
    return '暂时无法读取这个地址，请稍后再试。'


def fetch(url, deadline, hosts=None):
    return _request(url, limit=MAX_PAGE_BYTES, deadline=deadline, allow_hosts=hosts,
                    redact_error_body=True)


def directory(params, deadline, endpoint='lookup'):
    try:
        records = apple_lookup(params, endpoint=endpoint, deadline=deadline)
    except (ProcessingError, OSError, ValueError) as ex:
        if isinstance(ex, TimeoutError):
            raise
        raise ValueError('暂时无法读取 Apple 播客目录，请稍后再试。') from ex
    found = []
    feeds = set()
    for row in records:
        if not isinstance(row, dict) or row.get('kind') != 'podcast':
            continue
        name = row.get('collectionName') or row.get('trackName')
        collection_id = row.get('collectionId') or row.get('trackId')
        if (not isinstance(name, str) or not name.strip() or type(collection_id) is not int
                or not isinstance(row.get('feedUrl'), str)):
            continue
        if endpoint == 'lookup' and str(collection_id) != str(params.get('id')):
            continue
        try:
            url = public_feed(apple_feed_identity(row.get('feedUrl') or ''))
        except ValueError:
            continue
        key = url.rstrip('/')
        if key in feeds:
            continue
        feeds.add(key)
        cover = row.get('artworkUrl100')
        artwork = ''
        if isinstance(cover, str):
            try:
                link = urlsplit(cover)
                if link.hostname and link.hostname.endswith('.mzstatic.com'):
                    artwork = public_feed(cover)
            except ValueError:
                pass
        artist = row.get('artistName')
        found.append({'name': name.strip()[:160], 'url': url, 'apple_collection_id': collection_id,
                      'artist': artist[:160] if isinstance(artist, str) else '', 'cover': artwork})
        if len(found) == 8:
            break
    return found


def search(term, deadline):
    return directory({'media': 'podcast', 'term': term, 'limit': 16, 'country': 'CN'},
                     deadline, endpoint='search')


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.alternates = []
        self.show_name = ''
        self.title = ''
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        attrs = {key: value or '' for key, value in attrs}
        if tag == 'title':
            self.in_title = True
        if tag == 'meta' and attrs.get('property') == 'og:title':
            self.show_name = attrs.get('content', '').strip()
        if (tag == 'link' and 'alternate' in attrs.get('rel', '').lower().split()
                and attrs.get('type', '').split(';')[0].strip().lower() in FEED_TYPES
                and attrs.get('href') and len(self.alternates) < 8):
            self.alternates.append(attrs['href'])

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def matches(candidates, message):
    return {'status': 'CANDIDATES', 'candidates': candidates, 'message': message}


AUDIO_EXTS = ('.mp3', '.m4a', '.wav', '.ogg', '.opus', '.aac', '.flac')


def _is_audio_enclosure(url, media_type):
    mt = (media_type or '').split(';', 1)[0].strip().lower()
    if mt.startswith('audio/'):
        return True
    if not mt and url:
        return urlsplit(url).path.lower().endswith(AUDIO_EXTS)
    return False


def has_audio_enclosure(raw):
    """A podcast feed: most entries carry audio (12-19). A newsletter with an occasional voiceover (Noahpinion: 1 of 20) stays an article feed."""
    try:
        root = xml_fromstring(raw)
    except ParseError:
        return False
    atom = '{http://www.w3.org/2005/Atom}'
    mrss = '{http://search.yahoo.com/mrss/}'
    if root.tag == atom + 'feed':
        entries = root.findall(atom + 'entry')
        audio = sum(any(link.get('rel') == 'enclosure' and _is_audio_enclosure(link.get('href'), link.get('type'))
                        for link in entry.findall(atom + 'link')) for entry in entries)
    else:
        ch = root.find('channel')
        if ch is None:
            return False
        entries = ch.findall('item')
        audio = sum(any(_is_audio_enclosure(enc.get('url'), enc.get('type')) for enc in item.findall('enclosure'))
                    or any(enc.get('medium') == 'audio' or _is_audio_enclosure(enc.get('url'), enc.get('type'))
                           for enc in item.findall(mrss + 'content')) for item in entries)
    return bool(entries) and audio * 2 > len(entries)


def validated(url, channel, name='', raw=None):
    name = (name or channel.findtext('title') or '').strip()[:160]
    if not name:
        raise ValueError('订阅地址缺少来源名称。')
    if raw is not None and not has_audio_enclosure(raw):
        return {'status': 'VALID', 'source': {'kind': 'rss', 'url': url, 'name': name}}
    row = {'kind': 'podcast', 'url': url, 'name': name}
    info = validate_channel(row, channel)
    if info.get('podcast_id'):
        row['podcast_id'] = info['podcast_id']
    return {'status': 'VALID', 'source': row}


def website(url, page, deadline):
    base = urlsplit(url)
    home = urlunsplit((base.scheme, base.netloc, '', '', ''))
    paths = [urljoin(url, href) for href in page.alternates]
    common = [home + path for path in ('/feed', '/rss', '/rss.xml', '/feed.xml', '/atom.xml')]
    found, seen = [], set()
    for group in (paths, common):
        for candidate in group:
            if candidate.rstrip('/') in seen or candidate.rstrip('/') == url.rstrip('/'):
                continue
            seen.add(candidate.rstrip('/'))
            try:
                public_feed(candidate)
                channel = parse_channel(fetch(candidate, deadline)[2])
            except (ProcessingError, OSError, ParseError, ValueError) as ex:
                if isinstance(ex, TimeoutError):
                    if found:
                        break
                    raise
                continue
            found.append({'name': (channel.findtext('title') or candidate).strip()[:160], 'url': candidate})
            if len(found) == 8:
                break
        if found:
            return matches(found, '请选择要订阅的来源。')
    raise ValueError(NO_FEED)


def check(payload, deadline):
    try:
        return _check(payload, deadline)
    except (ProcessingError, OSError, ParseError) as ex:
        raise ValueError(human_error(ex)) from ex


def _check(payload, deadline):
    mode = payload.get('mode')
    value = payload.get('value', '')
    name = payload.get('name', '')
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 2048:
        raise ValueError('请填写节目名或订阅链接。')
    if not isinstance(name, str) or len(name) > 160:
        raise ValueError('来源名称最多 160 字。')
    value, name = value.strip(), name.strip()
    if mode == 'search':
        rows = search(value[:160], deadline)
        return matches(rows, '' if rows else '没有找到节目。可以换个关键词或粘贴节目链接。')
    if mode == 'inspect':
        url = urlsplit(value)
        if url.hostname in XYZ_HOSTS | {APPLE_HOST}:
            clean = urlunsplit((url.scheme, url.netloc, url.path, '', ''))
            public_feed(clean)
            if url.hostname == APPLE_HOST:
                if 'i' in parse_qs(url.query, keep_blank_values=True):
                    raise ValueError('请粘贴节目主页；单集链接无法用于订阅。')
                match = re.search(r'/id([0-9]{1,15})/?$', url.path)
                if not match:
                    raise ValueError('请粘贴完整的 Apple 播客节目链接。')
                storefront = url.path.split('/')[1]
                country = storefront.upper() if re.fullmatch(r'[a-zA-Z]{2}', storefront) else 'CN'
                rows = directory({'id': match[1], 'media': 'podcast', 'country': country}, deadline)
                return matches(rows, '请选择要订阅的节目。' if rows else '没有找到这档节目或其订阅地址。')
            if not re.fullmatch(r'/podcast/[0-9a-f]{24}/?', url.path):
                raise ValueError('请粘贴小宇宙的节目主页。')
            page = PageLinks()
            page.feed(fetch(clean, deadline, XYZ_HOSTS)[2].decode('utf-8', 'replace'))
            title = re.split(r'\s*[|｜]\s*', page.show_name or page.title, maxsplit=1)[0].strip()
            if not title:
                raise ValueError('无法从小宇宙页面读到节目名称。可直接按节目名搜索。')
            rows = search(title[:160], deadline)
            return matches(rows, '请确认 Apple 播客目录中的节目。' if rows else 'Apple 播客目录没有找到这档节目。')
    url = public_feed(value)
    apple_id = payload.get('apple_collection_id')
    if mode == 'apple':
        if type(apple_id) is not int or not 0 < apple_id < 10**16:
            raise ValueError('请先从节目列表选择一档播客。')
        rows = directory({'id': apple_id, 'media': 'podcast', 'country': 'CN'}, deadline)
        match = next((r for r in rows if r['apple_collection_id'] == apple_id
                      and r['url'].rstrip('/') == url.rstrip('/')), None)
        if not match:
            raise ValueError('无法确认 Apple 播客目录和订阅地址对应同一档节目。')
        return {'status': 'VALID', 'source': {'kind': 'podcast', 'name': name or match['name'],
                                              'url': url, 'apple_collection_id': apple_id}}
    if mode not in ('inspect', 'feed'):
        raise ValueError('请选择搜索或检查链接。')
    from_apple = mode == 'feed' and type(apple_id) is int
    feed_deadline = min(deadline, monotonic() + 8) if from_apple else deadline
    try:
        _, headers, raw, final = fetch(url, feed_deadline)
        channel = parse_channel(raw)
    except (ProcessingError, OSError, ParseError, ValueError) as ex:
        if isinstance(ex, TimeoutError) and not from_apple:
            raise
        if mode == 'inspect' and (isinstance(ex, SourceRefused) or
                                  isinstance(ex, ParseError) and 'html' in headers.get('content-type', '')):
            page = PageLinks()
            page.feed(raw.decode('utf-8', 'replace'))
            return website(final, page, deadline)
        message = '节目订阅地址响应太慢，暂时无法读取。' if isinstance(ex, TimeoutError) else human_error(ex)
        if mode == 'feed' and (type(apple_id) is int or name):
            if message == NOT_FEED:
                message = '这档节目公布的订阅地址读不出节目列表。'
            candidates = ([{'name': name, 'url': url, 'apple_collection_id': apple_id}] if from_apple
                          else [r for r in search(name, deadline) if r['url'].rstrip('/') == url.rstrip('/')])
            if candidates:
                return {'status': 'APPLE_AVAILABLE', 'message': message, 'candidates': candidates}
        raise ValueError(message) from ex
    return validated(url, channel, name, raw=raw)

"""Article RSS / Atom incremental importer. ContentItem v1, no model calls."""
from __future__ import annotations

import datetime as dt
import email.utils
import html as html_lib
from html.parser import HTMLParser
import ipaddress
import json
from pathlib import Path
import re
from time import monotonic
from urllib.parse import urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

from paths import PODCAST_ROOT, WECHAT_ROOT
import sys

if str(WECHAT_ROOT) not in sys.path:
    sys.path.insert(0, str(WECHAT_ROOT))
if str(PODCAST_ROOT) not in sys.path:
    sys.path.insert(0, str(PODCAST_ROOT))

from podcast_processing import MAX_PAGE_BYTES, ProcessingError, _request
from reader_settings import safe_url
from wechat_acquisition import (
    AcquisitionError,
    atomic_bytes,
    atomic_json,
    ensure_private_directory,
    now_iso,
    sha256,
    slug,
)
from wechatrss_sync import load_reader, plain
import threading
import user_imports

_LEDGER_LOCK = threading.Lock()

MAX_ARTICLE_BYTES = 3 * 1024 * 1024
ARTICLE_TIMEOUT_SECONDS = 10
MAX_AGE_DAYS = 14
MAX_ITEMS_PER_SOURCE = 10
ATOM_NS = "{http://www.w3.org/2005/Atom}"


def _child(node, *names):
    for child in node:
        if child.tag.rsplit("}", 1)[-1].lower() in names:
            return "".join(child.itertext()).strip()
    return ""


def _atom_link(entry, base_url=""):
    fallback = ""
    for link in entry.findall(ATOM_NS + "link"):
        href = (link.get("href") or "").strip()
        if not href:
            continue
        rel = (link.get("rel") or "alternate").strip().lower()
        if rel == "alternate":
            return urljoin(base_url, href) if base_url else href
        if not fallback:
            fallback = urljoin(base_url, href) if base_url else href
    return fallback


def parse_published(raw_date: str) -> dt.datetime | None:
    if not raw_date or not raw_date.strip():
        return None
    text = raw_date.strip()
    try:
        parsed = email.utils.parsedate_to_datetime(text)
        if parsed.tzinfo is not None:
            return parsed.astimezone(dt.timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    try:
        iso = text.replace("Z", "+00:00")
        parsed = dt.datetime.fromisoformat(iso)
        if parsed.tzinfo is not None:
            return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        pass
    return None


_TINY_DIM = re.compile(r"^\s*(0+(?:\.0+)?|1(?:\.0+)?)\s*(?:px)?\s*$", re.I)
_TINY_STYLE = re.compile(r"(?:^|;)\s*(?:width|height)\s*:\s*(0+(?:\.0+)?|1(?:\.0+)?)\s*(?:px)?\s*(?:;|$)", re.I)
_NUM_DIM = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:px)?\s*$", re.I)
_EXT_MIME = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp", "gif": "gif"}


def safe_rss_image_url(value: str, base_url: str = "") -> str | None:
    """Validate an HTTPS image URL on port 443 with no credentials and no private/local host."""
    try:
        raw = html_lib.unescape(value or "").strip()
        if not raw or any(ord(c) < 32 for c in raw):
            return None
        resolved = urljoin(base_url, raw) if base_url else raw
        if len(resolved) > 2048 or any(c.isspace() or ord(c) < 32 for c in resolved):
            return None
        u = urlsplit(resolved)
        port = u.port
        if u.scheme != "https" or not u.hostname or u.username or u.password or port not in (None, 443):
            return None
        host = u.hostname.lower().rstrip(".")
        if host == "localhost" or "." not in host or host.endswith((".local", ".localhost", ".internal")):
            return None
        try:
            ipaddress.ip_address(host)
            return None  # Reject IP literals (consistent with _resolve_public)
        except ValueError:
            if re.fullmatch(r"[0-9.:]+", host):
                return None
        return urlunsplit((u.scheme, u.netloc, u.path, u.query, ""))
    except ValueError:
        return None


def _is_tracking_pixel(attrs_dict: dict[str, str]) -> bool:
    for key in ("width", "height"):
        val = attrs_dict.get(key)
        if val is not None and _TINY_DIM.match(val):
            return True
    style = attrs_dict.get("style")
    if style and _TINY_STYLE.search(style):
        return True
    return False


def _image_record(attrs_dict: dict[str, str], base_url: str, raw_offset: int) -> dict | None:
    if _is_tracking_pixel(attrs_dict):
        return None
    url = None
    for key in ("data-src", "data-original", "data-lazy-src", "src"):
        url = safe_rss_image_url(attrs_dict.get(key, ""), base_url)
        if url:
            break
    if not url and attrs_dict.get("srcset"):
        for part in attrs_dict["srcset"].split(","):
            token = part.strip().split()[0] if part.strip() else ""
            url = safe_rss_image_url(token, base_url)
            if url:
                break
    if not url:
        return None
    media_type = (attrs_dict.get("data-type") or "").strip().lower()
    if not media_type:
        suffix = urlsplit(url).path.rsplit(".", 1)[-1].lower() if "." in urlsplit(url).path else ""
        media_type = _EXT_MIME.get(suffix, "")
    ratio = 0.0
    raw_ratio = (attrs_dict.get("data-ratio") or "").strip()
    if raw_ratio and re.fullmatch(r"[0-9.]+", raw_ratio):
        ratio = float(raw_ratio)
    else:
        wm = _NUM_DIM.match(attrs_dict.get("width", ""))
        hm = _NUM_DIM.match(attrs_dict.get("height", ""))
        if wm and hm:
            w, h = float(wm.group(1)), float(hm.group(1))
            if w > 1 and h > 1:
                ratio = round(h / w, 4)
    return {
        "url": url,
        "alt": (attrs_dict.get("alt") or "")[:120],
        "media_type": media_type,
        "ratio": ratio,
        "raw_offset": raw_offset,
    }


def _meta_og_image(attrs_dict: dict[str, str], base_url: str) -> str | None:
    prop = (attrs_dict.get("property") or attrs_dict.get("name") or "").strip().lower()
    if prop not in ("og:image", "og:image:url", "og:image:secure_url"):
        return None
    if _is_tracking_pixel(attrs_dict):
        return None
    return safe_rss_image_url(attrs_dict.get("content", ""), base_url)


class ArticleExtractor(HTMLParser):
    """Extract main article text and inline/og images from HTML: prefer <article>/<main>, else <p>-densest block."""

    NOISE_TAGS = frozenset({"div", "section", "ol", "ul", "aside", "footer"})
    VOID_TAGS = frozenset({"br", "img", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed", "param", "track"})
    SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "nav", "footer", "aside", "template"})
    BLOCK_TAGS = frozenset({"p", "div", "section", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre"})
    CONTAINER_TAGS = frozenset({"div", "section", "td", "body"})

    def __init__(self, base_url: str = ""):
        super().__init__()
        self.base_url = base_url
        self.skip_depth = 0
        self.skip_tag = None
        self.article_depth = 0
        self.main_depth = 0
        self.p_depth = 0
        self.article_parts: list[str] = []
        self.main_parts: list[str] = []
        self.article_images: list[dict] = []
        self.main_images: list[dict] = []
        self.og_image: str | None = None
        self._next_id = 0
        self._stack: list[int] = []
        self._blocks: dict[int, dict[str, int | list]] = {}

    NOISE = re.compile(r"(?:^|[-_\s])(?:comments?|comment-list|replies|respond|disqus)(?:$|[-_\s])", re.I)

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if self.skip_depth:
            if t == self.skip_tag:
                self.skip_depth += 1
            return
        attrs_dict = {k.lower(): (v or "") for k, v in attrs if k}
        marks = " ".join(attrs_dict.get(k, "") for k in ("id", "class"))
        if t in self.SKIP_TAGS or (t in self.NOISE_TAGS and marks and self.NOISE.search(marks)):
            # skip until the matching end tag of this element name (unclosed <p>/<li> inside cannot unbalance it)
            self.skip_tag = t
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if t == "meta" and not self.og_image:
            self.og_image = _meta_og_image(attrs_dict, self.base_url)
        if t == "article":
            self.article_depth += 1
        elif t == "main":
            self.main_depth += 1
        if t in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre"):
            self.p_depth += 1
        if t in self.BLOCK_TAGS:
            if self.article_depth:
                self.article_parts.append("\n\n")
            if self.main_depth:
                self.main_parts.append("\n\n")
            for bid in self._stack:
                self._blocks[bid]["parts"].append("\n\n")
        if t in self.CONTAINER_TAGS:
            bid = self._next_id
            self._next_id += 1
            self._stack.append(bid)
            self._blocks[bid] = {"parts": [], "images": [], "p_chars": 0, "total_chars": 0}
        if t == "img":
            if self.article_depth:
                im = _image_record(attrs_dict, self.base_url, len("".join(self.article_parts)))
                if im:
                    self.article_images.append(im)
            if self.main_depth:
                im = _image_record(attrs_dict, self.base_url, len("".join(self.main_parts)))
                if im:
                    self.main_images.append(im)
            for bid in self._stack:
                im = _image_record(attrs_dict, self.base_url, len("".join(self._blocks[bid]["parts"])))
                if im:
                    self._blocks[bid]["images"].append(im)

    def handle_endtag(self, tag):
        t = tag.lower()
        if self.skip_depth:
            if t == self.skip_tag:
                self.skip_depth -= 1
            return
        if t == "article" and self.article_depth:
            self.article_depth -= 1
        elif t == "main" and self.main_depth:
            self.main_depth -= 1
        if t in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre") and self.p_depth:
            self.p_depth -= 1
        if t in self.BLOCK_TAGS:
            if self.article_depth:
                self.article_parts.append("\n\n")
            if self.main_depth:
                self.main_parts.append("\n\n")
            for bid in self._stack:
                self._blocks[bid]["parts"].append("\n\n")
        if t in self.CONTAINER_TAGS and self._stack:
            self._stack.pop()

    def handle_data(self, data):
        if self.skip_depth:
            return
        if self.article_depth:
            self.article_parts.append(data)
        if self.main_depth:
            self.main_parts.append(data)
        stripped_len = len(data.strip())
        for bid in self._stack:
            blk = self._blocks[bid]
            blk["parts"].append(data)
            blk["total_chars"] += stripped_len
            if self.p_depth:
                blk["p_chars"] += stripped_len

    @staticmethod
    def _clean_str(raw: str) -> str:
        return re.sub(r"\n[ \t]*\n+", "\n\n", raw).strip()

    @classmethod
    def _clean(cls, parts: list[str]) -> str:
        return cls._clean_str("".join(parts))

    def extract_with_media(self) -> tuple[str, str, list[dict], str | None]:
        """Return (cleaned_text, raw_joined_text, inline_images, og_image)."""
        art_raw = "".join(self.article_parts)
        art = self._clean_str(art_raw)
        if len(art) >= 100:
            return art, art_raw, self.article_images, self.og_image
        main_raw = "".join(self.main_parts)
        main = self._clean_str(main_raw)
        if len(main) >= 100:
            return main, main_raw, self.main_images, self.og_image
        if self._blocks:
            max_p = max(b["p_chars"] for b in self._blocks.values())
            if max_p > 0:
                # Prefer the deepest container retaining >= 70% of max <p> text so <body> doesn't win over a post div.
                best_bid = max(
                    (bid for bid, b in self._blocks.items() if b["p_chars"] >= max_p * 0.7),
                    key=lambda bid: (bid, self._blocks[bid]["p_chars"]),
                )
                blk_raw = "".join(self._blocks[best_bid]["parts"])
                blk_text = self._clean_str(blk_raw)
                if blk_text:
                    return blk_text, blk_raw, self._blocks[best_bid]["images"], self.og_image
        if art:
            return art, art_raw, self.article_images, self.og_image
        return main, main_raw, self.main_images, self.og_image

    def extract(self) -> str:
        return self.extract_with_media()[0]


def extract_webpage_text(raw_html: str) -> str:
    parser = ArticleExtractor()
    parser.feed(raw_html)
    parser.close()
    return parser.extract()


def _safe_article_url(url: str) -> str:
    if not isinstance(url, str) or len(url) > 2048 or any(c.isspace() for c in url):
        raise ValueError("Invalid article URL")
    u = urlsplit(url)
    port = u.port
    if u.scheme != "https" or not u.hostname or u.username or u.password or port not in (None, 443):
        raise ValueError("Article URL must be public HTTPS")
    host = u.hostname.lower().rstrip(".")
    if host == "localhost" or "." not in host or host.endswith((".local", ".localhost", ".internal")):
        raise ValueError("Private article host rejected")
    try:
        if not ipaddress.ip_address(host).is_global:
            raise ValueError("Non-global IP rejected")
    except ValueError:
        if re.fullmatch(r"[0-9.:]+", host):
            raise ValueError("IP-literal host rejected")
    return url


def fetch_article_page(url: str) -> str | None:
    try:
        _safe_article_url(url)
        _, _, raw, _ = _request(
            url,
            limit=MAX_ARTICLE_BYTES,
            deadline=monotonic() + ARTICLE_TIMEOUT_SECONDS,
            redact_error_body=True,
        )
        return (raw or b"").decode("utf-8", errors="replace")
    except (ProcessingError, ValueError, OSError, TimeoutError):
        return None


def parse_feed(raw: bytes, feed_url: str = "") -> tuple[list[dict], dict]:
    # 12-19: a bare <!DOCTYPE rss> (36氪) is dropped; any entity declaration or internal subset is still refused.
    if re.search(br"<!\s*ENTITY\b|<!\s*DOCTYPE[^>]*\[", raw.replace(b"\x00", b""), re.I):
        raise AcquisitionError("DTD/entities refused")
    raw = re.sub(br"<!\s*DOCTYPE[^>\[]*>", b"", raw, count=1, flags=re.I)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise AcquisitionError("response not valid XML") from None

    rows: list[dict] = []
    if root.tag == ATOM_NS + "feed":
        feed_title = _child(root, "title")
        for entry in root.findall(ATOM_NS + "entry"):
            url = _atom_link(entry, feed_url) or _child(entry, "id")
            guid = _child(entry, "id") or url
            title = _child(entry, "title") or "Untitled"
            author_node = entry.find(ATOM_NS + "author")
            author = _child(author_node, "name") if author_node is not None else _child(entry, "author")
            body = _child(entry, "content") or _child(entry, "summary")
            date_raw = _child(entry, "published", "updated")
            rows.append({
                "title": title,
                "url": url,
                "guid": guid,
                "author": author,
                "html": body,
                "published_dt": parse_published(date_raw),
            })
        return rows, {"feed_title": feed_title}

    ch = root.find("channel")
    if root.tag != "rss" or ch is None:
        raise AcquisitionError("response not RSS or Atom")
    feed_title = _child(ch, "title")
    for n in ch.findall("item"):
        url = _child(n, "link")
        guid = _child(n, "guid") or url
        title = _child(n, "title") or "Untitled"
        author = _child(n, "author", "creator")
        body = _child(n, "encoded", "content") or _child(n, "description", "summary")
        date_raw = _child(n, "pubdate", "date", "published", "updated")
        rows.append({
            "title": title,
            "url": url,
            "guid": guid,
            "author": author,
            "html": body,
            "published_dt": parse_published(date_raw),
        })
    return rows, {"feed_title": feed_title}


def _known_versions(root: Path) -> set[tuple[str, str]]:
    known: set[tuple[str, str]] = set()
    imports_dir = root / "imports" / "rss"
    if not imports_dir.is_dir():
        return known
    for p in imports_dir.glob("*.json"):
        try:
            x = json.loads(p.read_text(encoding="utf-8"))
            known.add((x["source"]["record_id"], x["content"]["sha256"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return known


def _export_rss_items(items: list[dict], data_root: Path) -> tuple[int, int]:
    output = ensure_private_directory(data_root, Path("imports/rss"))
    created = 0
    for item in items:
        revision_basis = dict(item)
        revision_basis["source"] = {k: v for k, v in item["source"].items() if k != "captured_at"}
        revision = sha256(json.dumps(revision_basis, ensure_ascii=False, sort_keys=True).encode())[:16]
        destination = output / f"{item['id']}--{revision}.json"
        if destination.exists():
            continue
        atomic_json(destination, item, data_root)
        created += 1
    return created, len(items) - created


def _item_for(entry: dict, source: dict, captured: str) -> dict:
    h = entry["text_sha256"]
    ev = []
    start = 0
    for i, p in enumerate(entry["text"].split("\n\n")):
        end = start + len(p)
        if p.strip():
            ev.append({"id": f"p{i:04}", "kind": "text", "content_sha256": h, "locator": {"start": start, "end": end}})
        start = end + 2
    return {
        "schema_version": "1.0",
        "id": entry["item_id"],
        "kind": "article",
        "title": entry["title"],
        "source": {
            "system": "ArticleRSS",
            "name": source["name"],
            "url": entry["url"],
            "feed_url": source["url"],
            "published_at": entry["published_at"],
            "captured_at": captured,
            "record_id": entry["identity"],
        },
        "access": {
            "status": entry["access"],
            "reason": "Preserved RSS text; original-page completeness and media not independently verified.",
        },
        "content": {"text": entry["text"], "sha256": h},
        "evidence": ev,
        "recommendation": {
            "priority": "CANNOT_ASSESS",
            "reasons": ["QUICK_INSIGHT_PENDING"],
            "evidence_ids": [],
            "method": "not analyzed; RSS ingestion only",
        },
        "processing": {
            "status": "pending",
            "is_fixture": False,
            "limitations": [
                "QUICK_INSIGHT_PENDING",
                "HTML-to-text: block newlines, script/style omitted, entities decoded; Unicode offsets bind normalized text.",
            ],
        },
    }


def fetch_feed_bytes(url: str) -> bytes:
    safe_url(url)
    _, _, raw, _ = _request(url, limit=MAX_PAGE_BYTES, deadline=monotonic() + 20, redact_error_body=True)
    return raw or b""


def sync_source(
    source: dict,
    root: Path,
    *,
    now: dt.datetime | None = None,
    feed_fetcher=None,
    page_fetcher=None,
) -> dict:
    stamp = now_iso()
    runid = stamp.replace(":", "").replace("-", "")
    out = ensure_private_directory(root, Path("rss/acquisitions") / runid)
    feed_url = source["url"]
    feed_id = sha256(feed_url.encode())[:16]
    status = {"name": source["name"], "url": feed_url, "received": 0, "new_to_local": 0, "duplicates": 0, "incomplete_items": 0}
    try:
        raw = (feed_fetcher or fetch_feed_bytes)(feed_url)
        snap = out / (slug(feed_id) + ".sanitized.xml")
        atomic_bytes(snap, raw, root)
        snap.chmod(0o600)
        status["snapshot"] = str(snap.relative_to(root))

        entries, meta = parse_feed(raw, feed_url=feed_url)
        status.update(meta)

        current_time = now or dt.datetime.now(dt.timezone.utc)
        cutoff = current_time - dt.timedelta(days=MAX_AGE_DAYS)
        future_limit = current_time + dt.timedelta(days=1)

        no_date_count = sum(1 for e in entries if e["published_dt"] is None)
        eligible = [
            e for e in entries
            if e["published_dt"] is not None and cutoff <= e["published_dt"] <= future_limit
        ]
        eligible.sort(key=lambda e: e["published_dt"], reverse=True)
        selected = eligible[:MAX_ITEMS_PER_SOURCE]

        known = _known_versions(root)
        # 12-19: the first sync of a newly added source counts as a hand import (12-07 r4 rule): its last-14-day articles are new
        # on the day of subscribing, so they can enter today's 精选 instead of only the Library. Later syncs use publication time.
        first_sync = not any(identity.startswith(f"rss:{feed_id}:") for identity, _ in known)
        status["first_sync"] = first_sync
        reader = load_reader()
        status["received"] = len(selected)
        status["no_date_skipped"] = no_date_count

        fetch_page = page_fetcher or fetch_article_page
        known_ids = {identity for identity, _ in known}
        for e in selected:
            feed_text, images, media = plain(e["html"])
            html_content = e["html"]
            text = feed_text
            entry_key = e["guid"] or e["url"] or e["title"]
            entry_hash = sha256(entry_key.encode())[:16]
            identity = f"rss:{feed_id}:{entry_hash}"
            if len(feed_text) < 1000 and identity in known_ids:
                # 12-19: a summary-only entry already imported is not fetched again; page noise (dates, counters, related links)
                # would otherwise become a new version every sync and be screened again (Token). Full-text feeds keep revisions.
                status["duplicates"] += 1
                continue
            if len(feed_text) < 1000 and e["url"]:
                page_html = fetch_page(e["url"])
                if page_html:
                    extracted = extract_webpage_text(page_html)
                    if len(extracted) > len(feed_text):
                        text = extracted
                        html_content = page_html

            item_id = f"rss-{feed_id[:12]}-{entry_hash}"
            text_sha = sha256(text.encode())
            html_sha = sha256(html_content.encode())
            version = (identity, text_sha)
            dup = version in known

            if not text:
                status["incomplete_items"] += 1
            if dup:
                status["duplicates"] += 1
            else:
                status["new_to_local"] += 1

            rawdir = ensure_private_directory(root, Path("rss/article-source") / slug(identity))
            atomic_bytes(rawdir / (html_sha + ".html"), html_content.encode(), root)
            atomic_bytes(rawdir / (text_sha + ".txt"), text.encode(), root)

            if text and not dup:
                entry_record = {
                    "identity": identity,
                    "item_id": item_id,
                    "title": e["title"],
                    "url": e["url"] or feed_url,
                    "published_at": e["published_dt"].isoformat(),
                    "text": text,
                    "text_sha256": text_sha,
                    "access": "partial",
                }
                item = _item_for(entry_record, source, stamp)
                reader.validate_item(item, root)
                _export_rss_items([item], root)
                known.add(version)
                if first_sync:
                    with _LEDGER_LOCK:
                        user_imports.record(root, "ArticleRSS:" + item_id, now=now)

        if not entries or (selected and status["incomplete_items"] == len(selected)):
            status["status"] = "INCOMPLETE_CONTENT"
        elif status["new_to_local"] > 0:
            status["status"] = "SUCCESS_WITH_NEW_ITEMS"
        else:
            status["status"] = "SUCCESS_NO_NEW_ITEMS"

        if no_date_count > 0:
            status["message"] = f"{no_date_count} 篇没有发布日期，未导入"
        elif not entries:
            status["message"] = "Feed 返回空列表；不会把传输成功当作内容完整。"
        else:
            status["message"] = ""
    except (AcquisitionError, ProcessingError, UnicodeError, ValueError, OSError, TimeoutError) as ex:
        status["status"] = "SOURCE_UNAVAILABLE"
        status["message"] = str(ex) if isinstance(ex, AcquisitionError) else type(ex).__name__
    return status

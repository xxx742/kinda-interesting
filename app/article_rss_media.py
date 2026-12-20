"""Read preserved ArticleRSS HTML only; safe remote image references, never raw HTML execution."""
from __future__ import annotations

import functools
import hashlib
from html.parser import HTMLParser
from pathlib import Path

from article_rss_sync import ArticleExtractor, _image_record, _meta_og_image
from paths import WECHAT_ROOT
from read_metrics import timed
from wechat_media import normalized

import sys

if str(WECHAT_ROOT) not in sys.path:
    sys.path.insert(0, str(WECHAT_ROOT))

from wechat_acquisition import slug


class _PlainHtmlParser(HTMLParser):
    """Matches wechatrss_sync.TextReader text normalization while collecting safe image offsets."""

    def __init__(self, base_url: str = ""):
        super().__init__()
        self.base_url = base_url
        self.out: list[str] = []
        self.images: list[dict] = []
        self.og_image: str | None = None
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        attrs_dict = {k.lower(): (v or "") for k, v in attrs if k}
        if t in ("script", "style"):
            self.skip += 1
        if t in ("p", "div", "section", "br", "h1", "h2", "h3"):
            self.out.append("\n")
        if not self.skip:
            if t == "meta" and not self.og_image:
                self.og_image = _meta_og_image(attrs_dict, self.base_url)
            if t == "img":
                im = _image_record(attrs_dict, self.base_url, len("".join(self.out)))
                if im:
                    self.images.append(im)

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in ("script", "style") and self.skip:
            self.skip -= 1
        if t in ("p", "div", "section"):
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def _dedupe_images(raw_rows: list[dict], raw_text: str, exact: bool, clean_fn) -> list[dict]:
    images: list[dict] = []
    seen: set[str] = set()
    for row in raw_rows:
        if row["url"] in seen:
            continue
        seen.add(row["url"])
        images.append({
            "url": row["url"],
            "alt": row["alt"],
            "media_type": row["media_type"],
            "ratio": row["ratio"],
            "offset": len(clean_fn(raw_text[:row["raw_offset"]])) if exact else None,
            "position_verified": exact,
        })
        if len(images) >= 40:
            break
    return images


@functools.lru_cache(maxsize=4096)
def parse_file(path: str, content_sha: str, base_url: str = "") -> tuple[list[dict], str | None]:
    p = Path(path)
    if p.is_symlink():
        return [], None
    html_text = p.read_text(encoding="utf-8", errors="replace")

    ext = ArticleExtractor(base_url=base_url)
    ext.feed(html_text)
    ext.close()
    ext_text, ext_raw, ext_rows, ext_og = ext.extract_with_media()
    if hashlib.sha256(ext_text.encode()).hexdigest() == content_sha:
        return _dedupe_images(ext_rows, ext_raw, True, ArticleExtractor._clean_str), ext_og

    plain_parser = _PlainHtmlParser(base_url=base_url)
    plain_parser.feed(html_text)
    plain_parser.close()
    plain_raw = "".join(plain_parser.out)
    plain_body = normalized(plain_raw)
    og = ext_og or plain_parser.og_image
    if hashlib.sha256(plain_body.encode()).hexdigest() == content_sha:
        return _dedupe_images(plain_parser.images, plain_raw, True, normalized), og

    if ext_rows:
        return _dedupe_images(ext_rows, ext_raw, False, ArticleExtractor._clean_str), og
    return _dedupe_images(plain_parser.images, plain_raw, False, normalized), og


def _parsed_for_item(item: dict, root: Path | str) -> tuple[list[dict], str | None]:
    if (item.get("source") or {}).get("system") != "ArticleRSS":
        return [], None
    record_id = (item.get("source") or {}).get("record_id") or ""
    if not record_id:
        return [], None
    folder = Path(root) / "rss/article-source" / slug(record_id)
    if folder.is_symlink() or not folder.is_dir():
        return [], None
    base_url = (item.get("source") or {}).get("url") or ""
    content_sha = (item.get("content") or {}).get("sha256") or ""
    fallback: tuple[list[dict], str | None] = ([], None)
    for p in sorted(folder.glob("*.html")):
        if p.is_symlink():
            continue
        images, og = parse_file(str(p), content_sha, base_url)
        if images and images[0]["position_verified"]:
            return images, og
        if images or og:
            fallback = (images, og)
    return fallback


@timed("media")
def media_for(item: dict, root: Path | str) -> list[dict]:
    return _parsed_for_item(item, root)[0]


def og_image_for(item: dict, root: Path | str) -> str | None:
    return _parsed_for_item(item, root)[1]

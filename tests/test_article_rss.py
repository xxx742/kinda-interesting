"""Tests for ArticleRSS intake, parsing, webpage fallback, limits, and downstream integration."""
from __future__ import annotations

import datetime as dt
import email.utils
import json
from time import monotonic
from unittest.mock import patch

import pytest

import article_rss_sync as rss_sync
import daily_brief
import focus_brief
import reader_settings as settings
import reading_record_live as rrl
import source_subscription as intake
from server import Store


def _rfc_date(days_ago: int) -> str:
    d = dt.datetime(2026, 12, 19, 12, 0, tzinfo=dt.timezone.utc) - dt.timedelta(days=days_ago)
    return email.utils.format_datetime(d)


def _iso_date(days_ago: int) -> str:
    d = dt.datetime(2026, 12, 19, 12, 0, tzinfo=dt.timezone.utc) - dt.timedelta(days=days_ago)
    return d.isoformat()


NOW = dt.datetime(2026, 12, 19, 12, 0, tzinfo=dt.timezone.utc)


def test_rss2_full_text_and_store_load(tmp_path):
    body = "<p>" + ("第一段正文内容足够长，用于测试完整导入。" * 30) + "</p><p>第二段内容。</p>"
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
      <channel>
        <title>Test Blog</title>
        <item>
          <title>Full RSS Article</title>
          <link>https://example.org/posts/1</link>
          <guid>post-1</guid>
          <pubDate>{_rfc_date(1)}</pubDate>
          <content:encoded><![CDATA[{body}]]></content:encoded>
        </item>
      </channel>
    </rss>""".encode("utf-8")

    src = settings.save(tmp_path, {"kind": "rss", "name": "Test Blog", "url": "https://example.org/feed.xml"}, source_only=True)["source"]
    assert src["id"].startswith("rss-")
    res = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml)
    assert res["status"] == "SUCCESS_WITH_NEW_ITEMS"
    assert res["new_to_local"] == 1

    items, q, _ = Store(tmp_path).imports()
    assert not q
    assert len(items) == 1
    item = items[0]
    assert item["kind"] == "article"
    assert item["source"]["system"] == "ArticleRSS"
    assert len(item["evidence"]) == 2
    assert (tmp_path / "imports" / "rss").is_dir()


def test_summary_triggers_webpage_fallback_and_failure_keeps_feed_text(tmp_path):
    summary = "<p>简短摘要。</p>"
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Summary Blog</title>
        <item>
          <title>Short Feed Item</title>
          <link>https://example.org/posts/short</link>
          <guid>short-1</guid>
          <pubDate>{_rfc_date(1)}</pubDate>
          <description><![CDATA[{summary}]]></description>
        </item>
      </channel>
    </rss>""".encode("utf-8")
    page_html = "<html><body><nav>Menu</nav><article><p>" + ("这是网页里的完整长文章正文。" * 60) + "</p></article></body></html>"

    src = {"kind": "rss", "name": "Summary Blog", "url": "https://example.org/summary.xml"}
    res = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml, page_fetcher=lambda _: page_html)
    assert res["status"] == "SUCCESS_WITH_NEW_ITEMS"
    items, q, _ = Store(tmp_path).imports()
    assert not q and len(items) == 1
    assert "这是网页里的完整长文章正文" in items[0]["content"]["text"]
    assert "Menu" not in items[0]["content"]["text"]

    # 12-19: the next sync neither fetches the page again nor makes a new version from page noise (no repeat screening).
    calls = []
    res_again = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml,
                                     page_fetcher=lambda u: calls.append(u) or page_html + "<p>今日阅读 999</p>")
    assert calls == [] and res_again["status"] == "SUCCESS_NO_NEW_ITEMS" and res_again["duplicates"] == 1
    assert len(list((tmp_path / "imports" / "rss").glob("*.json"))) == 1

    # If webpage fetch fails (returns None), keep feed text without failing the source.
    tmp2 = tmp_path / "fallback"
    tmp2.mkdir()
    res2 = rss_sync.sync_source(src, tmp2, now=NOW, feed_fetcher=lambda _: xml, page_fetcher=lambda _: None)
    assert res2["status"] == "SUCCESS_WITH_NEW_ITEMS"
    items2, q2, _ = Store(tmp2).imports()
    assert not q2 and items2[0]["content"]["text"] == "简短摘要。"


def test_atom_feed_and_p_dense_block_extraction(tmp_path):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Atom Blog</title>
      <entry>
        <title>Atom Entry</title>
        <id>urn:uuid:atom-1</id>
        <link rel="alternate" href="https://example.org/atom/1"/>
        <updated>{_iso_date(2)}</updated>
        <summary>Short summary</summary>
      </entry>
    </feed>""".encode("utf-8")
    # No <article> or <main>; fallback picks <p>-dense div.
    page_html = (
        "<html><body><div class='sidebar'><a href='/'>Link</a></div>"
        "<div class='post-body'><p>" + ("第一段。" * 80) + "</p><p>" + ("第二段。" * 80) + "</p></div>"
        "</body></html>"
    )
    src = {"kind": "rss", "name": "Atom Blog", "url": "https://example.org/atom.xml"}
    res = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml, page_fetcher=lambda _: page_html)
    assert res["status"] == "SUCCESS_WITH_NEW_ITEMS"
    items, _, _ = Store(tmp_path).imports()
    assert len(items) == 1
    assert "第一段。" in items[0]["content"]["text"]
    assert "Link" not in items[0]["content"]["text"]


def test_14_day_and_10_item_cap_and_no_date_skipped(tmp_path):
    items_xml = []
    # 12 recent items (days 0..11), 1 old item (day 20), 2 items without dates.
    for i in range(12):
        items_xml.append(
            f"<item><title>Recent {i}</title><link>https://example.org/{i}</link><guid>g-{i}</guid>"
            f"<pubDate>{_rfc_date(i)}</pubDate><description>{'正文' * 600}</description></item>"
        )
    items_xml.append(
        f"<item><title>Old</title><link>https://example.org/old</link><guid>g-old</guid>"
        f"<pubDate>{_rfc_date(20)}</pubDate><description>{'旧文' * 600}</description></item>"
    )
    for j in range(2):
        items_xml.append(
            f"<item><title>NoDate {j}</title><link>https://example.org/nd{j}</link><guid>nd-{j}</guid>"
            f"<description>{'无日期' * 600}</description></item>"
        )
    xml = ("<rss version='2.0'><channel><title>Cap Blog</title>" + "".join(items_xml) + "</channel></rss>").encode()
    src = {"kind": "rss", "name": "Cap Blog", "url": "https://example.org/cap.xml"}
    res = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml)
    assert res["status"] == "SUCCESS_WITH_NEW_ITEMS"
    assert res["received"] == 10
    assert res["new_to_local"] == 10
    assert res["no_date_skipped"] == 2
    assert "2 篇没有发布日期，未导入" in res["message"]
    imported, _, _ = Store(tmp_path).imports()
    assert len(imported) == 10
    titles = {x["title"] for x in imported}
    assert "Old" not in titles
    assert "Recent 0" in titles and "Recent 9" in titles
    assert "Recent 10" not in titles and "Recent 11" not in titles


def test_duplicate_and_revision_handling(tmp_path):
    def make_xml(body_text):
        return (
            f"<rss version='2.0'><channel><title>Rev</title><item>"
            f"<title>Post</title><link>https://example.org/p</link><guid>g-p</guid>"
            f"<pubDate>{_rfc_date(1)}</pubDate><description>{body_text}</description>"
            f"</item></channel></rss>"
        ).encode()

    src = {"kind": "rss", "name": "Rev", "url": "https://example.org/rev.xml"}
    v1 = "第一版正文。" * 250
    res1 = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: make_xml(v1))
    assert res1["status"] == "SUCCESS_WITH_NEW_ITEMS" and res1["new_to_local"] == 1

    # Re-fetch identical content -> duplicate, no new import.
    res2 = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: make_xml(v1))
    assert res2["status"] == "SUCCESS_NO_NEW_ITEMS" and res2["duplicates"] == 1 and res2["new_to_local"] == 0
    assert len(list((tmp_path / "imports" / "rss").glob("*.json"))) == 1

    # Re-fetch modified content -> new revision imported and selected.
    v2 = "第二版修订正文。" * 250
    res3 = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: make_xml(v2))
    assert res3["status"] == "SUCCESS_WITH_NEW_ITEMS" and res3["new_to_local"] == 1
    assert len(list((tmp_path / "imports" / "rss").glob("*.json"))) == 2
    items, _, _ = Store(tmp_path).imports()
    assert len(items) == 1
    assert "第二版修订正文" in items[0]["content"]["text"]


def test_subscription_and_opml_classification():
    podcast_rss = b'<rss><channel><title>Pod</title><item><title>Ep1</title><enclosure url="https://example.org/ep1.mp3" type="audio/mpeg"/></item></channel></rss>'
    article_rss = b'<rss><channel><title>Blog</title><item><title>Art1</title><link>https://example.org/1</link></item></channel></rss>'
    article_atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom Blog</title><entry><title>A1</title><id>1</id></entry></feed>'

    with patch.object(intake, "fetch", return_value=(200, {"content-type": "application/rss+xml"}, podcast_rss, "https://example.org/pod.xml")):
        out = intake.check({"mode": "inspect", "value": "https://example.org/pod.xml"}, monotonic() + 10)
        assert out["status"] == "VALID" and out["source"]["kind"] == "podcast"

    with patch.object(intake, "fetch", return_value=(200, {"content-type": "application/rss+xml"}, article_rss, "https://example.org/blog.xml")):
        out = intake.check({"mode": "feed", "value": "https://example.org/blog.xml", "name": "Blog"}, monotonic() + 10)
        assert out["status"] == "VALID" and out["source"]["kind"] == "rss"

    with patch.object(intake, "fetch", return_value=(200, {"content-type": "application/atom+xml"}, article_atom, "https://example.org/atom.xml")):
        out = intake.check({"mode": "feed", "value": "https://example.org/atom.xml", "name": "Atom Blog"}, monotonic() + 10)
        assert out["status"] == "VALID" and out["source"]["kind"] == "rss"


def test_downstream_screening_focus_cards_and_deep_input(tmp_path):
    body = ("深入分析行业机制与竞争格局的关键论证。" * 80)
    xml = (
        f"<rss version='2.0'><channel><title>Insight Blog</title><item>"
        f"<title>Deep Article</title><link>https://example.org/deep</link><guid>deep-1</guid>"
        f"<pubDate>{_rfc_date(0)}</pubDate><description>{body}</description>"
        f"</item></channel></rss>"
    ).encode()
    src = {"kind": "rss", "name": "Insight Blog", "url": "https://example.org/insight.xml"}
    rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml)

    items, q, _ = Store(tmp_path).imports()
    assert not q and len(items) == 1
    item = items[0]

    # 1. Enters screening window
    assert daily_brief.screen_window(item, NOW) is True

    # 2. Focus brief facts & coverage + enters cards
    facts = focus_brief.facts(item, NOW)
    assert facts["coverage"] == "RSS_TEXT_SAVED"
    assert facts["text_chars"] == len(item["content"]["text"])
    card_rows = focus_brief.cards([item], NOW)
    assert len(card_rows) == 1
    assert card_rows[0]["FACTS"]["coverage"] == "RSS_TEXT_SAVED"
    assert card_rows[0]["FACTS"]["text_chars"] >= 800

    # 3. Deep Dive input assembly (no model call)
    deep_input = rrl.build_input(item)
    assert deep_input["key"] == item["_key"]
    assert len(deep_input["paragraphs"]) >= 1


def test_comments_are_left_out_and_unclosed_tags_do_not_swallow_text():
    html = ("<html><body><article><p>" + "正文第一段。" * 30 + "<p>" + "正文第二段没有闭合。" * 20
            + "<div id=\"comments\"><ol class=\"comment-list\"><li>读者评论甲<p>评论没闭合<li>读者评论乙</ol>"
            + "<div class=\"reply\">回复框</div></div><p>" + "评论区之后的正文。" * 15 + "</article></body></html>")
    text = rss_sync.extract_webpage_text(html)
    assert "正文第一段" in text and "正文第二段" in text and "评论区之后的正文" in text
    assert "读者评论" not in text and "评论没闭合" not in text


def test_bare_doctype_feed_is_read_but_entities_are_refused():
    body = f"""<?xml version="1.0"?><!DOCTYPE rss><rss version="2.0"><channel><title>T</title>
    <item><title>A</title><link>https://example.org/a</link><pubDate>{_rfc_date(1)}</pubDate><description>x</description></item></channel></rss>"""
    rows, meta = rss_sync.parse_feed(body.encode())
    assert meta["feed_title"] == "T" and len(rows) == 1
    with pytest.raises(rss_sync.AcquisitionError):
        rss_sync.parse_feed(b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "b">]><rss><channel/></rss>')


def test_newsletter_with_one_voiceover_is_an_article_feed():
    def feed(kinds):
        items = "".join(f'<item><title>t{i}</title><link>https://e.org/{i}</link><enclosure url="https://e.org/{i}.{"mp3" if k else "jpg"}" type="{"audio/mpeg" if k else "image/jpeg"}"/></item>' for i, k in enumerate(kinds))
        return f'<rss version="2.0"><channel><title>N</title>{items}</channel></rss>'.encode()
    assert not intake.has_audio_enclosure(feed([False] * 19 + [True]))   # Noahpinion 12-19: 1 of 20 audio
    assert intake.has_audio_enclosure(feed([True] * 5))
    assert intake.has_audio_enclosure(feed([True, True, False]))
    assert not intake.has_audio_enclosure(b'<rss version="2.0"><channel><title>E</title></channel></rss>')


def test_first_sync_of_a_new_source_counts_as_imported_today(tmp_path):
    import podcast_policy
    def feed(days):
        items = "".join(f"<item><title>t{d}</title><link>https://e.org/{d}</link><guid>g{d}</guid><pubDate>{_rfc_date(d)}</pubDate>"
                        f"<description><![CDATA[<p>{'长文' * 600}{d}</p>]]></description></item>" for d in days)
        return f'<rss version="2.0"><channel><title>N</title>{items}</channel></rss>'.encode()
    src = {"kind": "rss", "name": "N", "url": "https://e.org/feed"}
    first = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: feed([10, 3]), page_fetcher=lambda _: None)
    assert first["first_sync"] is True
    later = rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: feed([10, 3, 1]), page_fetcher=lambda _: None)
    assert later["first_sync"] is False and later["new_to_local"] == 1
    items, q, _ = Store(tmp_path).imports()
    by = {i["title"]: i for i in items}
    assert not q and set(by) == {"t10", "t3", "t1"}
    assert by["t10"]["source"].get("imported_at") and by["t3"]["source"].get("imported_at")
    assert "imported_at" not in by["t1"]["source"]          # a later item keeps its own publication time
    assert daily_brief.recent(podcast_policy.effective_at(by["t10"]["source"]), NOW)   # 10 days old, new on the subscription day


def test_apple_directory_artwork_host_is_allowed_by_the_image_proxy():
    import candidate_media
    assert candidate_media.safe("https://is1-ssl.mzstatic.com/image/thumb/a.jpg")
    for bad in ("https://mzstatic.com.evil.org/a.jpg", "http://is1-ssl.mzstatic.com/a.jpg", "https://evil.org/a.jpg"):
        try:
            candidate_media.safe(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def _png_bytes(width: int, height: int) -> bytes:
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (40, 90, 60)).save(buf, format="PNG")
    return buf.getvalue()


def test_full_text_rss_extracts_inline_images_with_offsets_and_lead_cover(tmp_path):
    import candidate_media

    body = (
        "<p>" + ("第一段正文内容。" * 100) + "</p>"
        '<div class="captioned-image-container"><figure>'
        '<img src="https://cdn.example.org/hero.png" alt="Hero Chart" width="800" height="450">'
        "<figcaption>Image by Matti Blume via Wikimedia Commons</figcaption>"
        "</figure></div>"
        '<img src="https://tracker.example.org/pixel.gif" width="1" height="1">'
        '<img src="https://tracker.example.org/zero.png" style="width:0px;height:0px">'
        '<img src="http://insecure.example.org/bad.jpg">'
        '<img src="https://127.0.0.1/local.png">'
        '<img src="https://user:pass@cdn.example.org/cred.png">'
        '<img src="https://cdn.example.org:8443/port.png">'
        "<p>第二段正文内容。</p>"
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
      <channel>
        <title>Photo Blog</title>
        <item>
          <title>Illustrated Post</title>
          <link>https://blog.example.org/posts/illustrated</link>
          <guid>post-img-1</guid>
          <pubDate>{_rfc_date(1)}</pubDate>
          <content:encoded><![CDATA[{body}]]></content:encoded>
        </item>
      </channel>
    </rss>""".encode("utf-8")

    src = settings.save(tmp_path, {"kind": "rss", "name": "Photo Blog", "url": "https://blog.example.org/feed"}, source_only=True)["source"]
    rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml)
    items, _, _ = Store(tmp_path).imports()
    assert len(items) == 1
    item = items[0]
    candidate_media.project(item, tmp_path)

    assert len(item["_media"]) == 1
    img = item["_media"][0]
    assert img["remote_url"] == "https://cdn.example.org/hero.png"
    assert img["url"].startswith("/api/image/")
    assert img["position_verified"] is True
    assert img["ratio"] == round(450 / 800, 4)

    # Offset lands right before the caption paragraph so 原文 places the image above the caption.
    caption_idx = item["content"]["text"].index("Image by Matti Blume via Wikimedia Commons")
    para_before = next(e for e in item["evidence"] if e["locator"]["start"] == caption_idx)
    assert img["offset"] <= para_before["locator"]["start"]
    assert img["offset"] > item["evidence"][0]["locator"]["start"]

    # Without og:image, the first content image becomes the cover.
    assert item["_cover"]["url"] == img["url"]


def test_webpage_extracted_article_uses_og_image_cover_and_resolves_relative_inline_images(tmp_path):
    import candidate_media

    summary = "<p>Brief summary.</p>"
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Essay Site</title>
        <item>
          <title>Essay With OG Image</title>
          <link>https://essay.example.org/articles/one</link>
          <guid>essay-1</guid>
          <pubDate>{_rfc_date(1)}</pubDate>
          <description><![CDATA[{summary}]]></description>
        </item>
      </channel>
    </rss>""".encode("utf-8")
    page_html = (
        "<html><head>"
        '<meta property="og:image" content="https://cdn.example.org/og-lead.jpg">'
        "</head><body><nav>Nav</nav><article>"
        "<p>" + ("First paragraph of the essay. " * 20) + "</p>"
        '<figure><img src="/assets/chart.png" alt="Chart"><figcaption>Figure 1</figcaption></figure>'
        "<p>" + ("Second paragraph of the essay. " * 20) + "</p>"
        "</article></body></html>"
    )

    src = {"kind": "rss", "name": "Essay Site", "url": "https://essay.example.org/feed.xml"}
    rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml, page_fetcher=lambda _: page_html)
    items, _, _ = Store(tmp_path).imports()
    item = items[0]
    candidate_media.project(item, tmp_path)

    assert len(item["_media"]) == 1
    assert item["_media"][0]["remote_url"] == "https://essay.example.org/assets/chart.png"
    assert item["_media"][0]["position_verified"] is True
    assert item["_cover"]["remote_url"] == "https://cdn.example.org/og-lead.jpg"
    assert item["_cover"]["url"] != item["_media"][0]["url"]


def test_article_image_fetch_enforces_safety_and_rejects_tracking_pixels(tmp_path):
    import candidate_media
    import podcast_processing as pp

    body = (
        "<p>" + ("正文段落。" * 200) + "</p>"
        '<img src="https://cdn.example.org/good.png">'
        '<img src="https://cdn.example.org/pixel.png">'
        '<img src="https://private.example.org/ssrf.png">'
        '<img src="https://cdn.example.org/huge.png">'
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
      <channel><title>Safe</title><item>
        <title>Safety</title><link>https://blog.example.org/s</link><guid>s1</guid>
        <pubDate>{_rfc_date(1)}</pubDate><content:encoded><![CDATA[{body}]]></content:encoded>
      </item></channel>
    </rss>""".encode("utf-8")
    src = {"kind": "rss", "name": "Safe", "url": "https://blog.example.org/feed"}
    rss_sync.sync_source(src, tmp_path, now=NOW, feed_fetcher=lambda _: xml)
    items, _, _ = Store(tmp_path).imports()
    item = items[0]
    candidate_media.project(item, tmp_path)
    rev = candidate_media.source_revision(item)
    by_remote = {im["remote_url"]: im["id"] for im in item["_media"]}

    good_png = _png_bytes(40, 30)
    pixel_png = _png_bytes(1, 1)

    # 1. Valid public image downloads, validates via PIL, and caches locally.
    with patch.object(pp, "_request", return_value=(200, {}, good_png, "https://cdn.example.org/good.png")):
        raw, meta = candidate_media.fetch(tmp_path, rev, by_remote["https://cdn.example.org/good.png"])
        assert raw == good_png
        assert meta["mime"] == "image/png"
        assert (meta["width"], meta["height"]) == (40, 30)

    # 2. 1x1 tracking pixel (even without HTML width/height attrs) is rejected by PIL check.
    with patch.object(pp, "_request", return_value=(200, {}, pixel_png, "https://cdn.example.org/pixel.png")):
        with pytest.raises(ValueError):
            candidate_media.fetch(tmp_path, rev, by_remote["https://cdn.example.org/pixel.png"])

    # 3. Private/loopback/link-local DNS resolution is refused without network via _resolve_public.
    for private_ip in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"):
        with patch.object(pp.socket, "getaddrinfo", return_value=[(2, 1, 6, "", (private_ip, 443))]):
            with pytest.raises(ValueError):
                candidate_media.fetch(tmp_path, rev, by_remote["https://private.example.org/ssrf.png"])

    # 4. > 8 MiB image rejected.
    with patch.object(pp, "_request", return_value=(200, {}, b"x" * (8 * 1024 * 1024 + 1), "https://cdn.example.org/huge.png")):
        with pytest.raises(ValueError):
            candidate_media.fetch(tmp_path, rev, by_remote["https://cdn.example.org/huge.png"])

    # 5. Uncaptured image id in same revision is refused.
    with pytest.raises(ValueError, match="Media not captured"):
        candidate_media.fetch(tmp_path, rev, "0" * 64)


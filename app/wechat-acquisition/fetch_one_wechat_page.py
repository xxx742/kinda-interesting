#!/usr/bin/env python3
"""Manually fetch one newest WeChat account-list page; never retries ret 200013."""
import contextlib
import base64
import io
import json
import os
from pathlib import Path
import requests
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import DATA_ROOT

PRIVATE = DATA_ROOT / "wechat"
RUNTIME = PRIVATE / "runtime"
SOURCE = RUNTIME / "source"
CONFIG = PRIVATE / "accounts.json"


def main() -> int:
    os.chdir(SOURCE)
    sys.path.insert(0, str(SOURCE))
    try:
        accounts = json.loads(CONFIG.read_text(encoding="utf-8")).get("accounts", [])
        if len(accounts) != 1:
            raise ValueError("expected exactly one configured account")
        account = accounts[0]
        fakeid = account.get("id")
        feed_url = account.get("feed_url", "")
        prefix = "http://127.0.0.1:8001/feed/MP_WXS_"
        if not isinstance(fakeid, str) or not feed_url.startswith(prefix) or "?" in feed_url:
            raise ValueError("configured account/feed identity failed local validation")
        try:
            decoded_id = base64.b64decode(fakeid, validate=True).decode("ascii")
        except Exception as exc:
            raise ValueError("configured account ID is not valid base64") from exc
        expected_feed_id = "MP_WXS_" + decoded_id
        if feed_url != prefix + decoded_id + ".xml":
            raise ValueError("configured feed identity did not match the selected account")

        original_get = requests.Session.get
        request_count = 0

        def bounded_get(session, *args, **kwargs):
            nonlocal request_count
            request_count += 1
            kwargs.setdefault("timeout", (10, 30))
            if kwargs.get("verify") is False:
                raise RuntimeError("TLS verification override refused")
            return original_get(session, *args, **kwargs)

        requests.Session.get = bounded_get
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            from core.db import DB
            from core.wx.model.api import MpsApi

            captured = []
            def save_first(article):
                if captured:
                    return False
                captured.append(article.copy())
                return DB.add_article(article)

            engine = MpsApi()
            engine.stop_on_frequency_limit = True
            engine.Gather_Content = False
            engine.get_Articles(
                faker_id=fakeid, Mps_id=expected_feed_id,
                Mps_title=account.get("name", ""), CallBack=save_first,
                start_page=0, MaxPage=1, interval=0, Gather_Content=False,
            )

        if getattr(engine, "frequency_limited", False):
            print(json.dumps({"status": "rate_limited", "upstream_article_list_success": False,
                              "request_count": request_count, "articles_saved": len(captured),
                              "automatic_retries": 0}, ensure_ascii=False))
            return 3
        if not captured:
            print(json.dumps({"status": "no_article_returned", "request_count": request_count,
                              "articles_saved": 0}, ensure_ascii=False))
            return 4
        article = captured[0]
        url = article.get("url") or article.get("link") or ""
        if "token=" in url.lower():
            print(json.dumps({"status": "rejected_token_like_article_url"}))
            return 5
        coverage = "full" if article.get("content") else (
            "partial" if article.get("description") or article.get("digest") else "metadata_only")
        print(json.dumps({
            "status": "article_saved", "account_name": account.get("name"),
            "account_id": fakeid, "feed_id": expected_feed_id,
            "article_id": str(article.get("id")), "title": article.get("title"),
            "url": url, "published_at": article.get("update_time") or article.get("publish_time") or article.get("create_time"),
            "coverage": coverage, "body_chars": len(article.get("content") or ""),
            "request_count": request_count, "articles_saved": 1,
        }, ensure_ascii=False))
        return 0
    except Exception as exc:
        # Upstream exception text may contain credential-bearing request details.
        print(json.dumps({"status": "local_error", "error_type": type(exc).__name__}, ensure_ascii=False))
        return 4
    finally:
        if "original_get" in locals():
            requests.Session.get = original_get


if __name__ == "__main__":
    raise SystemExit(main())

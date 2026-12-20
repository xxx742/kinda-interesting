#!/usr/bin/env python3
"""Local, provenance-preserving Xiaoyuzhou episode acquisition and transcription."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.client
import getpass
import ipaddress
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zlib
import uuid
from pathlib import Path
from typing import Any

MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_AUDIO_BYTES = 2 * 1024 * 1024 * 1024
MAX_REDIRECTS = 5
EPISODE_RE = re.compile(r"/episode/([A-Za-z0-9_-]{8,80})(?:/|$)")
ALLOWED_PAGE_HOSTS = {"www.xiaoyuzhoufm.com", "xiaoyuzhoufm.com"}
USER_AGENT = "LocalPodcastProcessing/0.1 (metadata and user-requested media)"
XIAOYUZHOU_API_HOST = "api.xiaoyuzhoufm.com"
XIAOYUZHOU_AUTH_HOST = "podcaster-api.xiaoyuzhoufm.com"
TINY_MODEL_SHA256 = "be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import APP_ROOT, DATA_ROOT, PODCAST_ROOT

DEFAULT_DATA_ROOT = DATA_ROOT
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,119}$")


class ProcessingError(RuntimeError):
    pass


def validate_episode_id(episode_id: str) -> str:
    if not SAFE_ID_RE.fullmatch(episode_id):
        raise ProcessingError("Episode ID must be a safe 1-120 character filename identifier.")
    return episode_id


def resolve_cli_data_root(raw_path: str, test_mode: bool = False) -> Path:
    lexical = Path(raw_path).expanduser().absolute()
    if lexical.is_symlink():
        raise ProcessingError("--data-root cannot be a symlink.")
    root = lexical.resolve()
    canonical = DEFAULT_DATA_ROOT.resolve()
    if test_mode:
        allowed_temp_roots = {Path(tempfile.gettempdir()).resolve(), Path("/tmp").resolve(), Path("/private/tmp").resolve()}
        if not any(root == t or root.is_relative_to(t) for t in allowed_temp_roots):
            raise ProcessingError("--test-mode permits --data-root only inside the system temporary directory.")
    elif root != canonical:
        raise ProcessingError(f"Production --data-root must resolve exactly to {canonical}; use --test-mode only for temporary test data.")
    return root


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe_episode_url(raw: str) -> tuple[str, str]:
    try:
        u = urllib.parse.urlsplit(raw)
        port = u.port
    except ValueError as e:
        raise ProcessingError("Malformed episode URL.") from e
    if u.scheme != "https" or u.username or u.password or port not in (None, 443):
        raise ProcessingError("Episode URL must be an HTTPS Xiaoyuzhou episode URL on port 443.")
    host = (u.hostname or "").lower().rstrip(".")
    if host not in ALLOWED_PAGE_HOSTS:
        raise ProcessingError("Episode URL host must be www.xiaoyuzhoufm.com or xiaoyuzhoufm.com.")
    m = EPISODE_RE.fullmatch(u.path)
    if not m:
        raise ProcessingError("URL path must be exactly /episode/<episode-id>.")
    return urllib.parse.urlunsplit(("https", host, u.path, u.query, "")), m.group(1)


def _resolve_public(host: str, port: int) -> list[str]:
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        raise ProcessingError("IP-literal hosts are not accepted.")
    if not host or "." not in host or host.endswith(".local"):
        raise ProcessingError("Only fully-qualified public DNS hostnames are accepted.")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise ProcessingError(f"DNS resolution failed for {host}: {e}") from e
    ips = list(dict.fromkeys(info[4][0] for info in infos))
    if not ips or any(not ipaddress.ip_address(ip.split("%", 1)[0]).is_global for ip in ips):
        raise ProcessingError(f"Host {host} did not resolve exclusively to globally routable IPs.")
    return ips


def _safe_provider_error_code(raw: bytes, sensitive_values: tuple[str, ...] = ()) -> str | None:
    """Extract only a top-level structured code; never expose provider messages."""
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    for key in ("errorCode", "error_code", "code"):
        value = payload.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and -999999 <= value <= 999999:
            code = str(value)
        elif isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{1,39}", value):
            code = value
        else:
            continue
        folded = code.casefold()
        if any(secret and (folded in secret.casefold() or secret.casefold() in folded)
               for secret in sensitive_values):
            continue
        return code
    return None


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host: str, port: int, ip: str, timeout: float):
        super().__init__(host, port, timeout=timeout)
        self._pinned_ip = ip

    def connect(self) -> None:
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host: str, port: int, ip: str, timeout: float):
        context = ssl.create_default_context()
        local_python = PODCAST_ROOT / ".tools" / "python"
        if local_python.is_dir() and str(local_python) not in sys.path:
            sys.path.insert(0, str(local_python))
        try:
            import certifi
        except ImportError:
            pass
        else:
            context = ssl.create_default_context(cafile=certifi.where())
        super().__init__(host, port, timeout=timeout, context=context)
        self._pinned_ip = ip

    def connect(self) -> None:
        raw = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def _request(url: str, *, limit: int, allow_hosts: set[str] | None = None,
             headers: dict[str, str] | None = None, sink: Any = None,
             resume_at: int = 0, on_headers: Any = None, method: str = "GET",
             body: bytes | None = None, redact_error_body: bool = False,
             safe_provider_error_code: bool = False,
             redact_values: tuple[str, ...] = (), deadline: float | None = None) -> tuple[int, dict[str, str], bytes | None, str]:
    """Fetch through a DNS-pinned socket; revalidate every redirect and response host."""
    def remaining():
        if deadline is None:
            return 30
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError()
        return min(30, seconds)

    current = url
    for redirect in range(MAX_REDIRECTS + 1):
        try:
            u = urllib.parse.urlsplit(current)
            port = u.port
        except ValueError as e:
            raise ProcessingError("Malformed request URL.") from e
        host = (u.hostname or "").lower().rstrip(".")
        if u.scheme != "https" or u.username or u.password or port not in (None, 443):
            raise ProcessingError("HTTPS only; credentials and nonstandard ports are rejected.")
        if allow_hosts is not None and host not in allow_hosts:
            raise ProcessingError(f"Redirect/enclosure host is not allowed: {host}")
        remaining()
        ips = _resolve_public(host, 443)
        conn = _PinnedHTTPS(host, 443, ips[0], timeout=remaining())
        path = urllib.parse.urlunsplit(("", "", u.path or "/", u.query, ""))
        req_headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity", "Connection": "close"}
        if headers:
            req_headers.update(headers)
        if resume_at:
            req_headers["Range"] = f"bytes={resume_at}-"
        try:
            if method not in {"GET", "HEAD", "POST"}:
                raise ProcessingError("Only GET, HEAD, and POST requests are supported.")
            conn.request(method, path, body=body, headers=req_headers)
            if deadline is not None:
                conn.sock.settimeout(remaining())
            response = conn.getresponse()
            rh = {k.lower(): v for k, v in response.getheaders()}
            if response.status in (301, 302, 303, 307, 308):
                location = rh.get("location")
                if deadline is None:
                    response.read(64 * 1024)
                conn.close()
                if not location or redirect == MAX_REDIRECTS:
                    raise ProcessingError("Too many or malformed redirects.")
                nxt = urllib.parse.urljoin(current, location)
                nu = urllib.parse.urlsplit(nxt)
                if nu.scheme != "https":
                    raise ProcessingError("Redirect to non-HTTPS URL rejected.")
                current = nxt
                continue
            if response.status not in (200, 206):
                if redact_error_body:
                    error_body = response.read(2048)
                    code = (_safe_provider_error_code(error_body, redact_values)
                            if safe_provider_error_code else None)
                    detail = f"provider code {code}" if code else "response body suppressed"
                else:
                    error_body = response.read(2048).decode("utf-8", "replace")
                    detail = error_body[:300]
                raise ProcessingError(f"HTTP {response.status} from {host}: {detail}")
            if response.status == 206:
                cr = rh.get("content-range", "")
                range_match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", cr)
                if not resume_at or not range_match or int(range_match[1]) != resume_at or int(range_match[2]) < resume_at or int(range_match[2]) >= int(range_match[3]):
                    raise ProcessingError("Server returned an invalid Content-Range for partial recovery.")
                if int(range_match[3]) > limit:
                    raise ProcessingError(f"Partial response total exceeds configured limit ({limit} bytes).")
                range_length = int(range_match[2]) - int(range_match[1]) + 1
                if rh.get("content-length") and rh["content-length"].isdigit() and int(rh["content-length"]) != range_length:
                    raise ProcessingError("Partial Content-Length does not match Content-Range.")
                expected = (headers or {}).get("If-Range")
                actual = rh.get("etag") or rh.get("last-modified")
                if expected and actual != expected:
                    raise ProcessingError("Server validator changed during partial recovery.")
            elif resume_at:
                resume_at = 0
                if sink is not None:
                    sink.seek(0)
                    sink.truncate()
            if on_headers is not None:
                on_headers(rh)
            length = rh.get("content-length")
            if length:
                if not length.isdigit():
                    raise ProcessingError("Response has an invalid Content-Length.")
                if int(length) + resume_at > limit:
                    raise ProcessingError(f"Response exceeds configured limit ({limit} bytes).")
            if sink is None:
                if deadline is None:
                    body = response.read(limit + 1)
                else:
                    chunks = bytearray()
                    while len(chunks) <= limit:
                        remaining()
                        chunk = response.read1(min(65536, limit + 1 - len(chunks)))
                        if not chunk:
                            break
                        chunks.extend(chunk)
                    remaining()
                    body = bytes(chunks)
                if len(body) > limit:
                    raise ProcessingError(f"Response exceeds configured limit ({limit} bytes).")
                return response.status, rh, body, current
            count = resume_at
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                count += len(block)
                if count > limit:
                    raise ProcessingError(f"Response exceeds configured limit ({limit} bytes).")
                sink.write(block)
            if length and count - resume_at != int(length):
                raise ProcessingError("Response ended before Content-Length; partial bytes were retained for recovery.")
            if response.status == 206 and count - resume_at != range_length:
                raise ProcessingError("Partial response byte count does not match Content-Range; bytes were retained for recovery.")
            sink.flush()
            os.fsync(sink.fileno())
            return response.status, rh, None, current
        finally:
            conn.close()
    raise ProcessingError("Redirect loop.")


def fetch_episode(url: str) -> tuple[dict[str, Any], str, str]:
    canonical_url, wanted_id = safe_episode_url(url)
    _, headers, body, final_url = _request(canonical_url, limit=MAX_PAGE_BYTES,
                                             allow_hosts=ALLOWED_PAGE_HOSTS)
    if "html" not in headers.get("content-type", "").lower() and body and b"<html" not in body[:1024].lower():
        raise ProcessingError("Episode page did not return HTML.")
    html = (body or b"").decode("utf-8", "replace")
    match = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', html, re.I | re.S)
    if not match:
        raise ProcessingError("Public page has no __NEXT_DATA__ script.")
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError as e:
        raise ProcessingError(f"__NEXT_DATA__ was invalid JSON: {e}") from e
    episode = data.get("props", {}).get("pageProps", {}).get("episode")
    if not isinstance(episode, dict):
        raise ProcessingError("pageProps.episode was missing or not an object.")
    actual_id = str(episode.get("eid") or episode.get("id") or episode.get("_id") or "")
    if actual_id != wanted_id:
        raise ProcessingError(f"Episode mismatch: URL id {wanted_id!r}, page id {actual_id!r}.")
    return episode, wanted_id, final_url


def _walk_values(value: Any, key_re: re.Pattern[str]) -> list[tuple[str, Any]]:
    found: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        for k, v in value.items():
            if key_re.search(str(k)):
                found.append((str(k), v))
            found.extend(_walk_values(v, key_re))
    elif isinstance(value, list):
        for v in value:
            found.extend(_walk_values(v, key_re))
    return found


def episode_metadata(episode: dict[str, Any]) -> dict[str, Any]:
    title = next((episode[k] for k in ("title", "name") if isinstance(episode.get(k), str) and episode[k].strip()), "Untitled episode")
    description = next((episode[k] for k in ("description", "desc", "shownotes", "showNotes") if isinstance(episode.get(k), str)), "")
    audio_url = None
    for key, value in _walk_values(episode, re.compile(r"audio|enclosure|media|url", re.I)):
        if isinstance(value, str) and value.lower().startswith("https://") and re.search(r"audio|mp3|m4a|aac|ogg|opus|flac|wav|media|qiniu", key + value, re.I):
            audio_url = value
            break
    published = next((episode.get(k) for k in ("pubDate", "publishedAt", "createdAt", "createTime") if episode.get(k) is not None), None)
    published_at = None
    if isinstance(published, (int, float)):
        # Page values may be seconds or milliseconds; accept only a plausible UTC instant.
        try:
            epoch = published / (1000 if published > 10_000_000_000 else 1)
            published_at = dt.datetime.fromtimestamp(epoch, dt.timezone.utc).isoformat().replace("+00:00", "Z")
        except (OverflowError, OSError, ValueError):
            published_at = None
    elif isinstance(published, str):
        try:
            published_at = dt.datetime.fromisoformat(published.replace("Z", "+00:00")).isoformat().replace("+00:00", "Z")
        except ValueError:
            pass
    raw_duration = next((episode.get(k) for k in ("durationMs", "duration_ms", "duration") if isinstance(episode.get(k), (int, float))), None)
    duration_ms = None if raw_duration is None else int(raw_duration if raw_duration > 100_000 else raw_duration * 1000)
    media = episode.get("media") if isinstance(episode.get("media"), dict) else {}
    transcript = episode.get("transcript") if isinstance(episode.get("transcript"), dict) else {}
    media_id = episode.get("transcriptMediaId") or transcript.get("mediaId") or media.get("id")
    return {"title": title.strip(), "description": description, "audio_url": audio_url,
            "media_id": media_id if isinstance(media_id, str) else None,
            "published_at": published_at, "duration_ms": duration_ms}


def parse_platform_transcript(data: Any, *, max_gap_ms: int = 2500) -> list[dict[str, Any]]:
    """Join platform word entries (text/startMs; optional durationMs) into paragraphs."""
    if not isinstance(data, list) or not data:
        raise ProcessingError("Official transcript must be a non-empty JSON word array.")
    words = []
    for row in data:
        if not isinstance(row, dict):
            continue
        text = str(row.get("text", "")).strip()
        try:
            start = int(row.get("startMs"))
            raw_end = row.get("endMs")
            raw_duration = row.get("durationMs")
            end = int(raw_end) if raw_end is not None else None
            duration = int(raw_duration) if raw_duration is not None else None
        except (TypeError, ValueError):
            raise ProcessingError("Official transcript word is missing an integer startMs.")
        if not text:
            continue
        if start < 0 or (duration is not None and duration <= 0) or (end is not None and end <= start):
            raise ProcessingError("Official transcript has an invalid word time range.")
        word_end = end if end is not None else (start + duration if duration is not None else None)
        words.append({"start_ms": start, "end_ms": word_end, "source_end_ms": end, "text": text})
    if not words:
        raise ProcessingError("Official transcript contains no timed text.")
    if any(words[i]["start_ms"] < words[i - 1]["start_ms"] for i in range(1, len(words))):
        raise ProcessingError("Official transcript word times are not in chronological order.")
    groups: list[list[dict[str, Any]]] = []
    for word in words:
        previous = groups[-1][-1] if groups else None
        gap = word["start_ms"] - previous["start_ms"] if previous else None
        if not groups or gap > max_gap_ms or re.search(r"[。！？!?；;]$", previous["text"]):
            groups.append([word])
        else:
            groups[-1].append(word)
    result = []
    for group_index, group in enumerate(groups):
        text = "".join(w["text"] for w in group).strip()
        if text:
            next_start = groups[group_index + 1][0]["start_ms"] if group_index + 1 < len(groups) else None
            end_ms = group[-1]["end_ms"]
            if end_ms is not None:
                timing_basis = "platform_endMs" if group[-1]["source_end_ms"] is not None else "platform_durationMs"
            else:
                timing_basis = "next_paragraph_startMs" if next_start is not None and next_start > group[-1]["start_ms"] else "unknown_final_end"
            if end_ms is None:
                # The public upstream parser documents only startMs/text. Use the
                # next paragraph anchor as an exclusive boundary where available;
                # retain a point time for the final paragraph instead of inventing duration.
                end_ms = next_start if next_start is not None and next_start > group[-1]["start_ms"] else group[-1]["start_ms"]
            result.append({"id": f"seg-{len(result)+1:05d}", "start_ms": group[0]["start_ms"],
                           "end_ms": end_ms, "text": text,
                           "timing_basis": {"start": "platform_startMs", "end": timing_basis}})
    return result


def _decode_bounded_payload(raw: bytes, content_encoding: str, limit: int) -> bytes:
    """Decode CDN gzip/deflate without allowing decompression to exceed limit."""
    encoding = (content_encoding or "").lower()
    if raw.startswith(b"\x1f\x8b") or "gzip" in encoding:
        window = 16 + zlib.MAX_WBITS
    elif "deflate" in encoding:
        window = zlib.MAX_WBITS
    else:
        if len(raw) > limit:
            raise ProcessingError("Transcript payload exceeds configured size limit.")
        return raw
    try:
        decoder = zlib.decompressobj(window)
        decoded = decoder.decompress(raw, limit + 1)
        if len(decoded) > limit or decoder.unconsumed_tail:
            raise ProcessingError("Decompressed transcript exceeds configured size limit.")
        decoded += decoder.flush(limit + 1 - len(decoded))
    except zlib.error as e:
        raise ProcessingError("Transcript CDN returned invalid compressed data.") from e
    if len(decoded) > limit:
        raise ProcessingError("Decompressed transcript exceeds configured size limit.")
    if not decoder.eof:
        raise ProcessingError("Transcript CDN compressed response was incomplete.")
    return decoded


def fetch_official_transcript(episode_id: str, url: str, access_token: str) -> tuple[list[dict[str, Any]], bytes, str]:
    """Read one account-authorized official transcript; never persist or print credentials."""
    validate_episode_id(episode_id)
    if not access_token or "\n" in access_token or "\r" in access_token:
        raise ProcessingError("XIAOYUZHOU_ACCESS_TOKEN is missing or malformed.")
    episode, page_eid, _ = fetch_episode(url)
    if page_eid != episode_id:
        raise ProcessingError("Episode URL ID does not match requested transcript ID.")
    meta = episode_metadata(episode)
    api_base = f"https://{XIAOYUZHOU_API_HOST}"
    api_headers = {"User-Agent": "Xiaoyuzhou/2.99.1(android 28)", "os": "android", "os-version": "28",
                   "manufacturer": "Xiaomi", "model": "MI 6", "applicationid": "app.podcast.cosmos",
                   "app-version": "2.99.1", "app-buildno": "1362", "content-type": "application/json;charset=utf-8",
                   "x-jike-access-token": access_token}
    query = urllib.parse.urlencode({"eid": episode_id})
    _, _, detail_body, _ = _request(f"{api_base}/v1/episode/get?{query}", limit=MAX_PAGE_BYTES,
                                    allow_hosts={XIAOYUZHOU_API_HOST}, headers=api_headers,
                                    redact_error_body=True)
    try:
        detail = json.loads(detail_body or b"{}").get("data", {})
        detail_meta = episode_metadata(detail)
        media_id = detail_meta.get("media_id") or meta.get("media_id")
    except (json.JSONDecodeError, AttributeError) as e:
        raise ProcessingError("Authenticated episode detail did not contain readable media metadata.") from e
    if not media_id:
        raise ProcessingError("Episode has no platform transcript media ID; official transcript is unavailable.")
    payload = json.dumps({"eid": episode_id, "mediaId": media_id}, separators=(",", ":")).encode()
    _, _, response, _ = _request(f"{api_base}/v1/episode-transcript/get", limit=MAX_PAGE_BYTES,
                                 allow_hosts={XIAOYUZHOU_API_HOST}, headers=api_headers, body=payload,
                                 method="POST", redact_error_body=True)
    try:
        wrapped = json.loads(response or b"{}")
        result = wrapped.get("data") or {}
        if isinstance(result.get("data"), dict):
            result = result["data"]
        transcript_url = result.get("transcriptUrl")
    except (json.JSONDecodeError, AttributeError) as e:
        raise ProcessingError("Official transcript endpoint returned an unexpected response.") from e
    if not isinstance(transcript_url, str):
        raise ProcessingError("Official transcript is unavailable for this episode (no transcriptUrl returned).")
    parsed_url = urllib.parse.urlsplit(transcript_url)
    if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.port not in (None, 443):
        raise ProcessingError("Official transcript CDN URL failed HTTPS validation.")
    cdn_headers = {"User-Agent": "Xiaoyuzhou/2.99.1(android 28)", "Accept-Encoding": "identity"}
    _, cdn_response_headers, raw, _ = _request(transcript_url, limit=MAX_PAGE_BYTES,
                                               allow_hosts={parsed_url.hostname.lower()}, headers=cdn_headers,
                                               redact_error_body=True)
    raw = _decode_bounded_payload(raw or b"", cdn_response_headers.get("content-encoding", ""), MAX_PAGE_BYTES)
    try:
        source_doc = json.loads(raw or b"null")
    except json.JSONDecodeError as e:
        raise ProcessingError("Official transcript CDN response was not JSON.") from e
    return parse_platform_transcript(source_doc), raw, media_id


def login_for_one_transcript() -> str:
    """Perform user-initiated SMS login in memory; never persist auth material."""
    if not sys.stdin.isatty():
        raise ProcessingError("SMS login requires an interactive local terminal.")
    phone = getpass.getpass("Your Xiaoyuzhou account phone number (hidden): ").strip()
    if not phone or len(phone) > 40 or any(ord(c) < 32 for c in phone):
        raise ProcessingError("Phone number is missing or malformed.")
    area_code = input("Country/area code [+86]: ").strip() or "+86"
    if not re.fullmatch(r"\+[0-9]{1,4}", area_code):
        raise ProcessingError("Country/area code must look like +86.")
    confirmation = input("Send one Xiaoyuzhou verification SMS to this number? [y/N]: ").strip().lower()
    if confirmation != "y":
        raise ProcessingError("SMS login cancelled; no message was sent.")
    base = f"https://{XIAOYUZHOU_AUTH_HOST}"
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
               "Origin": "https://podcaster.xiaoyuzhoufm.com", "Referer": "https://podcaster.xiaoyuzhoufm.com/",
               "Content-Type": "application/json;charset=UTF-8", "Accept": "application/json, text/plain, */*"}
    phone_payload = json.dumps({"mobilePhoneNumber": phone, "areaCode": area_code}, separators=(",", ":")).encode()
    _request(f"{base}/v1/auth/send-code", limit=MAX_PAGE_BYTES,
             allow_hosts={XIAOYUZHOU_AUTH_HOST}, headers=headers, method="POST", body=phone_payload,
             redact_error_body=True, safe_provider_error_code=True,
             redact_values=(phone, area_code))
    code = getpass.getpass("SMS verification code (hidden; not saved): ").strip()
    if not code or len(code) > 32 or any(ord(c) < 32 for c in code):
        raise ProcessingError("Verification code is missing or malformed.")
    login_payload = json.dumps({"areaCode": area_code, "verifyCode": code,
                                "mobilePhoneNumber": phone}, separators=(",", ":")).encode()
    _, response_headers, _, _ = _request(f"{base}/v1/auth/login-with-sms", limit=MAX_PAGE_BYTES,
                                         allow_hosts={XIAOYUZHOU_AUTH_HOST}, headers=headers,
                                         method="POST", body=login_payload, redact_error_body=True)
    token = response_headers.get("x-jike-access-token", "")
    if not token or "\n" in token or "\r" in token:
        raise ProcessingError("SMS login response did not include a usable access token; no credential was saved.")
    return token


def safe_extension(url: str, mime: str) -> str:
    ext = Path(urllib.parse.urlsplit(url).path).suffix.lower()
    if ext in {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wav", ".mp4", ".webm"}:
        return ext
    return {"audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/aac": ".aac", "audio/ogg": ".ogg", "audio/opus": ".opus", "audio/flac": ".flac", "audio/wav": ".wav", "audio/x-wav": ".wav"}.get(mime.split(";", 1)[0].strip().lower(), ".audio")


def download_audio(url: str, data_root: Path, episode_id: str, limit: int = MAX_AUDIO_BYTES) -> tuple[Path, str, str]:
    data_root = data_root.resolve()
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not u.hostname:
        raise ProcessingError("Audio enclosure must use HTTPS.")
    dest_dir = data_root / "imports" / "podcast" / "audio"
    _safe_relative(dest_dir, data_root)
    dest_dir.mkdir(parents=True, exist_ok=True)
    part = dest_dir / f".{episode_id}.part"
    state = dest_dir / f".{episode_id}.part.json"
    _safe_relative(part, data_root)
    _safe_relative(state, data_root)
    offset = 0
    old_state: dict[str, Any] = {}
    if part.exists() and state.exists():
        try:
            old_state = json.loads(state.read_text(encoding="utf-8"))
            etag = old_state.get("etag")
            validator = (etag if etag and not etag.strip().lower().startswith("w/") else None) or old_state.get("last_modified")
            if old_state.get("url") == url and validator and part.stat().st_size <= limit:
                offset = part.stat().st_size
            else:
                part.unlink(missing_ok=True)
                state.unlink(missing_ok=True)
        except (OSError, json.JSONDecodeError):
            part.unlink(missing_ok=True)
            state.unlink(missing_ok=True)
    def save_validator(response_headers: dict[str, str]) -> None:
        etag = response_headers.get("etag")
        prior = {"url": url, "saved_at": utc_now(), "etag": etag if etag and not etag.strip().lower().startswith("w/") else None,
                 "last_modified": response_headers.get("last-modified")}
        _write_atomic(state, json.dumps(prior, sort_keys=True).encode())
    headers: dict[str, str] = {}
    final_url = url
    while True:
        request_headers: dict[str, str] = {}
        if offset:
            validator = (old_state.get("etag") if old_state.get("etag") and not old_state["etag"].strip().lower().startswith("w/") else None) or old_state.get("last_modified")
            if not validator:
                raise ProcessingError("Cannot safely continue partial audio without a stable validator; partial bytes retained.")
            request_headers["If-Range"] = validator
        mode = "ab" if offset else "wb"
        with part.open(mode) as sink:
            status, headers, _, final_url = _request(url, limit=limit, sink=sink, resume_at=offset,
                                                      headers=request_headers, on_headers=save_validator)
        mime = headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if not (mime.startswith("audio/") or mime in {"application/octet-stream", "application/ogg"}):
            part.unlink(missing_ok=True); state.unlink(missing_ok=True)
            raise ProcessingError(f"Enclosure returned non-audio MIME type: {mime or 'missing'}")
        if status == 206:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", headers.get("content-range", ""))
            if not match or int(match[1]) != offset:
                raise ProcessingError("Invalid partial range; partial bytes retained.")
            start, end, total = map(int, match.groups())
            if part.stat().st_size != end + 1:
                raise ProcessingError("Partial audio size does not match Content-Range; partial bytes retained.")
            if end + 1 < total:
                if total > limit:
                    raise ProcessingError(f"Partial response total exceeds configured limit ({limit} bytes).")
                new_etag = headers.get("etag")
                new_validator = (new_etag if new_etag and not new_etag.strip().lower().startswith("w/") else None) or headers.get("last-modified")
                prior_validator = (old_state.get("etag") if old_state.get("etag") and not old_state["etag"].strip().lower().startswith("w/") else None) or old_state.get("last_modified")
                if not new_validator or (prior_validator and new_validator != prior_validator):
                    raise ProcessingError("Incomplete range lacks the same stable validator; partial bytes retained.")
                old_state = {"url": url, "etag": new_etag if new_etag and not new_etag.strip().lower().startswith("w/") else None,
                             "last_modified": headers.get("last-modified"), "total": total}
                offset = part.stat().st_size
                continue
            if part.stat().st_size != total:
                raise ProcessingError("Partial audio did not reach declared total; partial bytes retained.")
        elif headers.get("content-length", "").isdigit() and part.stat().st_size != int(headers["content-length"]):
            raise ProcessingError("Downloaded audio does not match declared Content-Length; partial bytes retained.")
        break
    if part.stat().st_size == 0:
        raise ProcessingError("Audio response was empty.")
    digest = sha256_file(part)
    ext = safe_extension(final_url, mime)
    final = dest_dir / f"{digest}{ext}"
    _safe_relative(final, data_root)
    if final.is_symlink():
        raise ProcessingError("Hash-addressed final audio path cannot be a symlink.")
    if final.exists():
        if sha256_file(final) != digest:
            raise ProcessingError("Hash-addressed audio path exists with mismatching bytes.")
        part.unlink()
    else:
        os.replace(part, final)
    state.unlink(missing_ok=True)
    return final, digest, mime


def _tool_version(exe: str) -> str:
    try:
        p = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10)
        return (p.stdout + p.stderr).strip().splitlines()[0][:300]
    except (OSError, subprocess.SubprocessError):
        return "version-unknown"


def _resolve_tool(exe: str, name: str) -> str:
    if shutil.which(exe) or Path(exe).is_file():
        return exe
    base = PODCAST_ROOT / ".tools"
    if name == "ffmpeg":
        local = base / "python" / "imageio_ffmpeg" / "binaries"
        candidates = sorted(local.glob("ffmpeg-*"))
    else:
        candidates = [base / "build" / "whisper" / "bin" / "whisper-cli"]
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return exe


def _timestamp_ms(value: Any) -> int:
    if isinstance(value, (int, float)):
        # whisper.cpp JSON uses integer milliseconds in offsets and seconds in timestamps.
        return max(0, int(value))
    if not isinstance(value, str):
        return 0
    value = value.strip().replace(",", ".")
    try:
        parts = value.split(":")
        sec = float(parts[-1])
        if len(parts) > 1:
            sec += int(parts[-2]) * 60
        if len(parts) > 2:
            sec += int(parts[-3]) * 3600
        return max(0, int(sec * 1000))
    except (ValueError, IndexError):
        return 0


def parse_whisper_json(data: dict[str, Any]) -> list[dict[str, Any]]:
    rows = data.get("transcription", data.get("segments", []))
    if not isinstance(rows, list):
        raise ProcessingError("whisper.cpp JSON has no segment array.")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        offsets = row.get("offsets", {})
        times = row.get("timestamps", {})
        start = offsets.get("from") if isinstance(offsets, dict) else None
        end = offsets.get("to") if isinstance(offsets, dict) else None
        if start is None:
            start = times.get("from") if isinstance(times, dict) else row.get("start", 0)
            start = _timestamp_ms(start) if isinstance(start, str) else int(float(start or 0) * 1000)
        if end is None:
            end = times.get("to") if isinstance(times, dict) else row.get("end", start)
            end = _timestamp_ms(end) if isinstance(end, str) else int(float(end or 0) * 1000)
        text = str(row.get("text", "")).strip()
        if text:
            result.append({"id": f"seg-{len(result)+1:05d}", "start_ms": int(start), "end_ms": max(int(start), int(end)), "text": text})
    return result


def transcribe(audio: Path, model: Path, out_dir: Path, ffmpeg: str, whisper: str,
               language: str = "auto", use_gpu: bool = False,
               provenance_out: dict[str, Any] | None = None, timeout_seconds: int = 1800, max_duration_ms: int | None = None,
               on_progress: Any = None) -> tuple[list[dict[str, Any]], str]:
    _assert_no_symlink_path(audio)
    _assert_no_symlink_path(model)
    _assert_no_symlink_path(out_dir)
    ffmpeg = _resolve_tool(ffmpeg, "ffmpeg")
    whisper = _resolve_tool(whisper, "whisper")
    for exe in (ffmpeg, whisper):
        if not shutil.which(exe) and not Path(exe).is_file():
            raise ProcessingError(f"Required local executable not found: {exe}")
    if not model.is_file():
        raise ProcessingError(f"Whisper model file not found: {model}")
    out_dir.mkdir(parents=True, exist_ok=True)
    _assert_no_symlink_path(out_dir)
    started_at = utc_now()
    started_clock = time.monotonic()
    import fcntl
    import wave
    lock_path = out_dir.parent / '.asr.lock'
    _assert_no_symlink_path(lock_path)
    lock = lock_path.open('a+b')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise ProcessingError('Local ASR is busy; no second ASR started.')
    with lock, tempfile.TemporaryDirectory(prefix=".transcribe-", dir=out_dir) as td:
        work = Path(td)
        _assert_no_symlink_path(work)
        wav = work / "input.16k-mono.wav"
        prefix = work / "whisper-output"
        convert = subprocess.run([ffmpeg, "-nostdin", "-n", "-i", str(audio), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], capture_output=True, text=True, timeout=min(120, timeout_seconds), pass_fds=(lock.fileno(),))
        if convert.returncode or not wav.is_file() or wav.is_symlink():
            raise ProcessingError(f"ffmpeg conversion failed or produced an unsafe output: {(convert.stderr or '')[-1000:]}")
        with wave.open(str(wav), 'rb') as decoded:
            duration_ms = round(decoded.getnframes() * 1000 / decoded.getframerate())
        if max_duration_ms is not None and duration_ms > max_duration_ms:
            raise ProcessingError('Decoded PCM exceeds approved duration; ASR not started.')
        remaining = timeout_seconds - (time.monotonic() - started_clock)
        if remaining <= 0:
            raise ProcessingError('ASR time budget exhausted during decoding.')
        command = [whisper, "-m", str(model), "-f", str(wav), "-oj", "-osrt", "-of", str(prefix), "-l", language]
        if not use_gpu:
            command.append("-ng")
        if on_progress is None:
            run = subprocess.run(command, capture_output=True, text=True, timeout=remaining, pass_fds=(lock.fileno(),))
            returncode, stderr_text = run.returncode, run.stderr or ''
        else:
            # 12-09: whisper.cpp's own progress (-pp, printed on stderr) is passed to the caller so the
            # Reader can show how far the transcription is. Output files and the parsed result are unchanged.
            returncode, stderr_text = _run_with_progress(command + ["-pp"], remaining, lock.fileno(), on_progress)
        if returncode:
            raise ProcessingError(f"whisper.cpp failed: {stderr_text[-1000:]}")
        json_path = Path(str(prefix) + ".json")
        _assert_no_symlink_path(json_path)
        if not json_path.is_file():
            raise ProcessingError("whisper.cpp succeeded but produced no JSON output.")
        raw_json = json_path.read_bytes()
        parsed = parse_whisper_json(json.loads(raw_json))
        raw_hash = sha256_bytes(raw_json)
        raw_path = out_dir / f"asr-raw-{raw_hash}.json"
        _write_immutable(raw_path, raw_json)
    provenance = {"tool": "whisper.cpp", "tool_version": _tool_version(whisper),
                  "model_sha256": sha256_file(model), "model_name": model.name,
                  "audio_sha256": sha256_file(audio), "ffmpeg_version": _tool_version(ffmpeg),
                  "language": language, "gpu_requested": use_gpu, "duration_ms": duration_ms,
                  "asr_command": command, "timeout_seconds": timeout_seconds,
                  "started_at": started_at, "completed_at": utc_now(),
                  "processing_seconds": round(time.monotonic() - started_clock, 3),
                  "raw_asr_sha256": raw_hash, "raw_asr_filename": raw_path.name}
    _write_immutable(out_dir / f"asr-provenance-{raw_hash}-{uuid.uuid4().hex}.json",
                     (json.dumps(provenance, ensure_ascii=False, indent=2) + "\n").encode())
    if provenance_out is not None:
        provenance_out.update(provenance)
    version = f"whisper.cpp:{_tool_version(whisper)};model_sha256:{sha256_file(model)};ffmpeg:{_tool_version(ffmpeg)}"
    return parsed, version


_PROGRESS_RE = re.compile(r"progress\s*=\s*(\d{1,3})\s*%")


def _run_with_progress(command: list[str], timeout: float, keep_fd: int, on_progress: Any) -> tuple[int, str]:
    """Run whisper.cpp, read stderr line by line, report each new progress percentage (0-100)."""
    import threading
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, pass_fds=(keep_fd,))
    tail: list[str] = []
    out: list[str] = []

    def read_err() -> None:
        last = -1
        for line in proc.stderr:  # type: ignore[union-attr]
            tail.append(line)
            del tail[:-200]
            m = _PROGRESS_RE.search(line)
            if m:
                value = min(100, int(m.group(1)))
                if value > last:
                    last = value
                    try:
                        on_progress(value)
                    except Exception:
                        pass  # progress display must never break the transcription

    def read_out() -> None:
        for line in proc.stdout:  # type: ignore[union-attr]
            out.append(line)
            del out[:-50]

    readers = [threading.Thread(target=read_err, daemon=True), threading.Thread(target=read_out, daemon=True)]
    for t in readers:
        t.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise
    finally:
        for t in readers:
            t.join(timeout=5)
    return proc.returncode, "".join(tail)


def _write_immutable(path: Path, data: bytes) -> None:
    """Atomically publish once without replacing existing derivatives, even on races."""
    _assert_no_symlink_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _assert_no_symlink_path(path)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temp.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temp, path)
        except FileExistsError:
            _assert_no_symlink_path(path)
            if path.read_bytes() != data:
                raise ProcessingError("Immutable artifact exists with different bytes; refusing overwrite.")
    finally:
        temp.unlink(missing_ok=True)


def _write_atomic(path: Path, data: bytes) -> None:
    _assert_no_symlink_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _assert_no_symlink_path(path)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with temp.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def _assert_no_symlink_path(path: Path) -> None:
    lexical = Path(os.path.abspath(path))
    for node in (lexical, *lexical.parents):
        # macOS exposes temp roots through the conventional /var and /tmp aliases.
        # Check every caller-controlled component while treating those OS aliases as anchors.
        if node in (Path("/var"), Path("/tmp")):
            break
        if node.is_symlink():
            raise ProcessingError(f"Symlink in write or tool path is not allowed: {node}")


def _safe_relative(path: Path, root: Path) -> str:
    if root.is_symlink():
        raise ProcessingError("private-data root cannot be a symlink.")
    lexical_root = root.absolute()
    lexical_path = path.absolute()
    try:
        rel = lexical_path.relative_to(lexical_root)
    except ValueError as e:
        raise ProcessingError("Artifact path escapes the selected private-data root.") from e
    if any(p == ".." for p in rel.parts):
        raise ProcessingError("Traversal in artifact path.")
    probe = lexical_root
    for part in rel.parts:
        probe = probe / part
        if probe.is_symlink():
            raise ProcessingError("Symlinks are not allowed in exported artifact paths.")
    if not lexical_path.resolve().is_relative_to(root.resolve()):
        raise ProcessingError("Artifact path resolves outside the selected private-data root.")
    return rel.as_posix()


def _read_transcript(path: Path) -> dict[str, Any]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    segs = doc.get("segments")
    if not isinstance(segs, list):
        raise ProcessingError(f"Invalid transcript {path}")
    return doc


def _transcript_text(segs: list[dict[str, Any]]) -> str:
    return "\n".join(s["text"].strip() for s in segs if str(s.get("text", "")).strip())


def _make_item(episode_id: str, title: str, url: str, published_at: str | None,
               data_root: Path, audio_path: Path | None, audio_hash: str | None,
               duration_ms: int | None, transcript: dict[str, Any] | None,
               *, is_fixture: bool, description: str = "") -> dict[str, Any]:
    raw_segs = transcript.get("segments", []) if transcript else []
    tiny_blocked = bool(transcript and (
        transcript.get("quality_blocked") is True
        or transcript.get("source_model_sha256") == TINY_MODEL_SHA256
        or f"model_sha256:{TINY_MODEL_SHA256}" in str(transcript.get("version", ""))
    ))
    # Keep low-quality machine text in the private version archive only. It must
    # not become the current Workspace transcript or generate fragment candidates.
    segs = [] if tiny_blocked else raw_segs
    current_transcript = None if tiny_blocked else transcript
    text = _transcript_text(segs) if segs else description.strip()
    content_hash = sha256_bytes(text.encode("utf-8"))
    evidence = []
    if audio_path and audio_hash and not is_fixture:
        for seg in segs:
            if seg["start_ms"] < seg["end_ms"]:
                evidence.append({"id": f"audio-{seg['id']}", "kind": "audio", "content_sha256": audio_hash,
                                 "locator": {"segment_id": seg["id"], "start_ms": seg["start_ms"], "end_ms": seg["end_ms"]}})
    access = "full" if audio_path and segs else ("metadata_only" if not audio_path else "partial")
    limitations = []
    if not audio_path:
        limitations.append("Audio has not been downloaded.")
    if audio_path and not segs:
        limitations.append("Transcript is unavailable; no audio evidence was fabricated.")
    if audio_path and duration_ms is None:
        limitations.append("Audio duration is unknown; ContentItem v1 requires an integer duration_ms field, so 0 is used as an unknown sentinel.")
    if is_fixture:
        limitations.append("Synthetic demo fixture; not user evidence and not an ASR result.")
    if transcript and transcript.get("corrections"):
        limitations.append("Transcript contains human correction lineage; source ASR version is retained separately.")
    if tiny_blocked:
        limitations.append("Quality gate blocked the bundled 80 MB tiny-model transcript after poor Chinese sample quality; its immutable raw transcript remains in podcast-work and is omitted from this current export pending a better source.")
    elif transcript and str(transcript.get("version", "")).startswith("whisper.cpp:"):
        limitations.append("ASR transcript is machine-generated and unreviewed; do not treat it as an accurate or user-accepted transcript until checked against audio.")
    elif transcript and transcript.get("origin") == "xiaoyuzhou_official_transcript":
        limitations.append("Official Xiaoyuzhou transcript is platform-generated and unreviewed; raw word timestamps are preserved in the source artifact. Paragraph ends derived from the next paragraph start are navigation bounds, not measured word durations; the final start-only paragraph has no audio evidence interval. It does not create insight claims.")
    untimed_count = sum(1 for s in segs if s["start_ms"] >= s["end_ms"])
    if untimed_count:
        limitations.append(f"{untimed_count} transcript segment(s) have zero-length or invalid timing and are retained as text only; no audio evidence interval or candidate evidence reference is generated for them.")
    access_reason = ("现有中文 tiny 转写质量不合格，历史稿已保留；当前仅显示节目简介与原音，逐字稿待恢复。"
                     if tiny_blocked else "Local public metadata/audio/transcript acquisition state.")
    item: dict[str, Any] = {
        "schema_version": "1.0", "id": f"xiaoyuzhou-{episode_id}", "kind": "episode", "title": title or "Untitled episode",
        "source": {"system": "Xiaoyuzhou", "name": "小宇宙", "url": url, "published_at": published_at,
                   "captured_at": utc_now(), "record_id": episode_id},
        "access": {"status": access, "reason": access_reason},
        "content": {"text": text, "sha256": content_hash}, "evidence": evidence,
        "recommendation": {"priority": "CANNOT_ASSESS", "reasons": ["No user review has been recorded."],
                           "evidence_ids": [], "method": "No automated recommendation; workspace review owns this judgment."},
        "processing": {"status": "partial" if tiny_blocked else ("complete" if audio_path and segs else ("pending" if not audio_path else "partial")),
                       "limitations": limitations, "is_fixture": is_fixture},
        "candidates": [],
    }
    if audio_path and audio_hash:
        item["audio"] = {"path": _safe_relative(audio_path, data_root), "sha256": audio_hash, "duration_ms": duration_ms or 0}
    if current_transcript:
        item["transcript"] = {"version": current_transcript["version"], "parent": current_transcript.get("parent"),
                              "origin": current_transcript.get("origin", "local_machine_transcription"),
                              "source_transcript_sha256": current_transcript.get("source_transcript_sha256"),
                              "corrections": current_transcript.get("corrections", []), "segments": segs}
        # Producer transcripts are source material; insight claims require a
        # separate evidence-based interpretation and must not be made per segment.
        item["candidates"] = []
    return item


def _validate_item(item: dict[str, Any], data_root: Path) -> None:
    required = {"schema_version", "id", "kind", "title", "source", "access", "content", "evidence", "recommendation", "processing"}
    if required - item.keys() or item["schema_version"] != "1.0" or item["kind"] != "episode":
        raise ProcessingError("Generated ContentItem is missing required v1 fields.")
    if sha256_bytes(item["content"]["text"].encode()) != item["content"]["sha256"]:
        raise ProcessingError("Content text hash mismatch.")
    audio = item.get("audio")
    if audio:
        lexical = data_root / audio["path"]
        p = lexical.resolve()
        try:
            _safe_relative(lexical, data_root)
        except ProcessingError as e:
            raise ProcessingError("Export audio path did not validate inside private-data.") from e
        if ".." in Path(audio["path"]).parts or not p.is_relative_to(data_root.resolve()) or not p.is_file() or sha256_file(p) != audio["sha256"]:
            raise ProcessingError("Export audio path/hash did not validate inside private-data.")
    segmap = {s["id"]: s for s in item.get("transcript", {}).get("segments", [])}
    for e in item["evidence"]:
        if e["kind"] == "text":
            # Show-notes paragraphs of a metadata-only import; they point into content.text, never into audio.
            a, b = e["locator"].get("start"), e["locator"].get("end")
            if item.get("transcript") or not (isinstance(a, int) and isinstance(b, int) and 0 <= a < b <= len(item["content"]["text"])) \
                    or e["content_sha256"] != item["content"]["sha256"]:
                raise ProcessingError("Text evidence does not point into the stored description.")
            continue
        if e["kind"] != "audio" or not audio or e["content_sha256"] != audio["sha256"]:
            raise ProcessingError("Audio evidence does not bind to the exported audio hash.")
        loc = e["locator"]
        seg = segmap.get(loc.get("segment_id"))
        if not seg or seg["start_ms"] >= seg["end_ms"] or (loc.get("start_ms"), loc.get("end_ms")) != (seg["start_ms"], seg["end_ms"]):
            raise ProcessingError("Audio evidence segment/time locator does not match a transcript segment.")


def export_item(item: dict[str, Any], data_root: Path, episode_id: str) -> Path:
    validate_episode_id(episode_id)
    _validate_item(item, data_root)
    source = dict(item["source"])
    source.pop("captured_at", None)
    revision_material = {"id": item["id"], "title": item["title"], "source": source,
                         "access": item["access"], "content": item["content"], "audio": item.get("audio"),
                         "transcript": item.get("transcript"), "processing": item["processing"]}
    revision = sha256_bytes(json.dumps(revision_material, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())[:16]
    out = data_root / "imports" / "podcast" / f"xiaoyuzhou-{episode_id}-{revision}.json"
    _safe_relative(out.parent, data_root)
    _safe_relative(out, data_root)
    if out.exists():
        existing = json.loads(out.read_text(encoding="utf-8"))
        existing_source = dict(existing.get("source", {})); existing_source.pop("captured_at", None)
        existing_material = {"id": existing.get("id"), "title": existing.get("title"), "source": existing_source,
                             "access": existing.get("access"), "content": existing.get("content"), "audio": existing.get("audio"),
                             "transcript": existing.get("transcript"), "processing": existing.get("processing")}
        if existing_material != revision_material:
            raise ProcessingError("Revision hash path already exists with different content; refusing to overwrite.")
        return out
    _write_atomic(out, (json.dumps(item, ensure_ascii=False, indent=2) + "\n").encode())
    project = str(APP_ROOT)
    if project not in sys.path:
        sys.path.insert(0, project)
    from storage.library import sync_revision
    sync_revision(data_root, out)
    return out


def _find_latest_transcript(work_dir: Path) -> Path | None:
    files = sorted(work_dir.glob("transcript-v*.json"), key=lambda p: int(re.search(r"v(\d+)", p.name).group(1)))
    return files[-1] if files else None


def _version_transcript(work_dir: Path, segments: list[dict[str, Any]], version: str,
                        parent: str | None = None, correction: dict[str, Any] | None = None,
                        audio_sha256: str | None = None, *, origin: str = "local_machine_transcription",
                        source_transcript_sha256: str | None = None) -> Path:
    _assert_no_symlink_path(work_dir)
    latest = _find_latest_transcript(work_dir)
    n = 1 if latest is None else int(re.search(r"v(\d+)", latest.name).group(1)) + 1
    model_match = re.search(r"model_sha256:([0-9a-f]{64})", version)
    source_model_sha256 = model_match.group(1) if model_match else None
    quality_blocked = source_model_sha256 == TINY_MODEL_SHA256
    doc = {"version": version, "version_number": n, "parent": parent, "created_at": utc_now(), "segments": segments,
           "audio_sha256": audio_sha256, "origin": origin,
           "source_transcript_sha256": source_transcript_sha256,
           "source_model_sha256": source_model_sha256, "quality_blocked": quality_blocked,
           "corrections": []}
    if parent:
        if not re.fullmatch(r"transcript-v\d{3,}\.json", parent):
            raise ProcessingError("Transcript parent filename is invalid.")
        parent_path = work_dir / parent
        _assert_no_symlink_path(parent_path)
        if not parent_path.is_file():
            raise ProcessingError("Transcript parent version is missing.")
        old = _read_transcript(parent_path)
        if audio_sha256 is None or old.get("audio_sha256") != audio_sha256:
            raise ProcessingError("Transcript parent is bound to a different audio hash.")
        doc["corrections"] = list(old.get("corrections", []))
        inherited_model = old.get("source_model_sha256")
        if inherited_model is None:
            old_match = re.search(r"model_sha256:([0-9a-f]{64})", str(old.get("version", "")))
            inherited_model = old_match.group(1) if old_match else None
        if inherited_model:
            doc["source_model_sha256"] = inherited_model
        doc["quality_blocked"] = (old.get("quality_blocked") is True
                                  or inherited_model == TINY_MODEL_SHA256
                                  or f"model_sha256:{TINY_MODEL_SHA256}" in str(old.get("version", "")))
    if correction:
        doc["corrections"].append(correction)
    path = work_dir / f"transcript-v{n:03d}.json"
    _write_immutable(path, (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode())
    srt_rows = []
    md_rows = [f"# Transcript v{n:03d}", "", f"- Version: `{version}`", f"- Parent: `{parent or 'none'}`",
               f"- Created: {doc['created_at']}", "", "## Segments", ""]
    for i, seg in enumerate(segments, 1):
        def srt_time(ms: int) -> str:
            hh, rem = divmod(ms, 3_600_000); mm, rem = divmod(rem, 60_000); ss, milli = divmod(rem, 1000)
            return f"{hh:02d}:{mm:02d}:{ss:02d},{milli:03d}"
        srt_rows.extend([str(i), f"{srt_time(seg['start_ms'])} --> {srt_time(seg['end_ms'])}", seg["text"], ""])
        md_rows.append(f"- `{srt_time(seg['start_ms'])}–{srt_time(seg['end_ms'])}` ({seg['id']}): {seg['text']}")
    _write_immutable(work_dir / f"transcript-v{n:03d}.srt", ("\n".join(srt_rows) + "\n").encode())
    _write_immutable(work_dir / f"transcript-v{n:03d}.md", ("\n".join(md_rows) + "\n").encode())
    return path


def _duration_ms(path: Path, ffmpeg: str) -> int | None:
    # Duration is derived from local decoder output; unknown remains null to caller.
    try:
        p = subprocess.run([ffmpeg, "-i", str(path), "-f", "null", "-"], capture_output=True, text=True, timeout=60)
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
        if m:
            return int((int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])) * 1000)
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def run_demo(data_root: Path) -> Path:
    episode_id = "demo-synthetic-0001"
    validate_episode_id(episode_id)
    url = "https://www.xiaoyuzhoufm.com/episode/demo-synthetic-0001"
    # Deterministic WAV silence is only a local UI fixture; it must never be described as ASR.
    import wave
    audio_dir = data_root / "imports" / "podcast" / "audio"
    _safe_relative(audio_dir, data_root)
    audio_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".demo-synthetic-0001-", suffix=".tmp.wav", dir=audio_dir, delete=False) as raw:
        temp_audio = Path(raw.name)
        _assert_no_symlink_path(temp_audio)
        with wave.open(raw, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\0\0" * 16000)
        raw.flush(); os.fsync(raw.fileno())
    digest = sha256_file(temp_audio)
    audio = audio_dir / f"{digest}.wav"
    _safe_relative(audio, data_root)
    if audio.exists():
        temp_audio.unlink()
    else:
        os.replace(temp_audio, audio)
    transcript = {"version": "synthetic-demo-fixture:v1", "version_number": 1, "created_at": utc_now(),
                  "segments": [{"id": "seg-demo-1", "start_ms": 0, "end_ms": 1000,
                                "text": "[SYNTHETIC UI FIXTURE] No speech is present in this generated tone/silence audio."}], "corrections": []}
    item = _make_item(episode_id, "Synthetic podcast fixture", url, None, data_root, audio, digest, 1000,
                      transcript, is_fixture=True)
    out = export_item(item, data_root, episode_id)
    work_dir = data_root / "podcast-work" / episode_id
    _safe_relative(work_dir, data_root)
    existing_transcript = _find_latest_transcript(work_dir)
    if existing_transcript:
        _safe_relative(existing_transcript, data_root)
        previous = _read_transcript(existing_transcript)
        if previous.get("audio_sha256") != digest:
            existing_transcript = None
    _version_transcript(work_dir, transcript["segments"], transcript["version"],
                        existing_transcript.name if existing_transcript else None, audio_sha256=digest)
    _write_atomic(work_dir / "episode.json",
                  (json.dumps({"title": "Synthetic podcast fixture", "url": url, "published_at": None,
                               "description": "", "audio_relative_path": _safe_relative(audio, data_root),
                               "audio_sha256": digest, "duration_ms": 1000, "is_fixture": True,
                               "metadata_captured_at": utc_now()}, ensure_ascii=False, indent=2) + "\n").encode())
    return out


def run_asr_smoke() -> dict[str, Any]:
    base = PODCAST_ROOT / ".tools"
    sample = base / "src" / "whisper.cpp-0c7be696371069e0baa2515ed7aa08d5a5473aa6" / "samples" / "jfk.wav"
    model = base / "models" / "ggml-tiny.bin"
    out_dir = base / "smoke-output"
    if not sample.is_file():
        raise ProcessingError("ASR smoke sample is missing; install the pinned whisper.cpp source tar under .tools/src first.")
    if not model.is_file():
        raise ProcessingError("ASR smoke model is missing; place a local multilingual ggml model at .tools/models/ggml-tiny.bin.")
    segments, version = transcribe(sample, model, out_dir, "ffmpeg", "whisper-cli", "en")
    latest = _find_latest_transcript(out_dir)
    transcript = _version_transcript(out_dir, segments, version, latest.name if latest else None)
    return {"label": "PUBLIC WHISPER.CPP TEST SAMPLE; TECHNICAL ASR SMOKE ONLY; NOT USER EPISODE EVIDENCE",
            "sample": str(sample.relative_to(PODCAST_ROOT)),
            "model_sha256": sha256_file(model), "version": version,
            "segments": segments, "outputs": [str(transcript), str(transcript.with_suffix(".srt")),
                                                str(transcript.with_suffix(".md"))]}


def _cmd_import(args: argparse.Namespace) -> None:
    data_root = Path(args.data_root)
    episode, eid, page_url = fetch_episode(args.url)
    meta = episode_metadata(episode)
    work_dir = data_root / "podcast-work" / eid
    _safe_relative(work_dir, data_root)
    work_dir.mkdir(parents=True, exist_ok=True)
    audio_path = None; audio_hash = None; duration = None; transcript = None
    limitations = []
    if args.no_audio:
        limitations.append("Audio download was disabled by --no-audio.")
    elif not meta["audio_url"]:
        limitations.append("No public audio enclosure was found in pageProps.episode.")
    else:
        audio_path, audio_hash, mime = download_audio(meta["audio_url"], data_root, eid, args.max_bytes)
        ffmpeg_tool = _resolve_tool(args.ffmpeg, "ffmpeg")
        duration = _duration_ms(audio_path, ffmpeg_tool) if ffmpeg_tool and (shutil.which(ffmpeg_tool) or Path(ffmpeg_tool).is_file()) else None
        state = {"title": meta["title"], "url": page_url, "published_at": meta["published_at"],
                 "description": meta["description"], "audio_relative_path": _safe_relative(audio_path, data_root),
                 "audio_sha256": audio_hash, "duration_ms": duration, "is_fixture": False,
                 "metadata_captured_at": utc_now()}
        _write_atomic(work_dir / "episode.json", (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode())
        if args.model:
            segs, version = transcribe(audio_path, Path(args.model).expanduser(), work_dir, args.ffmpeg,
                                       args.whisper, args.language, args.gpu)
            old = _find_latest_transcript(work_dir)
            if old:
                _safe_relative(old, data_root)
                previous = _read_transcript(old)
                if previous.get("audio_sha256") != audio_hash:
                    old = None
            transcript_path = _version_transcript(work_dir, segs, version, old.name if old else None,
                                                  audio_sha256=audio_hash)
            transcript = _read_transcript(transcript_path)
        else:
            limitations.append("No local Whisper model selected; downloaded audio remains pending transcription.")
    item = _make_item(eid, meta["title"], page_url, meta["published_at"], data_root, audio_path, audio_hash,
                      duration, transcript, is_fixture=False, description=meta["description"])
    state = {"title": meta["title"], "url": page_url, "published_at": meta["published_at"],
             "description": meta["description"], "audio_relative_path": _safe_relative(audio_path, data_root) if audio_path else None,
             "audio_sha256": audio_hash, "duration_ms": duration, "is_fixture": False,
             "metadata_captured_at": utc_now()}
    _write_atomic(work_dir / "episode.json", (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode())
    item["processing"]["limitations"].extend(x for x in limitations if x not in item["processing"]["limitations"])
    if not audio_path:
        item["processing"]["status"] = "pending"
    elif audio_path and not transcript:
        item["processing"]["status"] = "pending"
    out = export_item(item, data_root, eid)
    print(json.dumps({"episode_id": eid, "title": meta["title"], "audio_url_found": bool(meta["audio_url"]),
                      "audio_path": _safe_relative(audio_path, data_root) if audio_path else None,
                      "audio_sha256": audio_hash, "transcript": bool(transcript), "limitations": item["processing"]["limitations"],
                      "export": _safe_relative(out, data_root)}, ensure_ascii=False, indent=2))


def _cmd_correct(args: argparse.Namespace) -> None:
    root = Path(args.data_root).expanduser().resolve()
    validate_episode_id(args.episode_id)
    work_dir = root / "podcast-work" / args.episode_id
    _safe_relative(work_dir, root)
    latest = _find_latest_transcript(work_dir)
    if latest is None:
        raise ProcessingError("No existing transcript version to correct.")
    _safe_relative(latest, root)
    old = _read_transcript(latest)
    state_path = work_dir / "episode.json"
    _safe_relative(state_path, root)
    if not state_path.is_file():
        raise ProcessingError("Episode audio identity is missing; cannot correct this transcript.")
    current_hash = json.loads(state_path.read_text(encoding="utf-8")).get("audio_sha256")
    if not current_hash or old.get("audio_sha256") != current_hash:
        raise ProcessingError("Latest transcript belongs to a different or unknown audio hash; refusing correction.")
    segments = [dict(s) for s in old["segments"]]
    target = next((s for s in segments if s["id"] == args.segment_id), None)
    if not target:
        raise ProcessingError(f"Unknown segment id: {args.segment_id}")
    before = target["text"]
    target["text"] = args.text
    path = _version_transcript(work_dir, segments, f"human-correction:{args.operator or 'local-user'}", latest.name,
                               {"segment_id": args.segment_id, "before": before, "after": args.text,
                               "operator": args.operator or "local-user", "recorded_at": utc_now()},
                               audio_sha256=current_hash, origin=old.get("origin", "local_machine_transcription"),
                               source_transcript_sha256=old.get("source_transcript_sha256"))
    print(path)


def _cmd_official_transcript(args: argparse.Namespace) -> None:
    root = Path(args.data_root).expanduser().resolve()
    url, eid = safe_episode_url(args.url)
    work_dir = root / "podcast-work" / eid
    _safe_relative(work_dir, root)
    state_path = work_dir / "episode.json"
    _safe_relative(state_path, root)
    if not state_path.is_file():
        raise ProcessingError("Episode audio/metadata must be imported first; run the regular import command once.")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state.get("url", "").split("?", 1)[0].rstrip("/") != url.split("?", 1)[0].rstrip("/"):
        raise ProcessingError("Episode URL does not match the locally stored episode state.")
    audio_path = root / state["audio_relative_path"] if state.get("audio_relative_path") else None
    audio_hash = state.get("audio_sha256")
    if not audio_path or not audio_hash or not audio_path.is_file() or sha256_file(audio_path) != audio_hash:
        raise ProcessingError("Verified local episode audio is required to bind transcript evidence.")
    token = login_for_one_transcript()
    segments, raw_source, media_id = fetch_official_transcript(eid, url, token)
    if state.get("duration_ms") and any(s["end_ms"] > state["duration_ms"] for s in segments):
        raise ProcessingError("Official transcript contains timestamps beyond the verified local audio duration.")
    latest = _find_latest_transcript(work_dir)
    n = 1 if latest is None else int(re.search(r"v(\d+)", latest.name).group(1)) + 1
    source_file = work_dir / f"platform-source-v{n:03d}.json"
    _safe_relative(source_file, root)
    if source_file.exists():
        raise ProcessingError("Platform source artifact path already exists; refusing to overwrite.")
    source_hash = sha256_bytes(raw_source)
    _write_atomic(source_file, raw_source)
    transcript_path = _version_transcript(work_dir, segments, "xiaoyuzhou-official-platform-transcript",
                                          audio_sha256=audio_hash, origin="xiaoyuzhou_official_transcript",
                                          source_transcript_sha256=source_hash)
    transcript = _read_transcript(transcript_path)
    item = _make_item(eid, state["title"], url, state.get("published_at"), root, audio_path,
                      audio_hash, state.get("duration_ms"), transcript, is_fixture=False,
                      description=state.get("description", ""))
    item["processing"]["status"] = "partial"
    item["processing"]["limitations"].append("Platform transcript is readable source text but remains machine-generated and unreviewed; no insight claims were generated.")
    out = export_item(item, root, eid)
    print(json.dumps({"episode_id": eid, "transcript_origin": "xiaoyuzhou_official_transcript",
                      "media_id": media_id, "transcript_segments": len(segments),
                      "source_sha256": source_hash, "source_artifact": _safe_relative(source_file, root),
                      "transcript_version": _safe_relative(transcript_path, root),
                      "export": _safe_relative(out, root), "candidate_count": len(item.get("candidates", [])),
                      "limitations": item["processing"]["limitations"]}, ensure_ascii=False, indent=2))


def _cmd_export(args: argparse.Namespace) -> None:
    root = Path(args.data_root).expanduser().resolve()
    validate_episode_id(args.episode_id)
    work_dir = root / "podcast-work" / args.episode_id
    _safe_relative(work_dir, root)
    state_file = work_dir / "episode.json"
    _safe_relative(state_file, root)
    if not state_file.is_file():
        raise ProcessingError("Episode metadata state is missing; run import first.")
    state = json.loads(state_file.read_text(encoding="utf-8"))
    latest = _find_latest_transcript(work_dir)
    if latest:
        _safe_relative(latest, root)
    transcript = _read_transcript(latest) if latest else None
    current_hash = state.get("audio_sha256")
    if transcript and (not current_hash or transcript.get("audio_sha256") != current_hash):
        raise ProcessingError("Latest transcript belongs to a different or unknown audio hash; refusing export/rebinding.")
    audio_path = root / state["audio_relative_path"] if state.get("audio_relative_path") else None
    item = _make_item(args.episode_id, state["title"], state["url"], state.get("published_at"), root,
                      audio_path, state.get("audio_sha256"), state.get("duration_ms"), transcript,
                      is_fixture=state.get("is_fixture", False), description=state.get("description", ""))
    out = export_item(item, root, args.episode_id)
    print(_safe_relative(out, root))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Acquire and process one public Xiaoyuzhou episode locally.")
    sub = p.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="Fetch metadata, optionally download audio and transcribe locally.")
    imp.add_argument("url"); imp.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT)); imp.add_argument("--test-mode", action="store_true", help="Permit a data root only beneath the system temp directory.")
    imp.add_argument("--no-audio", action="store_true"); imp.add_argument("--max-bytes", type=int, default=MAX_AUDIO_BYTES)
    imp.add_argument("--ffmpeg", default="ffmpeg"); imp.add_argument("--whisper", default="whisper-cli")
    imp.add_argument("--model", help="Local whisper.cpp ggml model path; omit to leave transcription pending.")
    imp.add_argument("--language", default="auto", help="Whisper language code or auto (default: auto).")
    imp.add_argument("--gpu", action="store_true", help="Enable whisper.cpp GPU backend (default is CPU).")
    imp.set_defaults(func=_cmd_import)
    demo = sub.add_parser("demo", help="Write a clearly labelled synthetic ContentItem fixture.")
    demo.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT)); demo.add_argument("--test-mode", action="store_true", help="Permit a data root only beneath the system temp directory.")
    demo.set_defaults(func=lambda a: print(_safe_relative(run_demo(Path(a.data_root).resolve()), Path(a.data_root).resolve())))
    smoke = sub.add_parser("asr-smoke", help="Run the bundled public whisper.cpp test sample locally; writes only ignored .tools output.")
    smoke.set_defaults(func=lambda a: print(json.dumps(run_asr_smoke(), ensure_ascii=False, indent=2)))
    corr = sub.add_parser("correct", help="Append an immutable transcript correction version.")
    corr.add_argument("episode_id"); corr.add_argument("segment_id"); corr.add_argument("text"); corr.add_argument("--operator")
    corr.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT)); corr.add_argument("--test-mode", action="store_true", help="Permit a data root only beneath the system temp directory."); corr.set_defaults(func=_cmd_correct)
    official = sub.add_parser("official-transcript", help="Fetch one account-authorized official Xiaoyuzhou transcript into a new immutable version.")
    official.add_argument("url"); official.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT)); official.add_argument("--test-mode", action="store_true", help="Permit a data root only beneath the system temp directory.")
    official.set_defaults(func=_cmd_official_transcript)
    exp = sub.add_parser("export", help="Re-export latest transcript/audio provenance as an immutable item revision.")
    exp.add_argument("episode_id"); exp.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT)); exp.add_argument("--test-mode", action="store_true", help="Permit a data root only beneath the system temp directory."); exp.set_defaults(func=_cmd_export)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "--demo":
        raw[0] = "demo"
    args = parser.parse_args(raw)
    try:
        if hasattr(args, "data_root"):
            args.data_root = str(resolve_cli_data_root(args.data_root, getattr(args, "test_mode", False)))
        args.func(args)
        return 0
    except (ProcessingError, OSError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

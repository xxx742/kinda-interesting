"""One-way import of a private-data snapshot, using only the standard library.

Use python3.13 -B -m storage.import_json (with app/ on PYTHONPATH) to suppress Python's bytecode cache.
"""

from paths import REPO_ROOT
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time

from .input_files import Inputs, absolute, digest, directory, json_text, secret_name, write_outputs
from .schema import SCHEMA_VERSION, create_schema

DEFAULT_OUTPUT = "/private/tmp/pi-import/insight.db"
ORIGINAL = "PUBLISHER_ORIGINAL"
AI = "AI_INTERPRETATION"
AGENT = "AGENT_TEST"
STATES = {ORIGINAL, "ASR", AI, "SAVED", "RELATION_ACCEPTED", "USER_CONFIRMED", AGENT}
SOURCE_FILES = {
    "wechat/accounts.json": ("accounts", "wechat"),
    "wechat/selected_accounts.json": ("accounts", "wechat"),
    "wechat/wechatrss-accounts.json": ("accounts", "wechat"),
    "workspace/settings.json": ("sources", None),
}


def obj(value):
    return value if isinstance(value, dict) else {}


def string(*values):
    return next((v for v in values if isinstance(v, str) and v), None)


def flag(value):
    return value if type(value) is bool else None


def number(value):
    return value if type(value) in (int, float) else None


def scalar_or_json(value):
    return value if value is None or type(value) in (str, bool, int, float) else json_text(value)


def has_strings(row, *keys):
    return all(string(row.get(key)) is not None for key in keys)


def knowledge_state(row, default, parent=None):
    if (row.get("agent_test") is True
            or ("_test_artifact" in row and row["_test_artifact"] is not False and row["_test_artifact"] is not None)
            or AGENT in (row.get("state"), row.get("marker"), row.get("origin"))
            or parent == AGENT):
        return AGENT
    explicit = string(row.get("state"), row.get("marker"))
    if explicit in STATES:
        return explicit
    if row.get("user_confirmed") is True:
        return "USER_CONFIRMED"
    if row.get("relation_accepted") is True:
        return "RELATION_ACCEPTED"
    return default


def source_kind(value):
    return {"article": "wechat", "episode": "podcast", "chapter": "book"}.get(value, value)


def registry_id(kind, identity):
    return f"{kind}:{identity}"


def item_key(row):
    return string(row.get("item_key"), row.get("_key"), row.get("item"), row.get("key"))


def usable_url(value):
    return value.rstrip("/") if isinstance(value, str) and value else None


class Snapshot:
    def __init__(self, inputs):
        self.inputs = inputs
        self.rows = defaultdict(list)
        self.files = defaultdict(set)
        self.skipped = defaultdict(Counter)
        self.issues = []
        self.dependencies = defaultdict(set)
        self.sources = {}
        self.body_ids = set()
        self.by_record = defaultdict(set)
        self.by_content = defaultdict(set)
        self.net_points = {}
        self.card_points = {}
        self.artifacts = {}

    def skip(self, table, path, reason, record="$"):
        self.skipped[table][reason] += 1
        self.issues.append({"table": table, "path": path, "record": record, "reason": reason})

    encode = staticmethod(json_text)

    def add(self, table, path, record, raw, state, **columns):
        encoded = self.encode(raw)
        row = dict(columns, raw_json=encoded, raw_sha256=digest(encoded.encode()),
                   source_path=path, source_record=record)
        if table != "meta":
            row["state"] = state
        self.rows[table].append(row)
        self.files[table].update(self.dependencies[path])
        return row

    def bytes(self, table, path):
        try:
            data = self.inputs.read(path)
        except (ValueError, OSError) as exc:
            self.skip(table, path, str(exc) if isinstance(exc, ValueError) else "unreadable_file")
            return None
        self.files[table].add(path)
        self.dependencies[path].add(path)
        return data

    def records(self, table, pattern):
        for path in self.inputs.paths(pattern):
            data = self.bytes(table, path)
            if data is None:
                continue
            lines = enumerate(data.split(b"\n"), 1) if path.endswith(".jsonl") else [("$", data)]
            for locator, line in lines:
                if isinstance(locator, int) and not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    json_text(row).encode()
                except (ValueError, UnicodeError, RecursionError):
                    self.skip(table, path, "invalid_json", str(locator))
                    continue
                if not isinstance(row, dict):
                    self.skip(table, path, "unknown_shape", str(locator))
                    continue
                yield path, str(locator), row

    def document(self, path, row, kind, state=AI, locator="$"):
        self.add("source_documents", path, locator, row, knowledge_state(row, state), kind=kind)

    def put_source(self, path, locator, row, kind, name, identity, **columns):
        source_id = registry_id(kind, identity)
        candidate = self.add("sources", path, locator, row, knowledge_state(row, ORIGINAL),
                             source_id=source_id, kind=kind, name=name, **columns)
        # Later entries override earlier provider defaults. The source documents preserve the inputs.
        old = self.sources.get(source_id)
        if old is not None:
            self.rows["sources"].remove(old)
            self.skip("sources", old["source_path"], "superseded_source_projection", old["source_record"])
        self.sources[source_id] = candidate
        return source_id

    def read_sources(self):
        for filename, (field, default_kind) in SOURCE_FILES.items():
            for path, locator, row in self.records("sources", filename):
                if not isinstance(row.get(field), list):
                    self.skip("sources", path, "unknown_shape", locator)
                    continue
                if path != "workspace/settings.json":
                    self.document(path, row, "source_registry", ORIGINAL)
                for index, value in enumerate(row[field]):
                    source = obj(value)
                    name = string(source.get("name"), source.get("display_name"))
                    kind = string(source.get("kind"), default_kind)
                    location = f"/{field}/{index}"
                    if not name or not kind:
                        self.skip("sources", path, "unknown_shape", location)
                        continue
                    account = string(source.get("account_id"), source.get("id") if default_kind == "wechat" else None)
                    feed = string(source.get("url"), source.get("feed_url"))
                    feed_path = string(source.get("feed_path"))
                    if not feed and feed_path and feed_path.startswith("/"):
                        feed = string(row.get("origin"), "https://wechatrss.waytomaster.com").rstrip("/") + feed_path
                    identity = string(account, usable_url(feed), source.get("id"), name)
                    enabled = flag(source.get("enabled"))
                    if source.get("removed") is True:
                        enabled = False
                    elif path.endswith("wechatrss-accounts.json") and enabled is None:
                        enabled = True
                    self.put_source(path, location, source, kind, name, identity,
                                    account_id=account, url=feed, enabled=enabled, origin=path)

        for path, _, row in self.records("sources", "publisher/apple-directory.json"):
            if not row or not all(url.startswith("https://") and has_strings(obj(feed), "name")
                                  for url, feed in row.items()):
                self.skip("sources", path, "unknown_shape")
                continue
            self.document(path, row, "publisher_directory", ORIGINAL)
            # This lookup alone is no evidence that a feed is enabled.
            for url, value in sorted(row.items()):
                source_id = registry_id("podcast", usable_url(url))
                if source_id not in self.sources:
                    self.put_source(path, "/" + url.replace("~", "~0").replace("/", "~1"),
                                    value, "podcast", value["name"], usable_url(url),
                                    account_id=None, url=url, enabled=None, origin=path)

    def match_source(self, path, row, source, category):
        name = string(source.get("name"))
        if not name:
            return None
        account = url = None
        if category == "wechat":
            record = string(source.get("record_id")) or ""
            if record.startswith("wechat:"):
                account = string(record.split(":")[1])
        elif category == "podcast":
            podcast = obj(row.get("podcast"))
            url = usable_url(podcast.get("feed_url"))
            account = string(podcast.get("podcast_id"))
        elif category == "book":
            account = string(obj(row.get("book")).get("work_id"))
        identity = account if category != "podcast" else url or account
        exact = registry_id(category, identity or name)
        if exact in self.sources:
            return exact
        if identity is None or category == "podcast":
            candidates = [s for s in self.sources.values() if s["kind"] == category and
                          (s["account_id"] == identity and identity is not None
                           or s["name"] == name and not identity)]
            if len(candidates) == 1:
                return candidates[0]["source_id"]
        return self.put_source(path, "/source", source, category, name, identity or name,
                               account_id=account, url=url, enabled=None, origin="item_metadata")

    def body(self, path, locator, raw, text, kind, state, reference=None):
        data = text.encode() if isinstance(text, str) else None
        body_path, body_locator = path, locator
        if reference:
            value = self.bytes("item_bodies", reference)
            if value is not None and (data is None or data == value):
                data, body_path, body_locator = value, reference, None
            elif value is not None:
                self.skip("item_bodies", path, "body_file_mismatch", locator)
        if data is None:
            return None, None, None
        sha = digest(data)
        if sha not in self.body_ids:
            self.body_ids.add(sha)
            self.add("item_bodies", path, locator, raw, state, sha256=sha, relative_path=body_path,
                     locator=body_locator, bytes=len(data), kind=kind)
            self.files["item_bodies"].add(path)
        return sha, body_path, body_locator

    def read_items(self):
        versions = defaultdict(list)
        for category in ("wechat", "podcast", "book"):
            for path, locator, raw in self.records("item_revisions", f"imports/{category}/*.json"):
                source, content = obj(raw.get("source")), obj(raw.get("content"))
                record_id = string(raw.get("id"), source.get("record_id"))
                system = string(source.get("system"))
                key = item_key(raw) or (f"{system}:{record_id}" if system and record_id else None)
                if not key or not has_strings(raw, "kind", "title") or not content:
                    self.skip("item_revisions", path, "unknown_shape", locator)
                    continue
                transcript = obj(raw.get("transcript"))
                podcast = obj(raw.get("podcast"))
                state = knowledge_state(raw, "ASR" if transcript else ORIGINAL)
                body_kind = {"wechat": "article", "podcast": "transcript" if transcript else "description",
                             "book": "chapter"}[category]
                sha, body_path, body_locator = self.body(
                    path, "/content/text", content, content.get("text"), body_kind, state,
                    string(content.get("path"), raw.get("body_path")))
                declared = string(content.get("sha256"), raw.get("content_sha256"))
                if sha is None:
                    self.skip("item_bodies", path, "missing_body", "/content/text")
                elif declared and sha != declared:
                    self.skip("item_bodies", path, "body_hash_mismatch", "/content/text")
                alternate = obj(obj(raw.get("description_source")).get("content"))
                if alternate:
                    self.body(path, "/description_source/content/text", alternate, alternate.get("text"),
                              "description", ORIGINAL if state != AGENT else AGENT)
                revision = string(raw.get("_revision"), raw.get("source_revision")) or digest(json_text(raw).encode())
                imported_at = string(raw.get("imported_at"), source.get("captured_at"))
                columns = dict(item_key=key, kind=raw["kind"], title=raw["title"],
                               source_id=self.match_source(path, raw, source, category),
                               published_at=string(source.get("published_at"), raw.get("published_at")),
                               imported_at=imported_at,
                               access_status=string(obj(raw.get("access")).get("status"), raw.get("access_status")),
                               content_sha256=sha, body_path=body_path, body_locator=body_locator,
                               source_revision=revision)
                self.add("item_revisions", path, locator, raw, state, **columns)
                versions[key].append((columns, path, raw, state, transcript, podcast))
                for identity in (record_id, string(source.get("record_id"))):
                    if identity:
                        self.by_record[identity].add(key)
                        for body_hash in (sha, declared, string(alternate.get("sha256"))):
                            if body_hash:
                                self.by_content[identity, body_hash].add(key)

        def rank(entry):
            return entry[0]["imported_at"] or "", entry[0]["source_revision"]

        for key, candidates in versions.items():
            chosen = max(candidates, key=rank)
            if chosen[0]["kind"] == "episode" and not chosen[4] and chosen[5].get("audio_url"):
                url = chosen[5]["audio_url"]
                audio_sha = obj(chosen[2].get("audio")).get("sha256")
                same_audio = [v for v in candidates if v[4].get("coverage") == "FULL_ASR_UNREVIEWED"
                              and v[5].get("audio_url") == url
                              and (not audio_sha or obj(v[2].get("audio")).get("sha256") == audio_sha)]
                if same_audio:
                    chosen = max(same_audio, key=rank)
            columns, path, raw, state, _, _ = chosen
            self.add("items", path, "$", raw, state, **columns)
        self.files["items"].update(self.files["item_revisions"])

    def resolve_analysis_item(self, row):
        key = item_key(row)
        if key:
            return key
        record_id = string(row.get("wire_record_id"), row.get("record_id"), row.get("source_id"))
        sha = string(row.get("content_sha256"))
        for candidates in (self.by_content.get((record_id, sha)), self.by_record.get(record_id)):
            if candidates and len(candidates) == 1:
                return next(iter(candidates))
        return None

    def read_analyses(self):
        for path, locator, row in self.records("previews", "insight-results/*.json"):
            contract = string(row.get("contract"), row.get("method_version"), row.get("prompt_version"))
            if not isinstance(row.get("quick_insight"), str):
                if has_strings(row, "schema_version", "status") or (
                    row.get("method_version") == "reading-mechanism-v1"
                    or has_strings(row, "source_id", "text", "status")
                ):
                    self.document(path, row, "legacy_analysis")
                elif path.endswith(".reservation.json") and has_strings(row, "scope"):
                    self.document(path, row, "quick_reservation")
                elif Path(path).name.startswith("source-map-") and has_strings(row, "map_sha256"):
                    self.document(path, row, "source_map")
                else:
                    self.skip("previews", path, "unknown_shape", locator)
                continue
            table = ("screenings" if (contract or "").startswith("daily-brief-screen-")
                     or row.get("stage") in ("SCREEN", "SCREENING") else "previews")
            self.files[table].add(path)
            key = self.resolve_analysis_item(row)
            if not key:
                self.issues.append({"table": table, "path": path, "record": locator,
                                    "reason": "unresolved_item_key_raw_retained"})
            self.add(table, path, locator, row, knowledge_state(row, AI), item_key=key,
                     source_revision=string(row.get("source_revision")), model=string(row.get("model")),
                     contract=contract, status=string(row.get("status")),
                     generated_at=string(row.get("generated_at")), text=row["quick_insight"])
        # Some old Quick failures have no screen/reader contract to disambiguate.
        for path, locator, row in self.records("previews", "insight-results/failures/*.json"):
            if has_strings(row, "record_id", "status"):
                self.document(path, row, "analysis_failure")
            else:
                self.skip("previews", path, "unknown_shape", locator)
        for path, locator, row in self.records("reading_records", "reading-records/*.json"):
            key = item_key(row)
            if key and (has_strings(row, "contract") or has_strings(row, "version")):
                self.add("reading_records", path, locator, row, knowledge_state(row, AI), item_key=key,
                         source_revision=string(row.get("source_revision")),
                         contract=string(row.get("contract"), row.get("version")),
                         model=string(row.get("model")), status=string(row.get("status")),
                         generated_at=string(row.get("generated_at")))
            elif Path(path).name in ("_questions.json", "_standing.json"):
                self.document(path, row, "reading_index")
            else:
                self.skip("reading_records", path, "unknown_shape", locator)

    def put_point(self, path, locator, row, pid, key, card, state):
        sid = string(row.get("sid"))
        self.add("points", path, locator, row, state, point_id=pid, item_key=key,
                 text=string(row.get("text"), row.get("this_source"), card.get("this_source")),
                 kind=string(row.get("kind"), row.get("type"), card.get("kind")),
                 tier=string(row.get("tier"), card.get("tier")),
                 status="retired" if row.get("retired") is True or row.get("status") == "retired"
                 else "active")
        if sid:
            self.card_points.setdefault(sid, (path, locator, row))

    def read_cards(self, pattern, *, active=True):
        cards = []
        for path, locator, row in self.records("cards", pattern):
            key = item_key(row)
            if not key or not isinstance(row.get("points"), list):
                self.skip("cards", path, "unknown_shape", locator)
                continue
            state = knowledge_state(row, AI)
            self.add("cards", path, locator, row, state, item_key=key,
                     revision=string(row.get("revision"), row.get("source_revision")),
                     model=string(row.get("model")), generated_at=string(row.get("generated_at")))
            for index, value in enumerate(row["points"]):
                point = obj(value)
                location = f"/points/{index}"
                sid = string(point.get("sid"), point.get("pid"), point.get("id"))
                text = string(point.get("text"), point.get("this_source"))
                if not sid or not text:
                    self.skip("card_points", path, "unknown_shape", location)
                    continue
                state = knowledge_state(point, AI, knowledge_state(row, AI))
                if active:
                    cards.append((path, location, point, sid, key, state))
                    self.card_points[sid] = (path, location, point)
                self.add("card_points", path, location, point, state, card_point_id=sid, item_key=key,
                         text=text, kind=string(point.get("kind")), tier=string(point.get("tier")))

        return cards

    def read_cards_and_net(self):
        cards = self.read_cards("youdianyisi/cards/*.json")
        names = {}
        for filename in ("short_names_machine.json", "short_names.json"):
            for path, _, row in self.records("source_documents", f"youdianyisi/{filename}"):
                self.document(path, row, "short_names")
                for mid, value in row.items():
                    if isinstance(value, str):
                        names[mid] = (value, path)
                    else:
                        self.skip("questions", path, "unknown_shape", mid)

        for path, locator, row in self.records("questions", "youdianyisi/net.json"):
            pool, mechanisms = row.get("pool_pids"), row.get("mechanisms")
            if not isinstance(pool, dict) or not isinstance(mechanisms, list):
                self.skip("questions", path, "unknown_shape", locator)
                continue
            self.document(path, row, "mechanism_net")
            root_state = knowledge_state(row, AI)
            for pid, raw in sorted(pool.items()):
                point, location = obj(raw), f"/pool_pids/{pid}"
                if not point or not pid:
                    self.skip("points", path, "unknown_shape", location)
                    continue
                sid = string(point.get("sid"))
                card = self.card_points.get(sid, (None, None, {}))
                if card[0]:
                    self.files["points"].add(card[0])
                self.net_points[pid] = sid
                self.put_point(path, location, point, pid, item_key(point), card[2],
                               knowledge_state(point, AI, root_state))
            seen_questions = set()
            for index, raw in enumerate(mechanisms):
                question = obj(raw)
                location = f"/mechanisms/{index}"
                mid = string(question.get("mid"), question.get("id"))
                question_text = string(question.get("question"), question.get("text"), question.get("sentence"))
                if not mid or not question_text or mid in seen_questions:
                    self.skip("questions", path, "duplicate_id" if mid in seen_questions else "unknown_shape", location)
                    continue
                seen_questions.add(mid)
                name, name_path = names.get(mid, (string(question.get("short_name")), None))
                if name_path:
                    self.files["questions"].add(name_path)
                state = knowledge_state(question, AI, root_state)
                self.add("questions", path, location, question, state, question_id=mid, short_name=name,
                         text=question_text, theme=string(question.get("theme"), question.get("kind")),
                         type=string(question.get("type")), qualified=flag(question.get("qualified")),
                         created_at=string(question.get("created_at")))
                members = question.get("members", [])
                if not isinstance(members, list):
                    self.skip("question_points", path, "unknown_shape", location + "/members")
                    continue
                for index, raw_member in enumerate(members):
                    self.put_member(path, f"{location}/members/{index}", mid, raw_member, state)

        occupied = set(self.net_points)
        linked_sids = {(point["item_key"], sid) for point in self.rows["points"]
                       if (sid := self.net_points.get(point["point_id"]))}
        for path, location, point, sid, key, state in cards:
            if (key, sid) in linked_sids:
                continue
            pid = sid if sid not in occupied else f"card:{key}:{sid}"
            if pid in occupied:
                self.skip("points", path, "duplicate_card_point_projection", location)
                continue
            occupied.add(pid)
            self.put_point(path, location, point, pid, key, {}, state)

    def put_member(self, path, location, mid, raw, parent):
        member = obj(raw) if isinstance(raw, dict) else {"pid": raw}
        pid = string(member.get("pid"), member.get("point_id"))
        if not pid:
            self.skip("question_points", path, "unknown_shape", location)
            return
        state = knowledge_state(member, AI, parent)
        if pid not in self.net_points:
            if not isinstance(raw, dict) or not string(member.get("text")):
                self.skip("question_points", path, "missing_point", location)
                return
            self.net_points[pid] = None
            self.put_point(path, location, member, pid, item_key(member), {}, state)
        self.add("question_points", path, location, raw, state,
                 question_id=mid, point_id=pid,
                 support=scalar_or_json(member.get("support", member.get("support_grade"))),
                 fits=scalar_or_json(member.get("fits", member.get("condition"))),
                 added_at=string(member.get("added_at")), origin_run=string(member.get("origin_run"), member.get("origin")),
                 removed_by_user=member.get("removed_by_user") is True)

    def read_activity(self):
        for path, locator, row in self.records("focus_selections", "focus-brief/selections/*.json"):
            if not has_strings(row, "publication_key", "selection_id"):
                self.skip("focus_selections", path, "unknown_shape", locator)
                continue
            self.add("focus_selections", path, locator, row, knowledge_state(row, AI),
                     publication_key=row["publication_key"], selection_id=row["selection_id"],
                     origin_kind=string(obj(row.get("origin")).get("kind"), row.get("origin_kind")),
                     rf_sha256=string(row.get("rf_sha256")), generated_at=string(row.get("generated_at")))

        for path, locator, row in self.records("events", "workspace/events/*.json"):
            key = item_key(row)
            if not key or not has_strings(row, "action", "at"):
                self.skip("events", path, "unknown_shape", locator)
                continue
            state = knowledge_state(row, "USER_CONFIRMED" if row["action"] == "confirm" and row.get("candidate") else ORIGINAL)
            self.add("events", path, locator, row, state, item_key=key, action=row["action"],
                     text=string(row.get("text")), at=row["at"], source_revision=string(row.get("source_revision")))

        for path, locator, row in self.records("view_log", "youdianyisi/view-log.jsonl"):
            if not has_strings(row, "at", "surface"):
                self.skip("view_log", path, "unknown_shape", locator)
                continue
            self.add("view_log", path, locator, row, knowledge_state(row, ORIGINAL), at=row["at"],
                     surface=row["surface"], item_key=item_key(row), agent_test=row.get("agent_test") is True,
                     agent_test_unknown=flag(row.get("agent_test_unknown")))

        seen = set()
        for path, locator, row in self.records("update_runs", "workspace/refresh/*/receipt.json"):
            run_id = string(row.get("id"), row.get("run_id"))
            if not run_id or not has_strings(row, "status"):
                self.skip("update_runs", path, "unknown_shape", locator)
                continue
            if not string(row.get("finished_at")):
                self.skip("update_runs", path, "not_final_receipt", locator)
                continue
            if run_id in seen:
                self.skip("update_runs", path, "duplicate_run_id", locator)
                continue
            seen.add(run_id)
            counts = obj(row.get("counts"))
            if not counts:
                counts = {k: row[k] for k in ("inserted", "skipped", "failed", "new_items", "new_versions", "quick_created", "quick_reused") if k in row}
            usage = obj(obj(row.get("metrics")).get("usage")) or obj(row.get("usage_totals")) or obj(row.get("usage"))
            self.add("update_runs", path, locator, row, knowledge_state(row, ORIGINAL),
                     run_id=run_id, started_at=string(row.get("started_at")), finished_at=row["finished_at"],
                     status=row["status"], counts=json_text(counts) if counts else None,
                     usage_totals=json_text(usage) if usage else None)

        for ledger in ("model-usage.jsonl", "focus-brief/usage-ledger.jsonl"):
            for path, locator, row in self.records("model_usage", ledger):
                if not has_strings(row, "at", "call"):
                    self.skip("model_usage", path, "unknown_shape", locator)
                    continue
                usage = {**row, **obj(row.get("usage"))}
                self.add("model_usage", path, locator, row, knowledge_state(row, AI), at=row["at"],
                         call=row["call"], source=string(row.get("source"), row.get("publication_key")),
                         step=string(row.get("step")), model=string(row.get("model")),
                         status=string(row.get("status")), input_tokens=number(usage.get("input_tokens")),
                         cached_input_tokens=number(usage.get("cached_input_tokens")),
                         output_tokens=number(usage.get("output_tokens")), seconds=number(row.get("seconds")))

    def read_saved_settings(self):
        for path, _, row in self.records("source_documents", "workspace/test-artifacts.json"):
            self.document(path, row, "test_artifact_registry", AGENT)
            entries = row.get("entries")
            if not isinstance(entries, list):
                self.skip("source_documents", path, "unknown_shape")
                continue
            self.artifacts = {e["id"]: e for e in entries if isinstance(e, dict)
                              and has_strings(e, "id") and e.get("user_decision") is False
                              and e.get("kind") in ("saved_framework", "saved_analysis")}

        lifecycle = {}
        for path, locator, row in self.records("source_documents", "workspace/saved-lifecycle.jsonl"):
            if not has_strings(row, "kind", "id", "action", "at"):
                self.skip("source_documents", path, "unknown_shape", locator)
                continue
            self.document(path, row, "saved_lifecycle", "SAVED", locator)
            lifecycle[row["kind"], row["id"]] = row
        for path, locator, row in self.records("source_documents", "workspace/historical-imports.jsonl"):
            if has_strings(row, "analysis_id", "classification"):
                self.document(path, row, "historical_import", locator=locator)
            else:
                self.skip("source_documents", path, "unknown_shape", locator)

        for category in ("analyses", "frameworks"):
            for path, locator, row in self.records("saved", f"workspace/saved-{category}/*.json"):
                key = item_key(row)
                if not key or not has_strings(row, "status"):
                    self.skip("saved", path, "unknown_shape", locator)
                    continue
                identity = string(row.get("framework_id"), obj(row.get("analysis")).get("analysis_id"), Path(path).stem)
                artifact = self.artifacts.get(identity)
                state = knowledge_state(row, "SAVED")
                if artifact and artifact.get("saved_at") in (None, row.get("saved_at")):
                    state = AGENT
                    self.files["saved"].add("workspace/test-artifacts.json")
                kind = "analysis" if category == "analyses" else "framework"
                last = lifecycle.get((kind, identity), {})
                if last:
                    self.files["saved"].add("workspace/saved-lifecycle.jsonl")
                self.add("saved", path, locator, row, state, kind=kind,
                         status=row["status"], archived_at=last.get("at") if last.get("action") == "archive" else None,
                         user_confirmed=flag(row.get("user_confirmed")),
                         saved_at=string(row.get("saved_at")), item_key=key)

        for pattern in ("workspace/settings.json", "workspace/reader-settings.json",
                        "reader-settings.json", "youdianyisi/settings.json", "research-focus/*.json"):
            for path, locator, row in self.records("settings", pattern):
                if not row:
                    self.skip("settings", path, "unknown_shape", locator)
                    continue
                self.add("settings", path, locator, row, knowledge_state(row, ORIGINAL),
                         key=Path(path).with_suffix("").as_posix(), value_json=json_text(row))

    def load(self):
        self.read_sources()
        self.read_items()
        self.read_analyses()
        self.read_cards_and_net()
        self.read_activity()
        self.read_saved_settings()
        for path, reason in sorted(self.inputs.file_errors.items()):
            self.skip("inventory", path, reason)

    def insert_rows(self, db, tables):
        for table in tables:
            batch = self.rows[table]
            if batch:
                columns = list(batch[0])
                names = ", ".join('"' + name + '"' for name in columns)
                placeholders = ", ".join("?" for name in columns)
                db.executemany(f'INSERT INTO "{table}" ({names}) VALUES ({placeholders})',
                               (tuple(row[name] for name in columns) for row in batch))

    def build(self):
        fingerprint = digest(json_text(self.inputs.reads).encode())
        for key, value in (("schema_version", SCHEMA_VERSION),
                           ("source_fingerprint", fingerprint),
                           ("imported_at", datetime.now(timezone.utc).isoformat())):
            self.add("meta", "$import", key, value, None, key=key, value=str(value))

        with closing(sqlite3.connect(":memory:")) as db:
            create_schema(db)
            db.execute("PRAGMA temp_store = MEMORY")
            tables = [r[0] for r in db.execute(
                "SELECT name FROM pragma_table_list WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )]
            # Resolve foreign keys only after all parent tables have been inserted.
            with db:
                db.execute("PRAGMA defer_foreign_keys = ON")
                self.insert_rows(db, tables)
                search_projections = (
                    ("items", "item", "title", "item_key"),
                    ("screenings", "screening", "text", "raw_sha256"),
                    ("previews", "preview", "text", "raw_sha256"),
                    ("points", "point", "text", "point_id"),
                    ("questions", "question", "text", "question_id"),
                )
                for table, kind, text_column, identity in search_projections:
                    item = "NULL" if table == "questions" else "item_key"
                    db.execute(f'INSERT INTO search(kind, item_key, record_id, text) '
                               f'SELECT ?, {item}, {identity}, {text_column} FROM "{table}" '
                               f'WHERE {text_column} IS NOT NULL ORDER BY rowid', (kind,))
                db.execute("INSERT INTO search(search) VALUES ('integrity-check')")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("SQLite integrity check failed")

            report = {"schema_version": SCHEMA_VERSION, "source_fingerprint": fingerprint,
                      "integrity": "ok", "tables": {},
                      "files_read": len(self.inputs.reads), "bytes_read": sum(n for n, _ in self.inputs.reads.values()),
                      "skipped_secrets": sorted(self.inputs.secrets),
                      "skipped_symlinks": sorted(self.inputs.symlinks),
                      "issues": self.issues, "inventory": {
                          "regular_files": len(self.inputs.files),
                          "files_outside_selected_inputs": len(self.inputs.files - self.inputs.reads.keys()),
                          "skips": dict(self.skipped["inventory"]),
                      }}
            for table in (*tables, "search"):
                content_hash = hashlib.sha256()
                count = 0
                for row in db.execute(f'SELECT * FROM "{table}" ORDER BY rowid'):
                    count += 1
                    if table != "search":
                        # The final four columns are common to every ordinary table.
                        raw, sha = row[-4:-2]
                        if digest(raw.encode()) != sha:
                            raise RuntimeError(f"raw_json SHA-256 integrity check failed in {table}")
                    # Wall-clock metadata is verified above and ignored in the content hash.
                    if table != "meta" or row[0] != "imported_at":
                        content_hash.update(json_text(row).encode() + b"\n")
                files = set(self.files[table])
                if table == "search":
                    files = set().union(*(self.files[p[0]] for p in search_projections))
                report["tables"][table] = {
                    "rows_imported": count, "rows_skipped": sum(self.skipped[table].values()),
                    "skip_reasons": dict(self.skipped[table]), "files_read": len(files),
                    "bytes": sum(self.inputs.reads[p][0] for p in files), "content_sha256": content_hash.hexdigest(),
                }
            return db.serialize(), report


def build_library(root, marks, research_marks=None):
    """Build the live Library slice with the package B schema initializer."""
    from .library import absolute_root, _revision
    from . import research

    root = absolute_root(root)
    with closing(sqlite3.connect(":memory:")) as db:
        create_schema(db)
        with db:
            db.execute("CREATE TABLE library_revisions (path TEXT PRIMARY KEY, signature TEXT NOT NULL, raw BLOB) STRICT")
            db.executemany("INSERT INTO library_revisions VALUES (?, ?, ?)",
                           ((name, mark, _revision(root, name, mark))
                            for name, mark in sorted(marks.items())
                            if not any(secret_name(part) for part in Path(name).parts)))
            research.replace(db, root, research_marks if research_marks is not None else research.manifest(root))
        return db.serialize()


def import_snapshot(data, output):
    started = time.monotonic()
    root, out = absolute(data), absolute(output)
    repo = REPO_ROOT
    if out.is_relative_to(repo) or out.is_relative_to(root):
        raise ValueError("Output must be outside the repository and input directory")
    if secret_name(out.name):
        raise ValueError("Output name is reserved for secret files")
    # Validate all components without following links before checking for another checkout.
    with directory(out.parent):
        for parent in out.parents:
            marker = parent / ".git"
            if marker.is_symlink() or marker.exists():
                raise ValueError("Output must be outside Git worktrees")
    inputs = Inputs(root)
    snapshot = Snapshot(inputs)
    snapshot.load()
    image, report = snapshot.build()
    report["database_bytes"] = len(image)
    def render_report():
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        return json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"

    return write_outputs(out, image, render_report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="private-data", help="Source snapshot directory")
    parser.add_argument("--out", default=DEFAULT_OUTPUT, help="Database path in an existing external directory")
    args = parser.parse_args()
    try:
        report = import_snapshot(args.data, args.out)
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        parser.exit(1, f"Import failed: {exc}\n")
    print(report, end="")


if __name__ == "__main__":
    main()

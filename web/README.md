# Personal Insight — local workspace

## Product review navigation

- [Personal Intelligence PRD v1.0 Draft — Review Baseline](../Personal_Intelligence_Product_PRD_v1_DRAFT_2026-10-22.md)：原文保留，尚非最终批准规范。
- [v1.1 Draft Reader & Library 修订记录](../Personal_Intelligence_PRD_v1_1_Reader_Library_Amendment_DRAFT_2026-10-22.md)：本轮普通预览、精选单段Quick、全历史默认及共享来源身份的有限确认。
- [项目 PRD Compliance Rule](../AGENTS.md)：后续产品相关修改前核对条款及决策状态。
- [Actual MAIN Product Gap Audit — 2026-10-22](../PRODUCT_GAP_AUDIT_2026-10-22.md)：派生审计，不替代工程状态、数据契约或 Git。

## v0.7 RC podcast presentation

All four podcast tabs use one episode identity: full-width editorial title,
followed by a compact standalone artwork/show/platform/date/duration row.
Only Source mounts the player, original shownotes and expandable transcript.
Image failures reset when episode, source revision or artwork changes. Saved
Analysis/Framework identity is derived from its retained source snapshot; a
current import never supplies a different historical cover or show name.

`test_podcast_browser.cjs` exercises two real E227 episodes across four tabs,
two themes and exact 1440/390 CSS viewports. Run against an isolated Store with
model generation disabled and POST rejected. Set `BASE_URL`, `QA_OUTPUT` and,
if needed, `PLAYWRIGHT_MODULE` to an existing Playwright installation. It writes
screenshots/results only to `QA_OUTPUT`; no browser dependency is installed.

## v0.6 Podcast evidence pilot

The existing reader supports timestamped local ASR derivatives, exact segment
quotations and explicit on-demand Deep. `FULL_ASR_UNREVIEWED` means structurally
eligible coverage, never independently verified speech or facts. A documented
unsupported tail may be isolated without changing any retained word or timestamp;
the reader shows its duration and pending human listening status. Raw ASR, audio
and the tail audit remain hash-bound private artifacts. No browsing, refresh or
startup action transcribes audio or invokes Deep.

`podcast-processing/podcast_derivative.py` explicitly adopts existing local ASR
with `--item --raw-asr --audio --model --provenance --data-root --quality-screened`
and optional `--tail-review`. It preserves identity and the original description,
publishes immutable versions, and never downloads or starts a model. The pilot's
private execution records contain the exact one-episode inputs and validation.

A single localhost reading and review surface for versioned WeChat/article and podcast exports. React + Vite UI, Python standard-library HTTP server; no paid APIs, database service, accounts, or scheduler.

## Run

From the repository root:

```sh
npm ci --prefix web --no-audit --no-fund
npm run build --prefix web
python3 app/server.py --data-root private-data --port 4381
```

Open `http://127.0.0.1:4381`. Stop with Ctrl-C. The Python server serves the built UI and API together. The production CLI accepts the `private-data` directory in this installation. Temporary roots are available through the test constructor. It binds to `127.0.0.1`, which is also the address browser requests must use. An OS file lock prevents a second server from opening the same data root. `npm run dev` is for isolated UI development. The production workflow uses the Python server above.

### Deep v2 and Focus (on by default in `scripts/dev-run.sh`; off when the server is started directly unless set; both also require `PERSONAL_INSIGHT_MAIN=1` or the Candidate mode)

The launcher exports both as `1`; start it with `PERSONAL_INSIGHT_DEEP_V2=0` and/or `PERSONAL_INSIGHT_FOCUS_BRIEF=0` to return to the previous behaviour. Deep v2 never starts a model call on its own; Focus makes one call per completed Update my brief with a new snapshot.

- `PERSONAL_INSIGHT_DEEP_V2=1` — Deep Reader v2 generation: one explicit Luna (ChatGPT subscription) call per click, no retry, no provider fallback.
- `PERSONAL_INSIGHT_FOCUS_BRIEF=1` — Research Focus is the default recommendation engine whenever `private-data/research-focus/` holds a valid file. Update my brief: sync → DeepSeek screening (up to 3 × the screen limit in one pass) → publish → one Focus selection for that snapshot. Editor's Picks then shows it (normally 6–8 cards; "为何推荐" in the Reader). An unchanged snapshot reuses its selection; opening a page never calls a model. A failed or interrupted call is recorded in `private-data/focus-brief/usage-ledger.jsonl` and never retried automatically: Editor's Picks states that the list below is the rule fallback and offers one retry. Unfinished screening holds the call back and says so; individual screening failures do not. With the flag at `0` or no Research Focus file, the original rule ranking (≤4) applies and no Focus call happens. `PERSONAL_INSIGHT_FOCUS_DAILY_CALLS` (default 4 per UTC day) caps all Focus calls; `PERSONAL_INSIGHT_FOCUS_MODEL` (default `luna56`) chooses the Codex model, with no fallback. Research Focus entries stay `AI_INFERRED`/`AI_PROPOSED`; nothing here confirms them. Diagnostics stay in Settings → Data & Refresh → 推荐诊断.

### Saved lifecycle and historical analyses

- My Insights items can be archived, restored or removed from the Reader's save tools. Archive only hides the item from the default list. Removal needs an inline confirmation and moves the saved record to `private-data/workspace/saved-removed/` (kept, recoverable by moving it back); it never deletes the generated analysis, which stays in the source Reader and can be saved again. A Framework referenced by a relation file cannot be removed, only archived. Every action is appended to `private-data/workspace/saved-lifecycle.jsonl`.
- `app/historical_import.py --from <other private-data> <deep-*.json>…` validates (contract, evidence and source revision against this data root; no rebinding) and dry-runs; add `--apply` to copy the records byte-for-byte and append `private-data/workspace/historical-imports.jsonl`. Imported versions are labelled 历史导入 · 未审阅 and are never saved automatically. No model is called.

No fixture is injected on startup. Producers explicitly export into `private-data/imports/wechat` and `private-data/imports/podcast` using their own CLIs. Use Refresh imports after new exports. Fixture labeling is taken from `processing.is_fixture`; all incoming recommendations and candidates remain machine-derived and unconfirmed. Source method and limitations are visible under Source.

## Workflow

Inbox supports search, article/podcast tabs, priority and review filters. Select a row, read source text or transcript, use native audio controls when a verified audio artifact is available, and save reading status. Transcript timestamps seek the audio; absent audio is explicitly labelled. Imported strings render as text, never source HTML, scripts, images, or embedded Markdown URLs. The limited Markdown display supports standalone heading lines and paragraphs; other Markdown syntax displays literally. Original source links allow HTTP/HTTPS only.

Review an imported candidate, or choose 新增候选 to create your own alongside it. Enter a claim and search the entire exported evidence set by transcript text, original text, timestamp or evidence ID. The picker renders at most 20 evidence rows per page; selections survive search and page changes. Article and podcast evidence both work, including later passages in long episodes. Creating a candidate opens the new unconfirmed draft without changing existing candidates or their history. Save a challenge or edited claim with its explicit button; edited text must be saved with Revise before Confirm becomes available. Confirm is a deliberate user action, representing current user judgment rather than objective fact. Reject and Reopen keep the history. My Insights lists currently confirmed claims, supports the same search, and exposes versions and non-overwriting Markdown export. Later challenge/revision/rejection means the claim is no longer currently confirmed until the user confirms again.

Exports are written exclusively to `private-data/exports/` with a unique filename. They include the confirmed text, source revision, original source evidence snapshot, and review history. Existing vaults are never accessed. There is no implicit publication or overwrite.

## Persistence and boundaries

- UI reads producer JSON at the frozen `../contracts/item.schema.json` boundary. The dependency-free validator evaluates its types, required properties, enums, constants, patterns and bounds, plus content SHA, unique evidence/candidate/segment IDs, evidence references, Unicode-codepoint text bounds, transcript/audio time bounds and audio SHA/path identity. Invalid exports are shown in the quarantine panel, not deleted or rewritten.
- Duplicate item identities are grouped by `source.system:id`. Versions are chosen by captured timestamp, with a deterministic content-hash tie break. Imports never write workspace feedback/history.
- Workspace events are immutable numbered JSON records under `private-data/workspace/events`. A process lock prevents concurrent writers; a thread lock and expected global version and source revision reject stale edits with HTTP 409. Writes use an exclusive temporary file, file fsync, atomic rename and directory fsync. Startup ignores incomplete `.tmp` files and reports them. A malformed committed event or gap makes the current review status unreliable: UI confirmation labels and My Insights membership are withheld, saving and exports are disabled; no history is silently rewritten. Stale review events derive the source title, revision, content hash and evidence from one retained snapshot, without mixing in newer evidence IDs.
- Every review stores its original candidate and source snapshot (text/SHA, audio identity, transcript, evidence locators, provenance and source revision). Reviewed candidates survive changed IDs, replaced source text, deleted imports and quarantined imports. Stale reviews show an explicit notice; original evidence is displayed from the snapshot, while the reader can show current source. When imports disappear the retained snapshot supplies the reader. Historical audio is never rebound to a newer file; stale evidence does not seek current audio.
- Audio is served only by item identity, after current import validation, with byte Range support and an audio-extension allowlist. Source audio paths cannot be absolute, traverse `..`, escape the private root, or use symlinks. Hash verification caches by inode, size, nanosecond mtime and ctime for unchanged files; serving audio verifies the actual bytes again.
- API Host is exact loopback/port, mutations require same Origin and a session CSRF token, no CORS is granted, and a restrictive CSP blocks external images/scripts/media. Static paths and runtime paths reject traversal/symlinks.

## Verify

```sh
python3.13 -m pytest -q -p no:cacheprovider tests/test_workspace.py
node --test web/test_evidence.mjs
npm run build --prefix web
```

Tests use disposable temporary roots and an ephemeral loopback port; sandboxed runtimes may require localhost/network execution permission. They test persistence/restart, missing and updated imports, schema/hash/evidence quarantine, duplicates, concurrent-owner rejection, optimistic conflicts, incomplete-write recovery, user-created candidates, non-overwriting exports, hostile source strings, unsafe paths and symlinks, CSRF rejection, and audio byte ranges/hash changes. Browser acceptance and concept comparison are coordinated by the parent task.

Visual reference: `../../validation/content-workspace-concept.png`. Implemented tokens: true-white reader/review, pale-gray sidebar and queue, forest-green actions and selected navigation, ink serif type, four editorial rails. Intentional deviations: actual exported fixture copy replaces concept examples; native audio supplies real durations; no Settings button; provenance, review status, import validation and evidence creation controls are added for the agreed data contract. At narrow widths the sidebar becomes a navigation bar, the queue becomes a horizontally scrollable row list, and reader/review stack vertically.

## v0.4.1 calibration

Theme is a single CSS-token palette: neutral dark/light, localStorage `personal-insight-theme-v1`, system preference until manually selected. The existing UI is reused.

`/api/state.daily_brief` is a derived read-only view. Only timezone-aware `published_at` instants in inclusive `[now-48h, now]` qualify. Missing, invalid, naive, future and expired publication dates are excluded and counted; capture time is never substituted. An editorial pick additionally needs an unexpired snapshot and the same source body hash. Historical batch files remain immutable and the stored batch can be opened under 推荐边界与历史批次. The client refreshes state every minute; All Articles and saved knowledge retain history.

Explicit Workspace `feedback` events now also accept `interested`, `not_interested`, `interest_reset`, independently of reading status. They reuse atomic append-only events, revision/CSRF checks and private storage. Interested moves the same eligible item earlier among existing picks; Not Interested removes only that item from current picks; reset clears this preference. Latest stays chronological and complete within the time window. No inferred sector profile or automatic regeneration. Corrupt history disables feedback and withholds derived interest preferences.

The editorial prompt now prioritizes the owner's stated intellectual interests, meaningful perspective, transferable value, then source/freshness. This applies only on a future explicit batch generation; existing model results are not regenerated. Recommendation quality remains unproven by independent human evaluation. Podcast Quick boundaries show readable scope and source information; full-transcript gating is unchanged.

## v0.4.2 Deep recovery and local versioning

The local `v0.4.1-baseline` tag is the actual source present when Git was introduced, not reconstructed history. Private imports, operator reports, model runs/results, credentials, state, dependencies and generated builds are ignored. No remote is required.

Deep keeps exact quotation validation unchanged. A rejected generation writes an immutable private `insight-failures/<cache-key>/attempt-N.json` receipt. Normal reads reuse that receipt without another model call. One explicit retry is allowed for the same source/config/prompt; a second failure stops further model retries. Success caches take precedence, and failures never delete earlier versions or enter saved analyses. The reader shows a Chinese failure and explicit retry button; raw diagnostics are collapsed.

For a demonstrably erroneous quotation, a local operator may pass explicit `corrections` together with a matching `recovered_run` to `deep_insight`. Every patch requires the source SHA, exact reference path, unchanged original `{id,quote}`, and a replacement copied verbatim from the same source paragraph. The complete schema/argument validation still runs. This path never calls the model, changes claims/support labels, modifies raw output, or confirms the result as a user belief. The returned immutable result records before/after quotes and displays a provenance notice. There is no fuzzy normalization or automatic correction. Unsupported claims must still be rejected or independently reviewed; a quotation match alone is not factual verification.

Interest feedback now collapses to a recorded state with Modify/Undo. It preserves the existing append-only semantics and only affects the same item's eligible picks. Editorial typography follows the saved v0.3 Georgia/Songti heading family and restrained weights, with the v0.4.1 theme tokens and existing three-column workflow.

## v0.5 manual refresh

Use **Refresh Now** to check the existing WeChatRSS aggregate subscription and all
entries returned by the three existing Publisher RSS feeds. Subscription changes
in the aggregate feed are discovered by original WeChat URL identity; configured
source names are retained and unknown sources receive an explicit provider label.
The provider may cap its response; absence from that response is not proof of no
publication. A source absent from the aggregate remains a visible coverage warning.

The RSS token is reused from `WECHATRSS_TOKEN` or the local ignored
`private-data/wechat/rss-credential.json` (`{"token":"…"}`, mode `0600`). The optional
password field overrides it for one refresh only. Tokens never enter receipts or
version control. Keep the credential file private when backing up. Renew an expired
token at the existing provider; no new subscription URL is required for ordinary
subscription changes.

Each refresh uses the Store's existing process owner lock plus a nonblocking
refresh lock. Producer files remain immutable and atomically written. Content
identity and body hashes deduplicate imports; capture time never substitutes for
publication time. Historical episodes are retained without paying for bulk model
backfill. Quick generation handles only readable, evidence-bearing content
published in the current 48-hour window, reusing the existing source/hash/config/
prompt cache. It never launches Deep or transcription. Podcast evidence remains
limited to descriptions.

A model-curated Editorial snapshot is generated when eligible successful Quick
inputs, model settings, curation contract, snapshot freshness, or an explicit
curation request require it. Previous snapshots remain available as history;
expired picks never become current again. Failed Quick prevents curation of an
incomplete current batch. Historical snapshots can remain visible as history after
an Editorial failure; current picks still pass the publication/hash/48-hour gate.

Private immutable checkpoints and final receipts live in `workspace/refresh/`
under the data root. A reservation is persisted **before** invoking a model. If a
process stops after that point, a normal refresh reuses committed results and
withholds ambiguous attempts. Choose **Retry failed or interrupted tasks** to
explicitly allow one additional attempt for the same version (two failed or
ambiguous attempts maximum). A new source body/config/prompt is a new version.
Completed successful tasks do not consume the failure retry allowance. No automatic
retry or background schedule is installed. Startup performs no acquisition.

Before restoring private data, stop the server and all acquisition/model writers.
Back up the complete private data directory into a private destination and verify
file hashes; Git only stores source. Restore into a separate private directory,
verify import validation, event sequence, saved analysis/framework hashes and file
counts, then recover only the required files while the server is stopped. Do not
merge or renumber event logs, overwrite historical snapshots, or use `git clean`
on private data. Release validation uses an isolated copy and compares protected
file hashes before and after; the local validation backup is recovery evidence on
the same disk, not an independent disaster-recovery backup.

Editorial selection preserves model rank and applies the existing maximum of two
picks per source and per exact theme label. Excess candidates are excluded without
backfill. Snapshots retain `original_model_picks` and `policy_exclusions`, while the
raw model response stays immutable in its run directory. Unknown identities,
duplicate IDs and more than four model candidates are still rejected. This is a
selection policy, not a factual correction or a claim of recommendation quality.

## v0.6.1 Podcast reading

Podcast source views prioritize publisher description and an optional timestamped
transcript. Deterministic spoken paragraphs reference unchanged segment ranges
and character offsets. Sixteen paragraphs mount initially; original fragments
mount on demand, and citations open the exact segment. No punctuation or speaker
turns are synthesized. Article rendering is unchanged.

Optional `show_name`, `publisher_name`, `hosts`, `guests` and
`metadata_provenance` preserve publisher-snapshot attribution, not voice identity.
`podcast_quick.py` is an explicit operator path with separate immutable
`quick-transcript-*` caches, chapter-window selection, a conservative 24k input
budget and a durable one-invocation reservation. Browsing and refresh never
invoke it. Description Quick, existing Deep and frozen Skills remain separate.
Deep result files are read once per snapshot request, without a persistent index.

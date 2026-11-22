# Sprint 7 architecture: data layer (data engineer)

Scope: make recordings/transcripts queryable by the Claude agent (chat tools, MCP) and by time-window digests.
Nothing here needs a new server; it is SQLite FTS5 plus plain read-only functions over the existing `recording` table.

## 0. What I inspected, and what I could not

- `Recording` (backend/app/recordings/models.py): `frequency_id` and `started_at` are indexed, `node_id` is indexed; `transcript`
  is a plain string, `transcript_state` is `pending|done|failed|empty`, `engine` names the transcriber. Rows are never deleted
  (only audio expires), so the table grows forever: ~26k rows now.
- Transcripts are written by exactly one place: `Transcription.process_next` (one worker thread, ORM `session.add(row)` +
  commit). No other code updates `transcript`. Triggers will still be the sync mechanism (robust against future writers).
- `db.py` already has an FTS table, `transmission_fts`, but it is for the **sim** `Transmission` table (`tx_id, transcript,
  speaker, train_id`). Nothing in app code reads or fills it (grep: only the DDL). It is irrelevant to real recordings (sim is
  off in prod); leave it alone, name the new one `recording_fts`.
- Startup migrations pattern: `create_schema()` runs `create_all` then idempotent `_add_...` functions that read
  `PRAGMA table_info` and run DDL via `engine.begin()`. I follow that.
- Transit (backend/app/transit): GTFS static is parsed into in-memory `Provider` objects from zips in `data/transit`; GTFS-RT is
  in memory only. **There is no train history anywhere** (no table). `TransitService` offers live `vehicles()`, `approaching()`
  (trains near a lat/lon in a time window), `board(place_id)`, `trip(gid)`, `route(gid, day)` and `alerts()`.
- **Real data caveat:** the dev DB under `data/db/sdrviz.sqlite` has zero `recording` rows (only 1265 sim `transmission` rows,
  mean 58 chars, max 157). I could not measure real transcripts; all size numbers below are estimates from the brief's 26k rows
  and the sim text, and are marked as such. SQLite here has `ENABLE_FTS5` (prototype tested on a scratch DB, see section 2).
  Production was not touched. First task of the sprint: run the section 9 profiling queries on a copy of the prod DB.

## 1. Decisions in brief

| # | Decision | Why |
|---|----------|-----|
| D1 | FTS5 external-content table `recording_fts` over `recording.transcript`, tokenizer `porter unicode61 remove_diacritics 2`, kept in sync by 3 triggers, only rows with `transcript_state='done'` and a non-noise transcript are indexed | zero new infra, ~1 MB index, BM25 ranking, snippets for free |
| D2 | No embeddings / semantic search now | corpus is short, jargon-heavy, small; FTS + the LLM's own reading covers it (section 3) |
| D3 | One new module `backend/app/queries/` (plain functions taking a `Session`, returning plain dicts/lists), used by the chat tools, the MCP server and the digest endpoint alike | single source of truth, unit-testable without HTTP |
| D4 | Add a `quality` filter (noise/hallucination detection) at **query time** via a small Python function, plus one stored column `junk` computed once at transcription time (optional, section 7) | do not lose data, cheap to retune |
| D5 | Digest input is built deterministically in SQL+Python (select, dedupe, trim, order chronologically), then summarised by Claude; the digest is cached per (window, hour bucket) | token cost and latency bounded; repeatable |
| D6 | Optional small `train_sighting` log (one row per train per minute-ish) is a **stretch** item; MVP uses live vehicles + schedule only | transit has no history; decide with the PM (section 6) |
| D7 | Times in tool output: local Eastern ISO without seconds fraction (`2026-11-22T14:05:09-05:00`); inputs accept ISO (naive = Eastern) or relative (`1h`, `3h`, `today`) | LLM reasons in the user's clock; storage stays UTC |

## 2. Full-text search

### Schema (added by a `_add_recording_fts(engine)` startup migration, idempotent like the others)

```sql
CREATE VIRTUAL TABLE IF NOT EXISTS recording_fts USING fts5(
  transcript,
  content='recording', content_rowid='id',
  tokenize="porter unicode61 remove_diacritics 2"
);

-- Only good transcripts are indexed. is_noise() cannot be called from a trigger, so the trigger indexes every
-- 'done' row and the query filters noise (section 7); if D4's `junk` column is adopted the trigger adds `AND new.junk=0`.
CREATE TRIGGER IF NOT EXISTS recording_fts_ai AFTER INSERT ON recording WHEN new.transcript_state='done' BEGIN
  INSERT INTO recording_fts(rowid, transcript) VALUES (new.id, new.transcript);
END;
CREATE TRIGGER IF NOT EXISTS recording_fts_au AFTER UPDATE OF transcript, transcript_state ON recording BEGIN
  INSERT INTO recording_fts(recording_fts, rowid, transcript) SELECT 'delete', old.id, old.transcript
    WHERE old.transcript_state='done';
  INSERT INTO recording_fts(rowid, transcript) SELECT new.id, new.transcript WHERE new.transcript_state='done';
END;
CREATE TRIGGER IF NOT EXISTS recording_fts_ad AFTER DELETE ON recording BEGIN
  INSERT INTO recording_fts(recording_fts, rowid, transcript) SELECT 'delete', old.id, old.transcript
    WHERE old.transcript_state='done';
END;
```

The update trigger matters: the worker flips `pending -> done` and sets the text in one UPDATE, so the "delete old" half is a
no-op (old state was not done) and the "insert new" half indexes it. The pattern is the documented FTS5 external-content one;
I ran it on a scratch SQLite file (insert, pending-to-done update, MATCH, snippet, bm25, prefix) and all behaved.

### Tokenizer choice for radio speech

- `unicode61` splits on punctuation and keeps digits as tokens: "signal 1234" -> `signal`, `1234`; "MP 6.7" -> `mp`, `6`, `7`;
  Whisper's spaced style "Amtrak 2 3 1" -> `amtrak 2 3 1`. So **train numbers appear in two shapes** (`231` and `2 3 1`),
  and `trigram` would not help that. Handle it in the query layer (below), not the tokenizer.
- `porter` stemming: "pulling" finds "pull", "tracks" finds "track". Good for natural-language questions, small risk of odd
  merges ("signal"/"signals") which is desired. Rejected: `trigram` (3x index size, substring noise, no stemming).
- Query building: never pass the LLM's raw string to MATCH (syntax errors on `-`, `:`, quotes). `fts_query(text)` tokenizes
  with `re.findall(r"[A-Za-z0-9]+", text)`, drops stop words, quotes each token, ANDs them; a `phrase=True` mode wraps in
  quotes; a trailing-`*` prefix is allowed per token. A fallback retries with OR if AND gives < 3 hits (returns `mode:"any"`).
- **Number variants:** `expand_number("231")` -> `("231" OR "2 3 1")` as an FTS phrase group `("231" OR "2 3 1")`. Applied to any
  pure-digit token of length 2-4 in a query. Cheap, covers Whisper's two renderings.
- Ranking: `ORDER BY bm25(recording_fts)` for relevance, or `ORDER BY started_at DESC` when the question is "what happened".
  Tool param `order: "relevance"|"newest"|"oldest"`.

### Sync and backfill

- Backfill of ~26k rows in the migration: one statement, `INSERT INTO recording_fts(recording_fts) VALUES('rebuild')`, which
  reads the content table (including pending/empty rows: the content table has all rows, FTS5 `rebuild` indexes all of them).
  To index only `done`, instead run `INSERT INTO recording_fts(rowid, transcript) SELECT id, transcript FROM recording
  WHERE transcript_state='done'`. Use the latter (consistent with the triggers). Estimated < 1 s for 26k short rows.
  Run only when the FTS table was just created (check `sqlite_master` first), inside the same `engine.begin()` transaction.
- Do not rely on `rebuild` for drift repair; add `recording_fts_check()` using `INSERT INTO recording_fts(recording_fts, rank)
  VALUES('integrity-check', 1)` (external-content version compares against the content table) exposed in `/api/health`/admin
  only if cheap. Repair = `delete-all` + the backfill insert.
- Reads join back: `SELECT r.* FROM recording_fts f JOIN recording r ON r.id=f.rowid WHERE recording_fts MATCH ? ...`.
  A time filter is applied on `r.started_at` after the MATCH (FTS narrows first; 26k rows makes this trivially fast).
- If the transcription engine later re-transcribes a row, the update trigger keeps FTS correct.
- SQLModel note: `create_all` does not know the virtual table; keep the DDL as raw SQL strings in `db.py` like `FTS_DDL`.

## 3. Embeddings / semantic search: not now

Reasons: (1) 26k texts of ~60-90 chars (~2 MB total) is tiny; a question's relevant slice is nearly always bounded by **time and
frequency**, which SQL already does exactly; (2) the dominant content is formulaic railroad jargon where keyword + stemming
works and where embeddings are known to blur numbers ("231" vs "213") which is what users ask about; (3) it needs a model
(local = CPU/RAM competing with faster-whisper on the same VM; API = new key, cost and privacy surface) and a vector store
(sqlite-vec is a loadable extension, a new native dependency in the Docker image); (4) the agent can compensate: it can run
several keyword searches with synonyms, then read a time window. Revisit if, after 2-3 weeks of use, logged chat questions
show recall failures ("nothing found" for paraphrases). Cheap future path: embed only `done` rows to a `recording_vec`
table in the same SQLite via `sqlite-vec`, nothing in section 4 signatures changes (a `mode="semantic"` flag).

## 4. Read-only query functions (the agent's tools)

Module `backend/app/queries/recordings.py` (+ `transit.py`, `common.py`). All take `session: Session` first; the caller (tool
dispatcher) owns the session. All are read-only; the chat/MCP layer should open the SQLite connection with `PRAGMA
query_only=ON` as defence in depth. Hard caps live in `common.py`: `MAX_ROWS = 50`, `MAX_TEXT = 280` chars per transcript in
list results (`1000` in `get_recording`), `MAX_RESULT_CHARS = 24_000` per tool result (about 6k tokens), enforced by one
`cap(rows)` helper that drops tail rows and sets `truncated: true, omitted: N`.

**Common row shape** (compact; keys short but readable, no nulls, no audio paths, no lat/lon unless asked):

```json
{"id": 41207, "t": "2026-11-22T14:05", "dur": 6.8, "freq": "amtk-k-tower", "mhz": 160.29, "label": "K TOWER",
 "node": "SDR-01", "text": "K Tower, Amtrak 2 3 1, clear signal on track two, over."}
```

`t` is Eastern local ISO to the minute (the exact start is available through `get_recording`). Frequencies appear once as the
id plus label; the agent is given `list_frequencies()` once (cacheable system-prompt data, ~9 entries) so rows can drop `label`
and `mhz` in bulk results to save tokens: `compact=True` (default for > 20 rows) emits only `id,t,freq,text`.

Envelope for every list tool: `{"count": n, "total": N|None, "truncated": bool, "next": "<cursor>"|None, "window":
{"from": "...", "to": "..."}, "rows": [...]}`. `next` is an opaque cursor (`started_at|id` base64 of the last row) for
pagination; offsets are not used (new rows arrive during chat).

```python
def search_transcripts(session, query: str, since: str | None = None, until: str | None = None,
                       frequency: str | None = None, node: str | None = None,
                       order: Literal["relevance", "newest", "oldest"] = "relevance",
                       limit: int = 20, cursor: str | None = None) -> dict
```
Rows add `snip` (FTS `snippet(recording_fts, 0, '[', ']', '...', 14)`) instead of `text` when `compact`. `frequency` accepts id or
label or MHz string ("160.29") and resolves case-insensitively (`resolve_frequency()` returns id or raises `ValueError` with
the valid list, which the dispatcher returns as an `is_error` tool result). Same for `node` (id or name like "SDR-01").

```python
def get_transmissions(session, since: str, until: str | None = None, frequency: str | None = None,
                      node: str | None = None, include_empty: bool = False, order: Literal["oldest","newest"] = "oldest",
                      limit: int = 50, cursor: str | None = None) -> dict   # window read, no FTS
def get_recording(session, recording_id: int, context: int = 0) -> dict      # one row full text; context=N adds N rows
                                                                              # before/after on the same frequency
def list_frequencies(session) -> list[dict]       # id, label, mhz, line, use; first-call grounding data
def activity_summary(session, since: str, until: str | None = None, group_by: Literal["frequency","hour","node",
                     "frequency_hour"] = "frequency", frequency: str | None = None) -> dict
# rows: {"key": ..., "tx": n, "airtime_s": x, "with_text": n, "first": "...", "last": "..."}; <= 24*9 rows, capped
def top_frequencies(session, since, until=None, by: Literal["count","airtime"] = "count", limit: int = 10) -> dict
def busiest_hours(session, since, until=None, frequency=None, limit: int = 5) -> dict
def transcript_stats(session) -> dict    # totals by state, oldest/newest start, rows/day last 7 d, junk rate: cheap "what do we have"
def search_terms(session, since, until=None, frequency=None, limit: int = 25) -> dict   # most frequent
                                         # non-stopword words/bigrams in the window (digest helper, and "what are they talking about")
```
`top_talkgroups` in the request does not apply: there are no talkgroups (analog NFM, one frequency per channel); the equivalent
is `top_frequencies`. There is no speaker identity (the sim's `speaker` is not in `recording`); say so in the tool description
so the model does not invent speakers.

SQL for `activity_summary` (UTC bounds from the converted window; local hour by `strftime` after adding the offset in
Python is wrong across DST, so group hours in Python like `routers/recordings.buckets` does, reusing it; frequency/node
grouping is pure SQL):
```sql
SELECT frequency_id, COUNT(*) tx, ROUND(SUM(duration_s),1) airtime_s,
       SUM(transcript_state='done') with_text, MIN(started_at) first, MAX(started_at) last
FROM recording WHERE started_at >= :a AND started_at < :b GROUP BY frequency_id ORDER BY tx DESC;
```

### Time parsing (shared)

`parse_when(value: str, now=None) -> datetime(UTC)`: accepts `"1h"`, `"30m"`, `"3h"`, `"today"`, `"yesterday"`, ISO dates/datetimes (naive =
America/New_York, reuse `TZ` from routers/recordings.py, move it to a shared `app/timeutil.py`), `"2026-11-22"` meaning that
local day. Tool schemas declare these as free-form strings with examples so the model can say `since="2h"`. Using relative
strings avoids the model doing clock arithmetic (a known weak spot) and avoids needing `now` in the prompt (but include the
current local time in the system prompt anyway; the AI engineer's call).

### Transit/GTFS lookups (thin wrappers on `TransitService`, which is in memory on `rt.transit`)

```python
def trains_now(transit, agency: str | None = None, route: str | None = None, number: str | None = None,
               near: str | None = None, within_km: float = 10, limit: int = 20) -> dict
def trains_near(transit, place: str | None = None, lat: float | None = None, lon: float | None = None,
                at: str | None = None, radius_km: float = 2, window_min: int = 30, limit: int = 20) -> dict
def find_train(transit, number: str, day: str | None = None) -> dict
def station_board(transit, place: str, at: str | None = None, ahead_min: int = 90, limit: int = 15) -> dict
def service_alerts(transit, agency: str | None = None, limit: int = 10) -> dict
```
- `trains_now`: `transit.vehicles(agency=...)`, filter by `Vehicle.train == number` (the field is the public train number,
  string), distance to a place/lat-lon with the haversine already in `transit/geometry.py`. Row: `{"train":"2150","agency":"Amtrak",
  "route":"Northeast Regional","to":"Boston","lat":..,"lon":..,"delay_min":+7,"next":"Baltimore Penn 14:32","age_s":30}`
  (Vehicle already carries these; trim to this shape, drop `stale_after_s`, `bearing` etc. unless asked).
- `trains_near` wraps `transit.approaching(lat, lon, radius_m, ahead_min, back_min, offset_min)`. Works for "now" and for
  schedule-based times (past/future up to what the provider's timetable gives). `place` resolves through `transit.places`
  (app places) or a station group name; unresolved -> error listing close names.
- `find_train(number)`: matches current `Vehicle.train` (all sources) and, for `day`, the scheduled trips whose trip short
  name / `train` equals the number in the static feeds (Provider.timetable). Returns up to 5 candidates with origin,
  destination and scheduled times. This is the "what is train 231" bridge from a transcript.
- **Linking a transcript to a train.** Transcripts say "Amtrak 2 3 1", "train 171", "the Acela", "MARC 538". Provide
  `extract_train_numbers(text) -> list[str]`: regex over joined digit groups (`\b(?:amtrak|marc|vre|train|number|no\.?)\s*((?:\d\s?){1,4})\b`,
  digits-with-spaces collapsed). It is advisory (misreads exist), used (a) in digest preprocessing to add `trains:["231"]`
  per row and (b) by the agent via tool `find_train`. No stored link (see D6): at digest time, `find_train` on the extracted
  numbers for the window's day gives the schedule context cheaply, and `trains_now` when the window is "now".
- Exposed to the model as tools whose descriptions state the data source is **live position + published schedule, no history
  before now**, so it does not claim where a train was 2 h ago.

## 5. Digest input (1 h and 3 h)

Goal: a bounded, deterministic prompt body, `build_digest_input(session, window: str = "1h", until: str | None = None) -> dict`,
that the AI engineer feeds to Claude. Steps:

1. **Select** `recording` rows with `started_at` in [now - window, now), `transcript_state='done'`, not noise (section 7).
2. **Dedupe**: (a) exact/near-identical consecutive text on the same frequency (repeated "Radio check", automated detector
   readouts, "Thank you." survivors) collapse into one row with `n` ("x7"). Key: lowercase text with digits and punctuation
   stripped, within the same frequency within 10 min. (b) the same transmission heard by two nodes (future: >1 node) collapses
   by (frequency, start within 3 s, normalised text similarity via `difflib.SequenceMatcher.ratio() > 0.8`); keep the longer.
3. **Order**: by frequency (grouped under a header with label and use, e.g. "K TOWER 160.29 (terminal)"), chronological inside
   a group; groups ordered by activity count descending. (A conversation reads coherently only within one frequency; interleaving
   all channels by time scatters the thread. Chronological-all is offered as `layout="timeline"` for the chat tool.)
4. **Trim** per row to 240 chars; per frequency keep a budget (see below); drop `dur`, `node`, ids except a compact `#id`
   so the model can cite sources; times as `HH:MM` local under the group header.
5. **Cap**: `MAX_DIGEST_CHARS = 36_000` (about 9k tokens) for 1 h, `60_000` for 3 h; if over, shrink the per-row cap to 160,
   then keep first+last N rows per frequency with a `"... 83 more rows omitted (top words: signal, track, hold)"` line
   built from `search_terms`. Return `{"window": {...}, "stats": {...per frequency count, airtime...}, "groups":
   [{"freq","label","use","n","rows":[{"id","t","text","x"}]}], "omitted": n, "trains": {"231": {...find_train summary}}}`.
6. **Stats header** from `activity_summary` so Claude can say "busy" or "quiet" without counting.
7. Cache the model output keyed by `(window, floor(now to 10 min), model, input_hash)` in a small table `digest(id, window,
   made_at, until, input_hash, model, text, tokens)` (the AI/backend engineers own it; the PM decides the table, see Q3).

### Size estimates (assumptions marked; verify with section 9)

- 26k rows over ~6 recording days (16-22 Nov) ~ 4.3k rows/day ~ 180/h average, strongly diurnal (peaks of 400/h rush hours).
- Real Whisper `small.en` lines on rail radio: assume mean 70 chars (sim mean 58, max 157). With ~25-40 % of rows being
  noise/empty/"Thank you." (assumed; common on squelch tails), usable rows ~110/h average, ~250/h peak.
- 1 h digest input average: 110 rows x (70 + 12 overhead) ~ 9 KB ~ 2.5k tokens; peak 250 rows ~ 20 KB ~ 5k tokens.
  3 h: 330-750 rows ~ 27-60 KB ~ 7-15k tokens. All comfortably under the caps above; caps only bite on extreme days.
- Corpus: 26k x 70 B ~ 1.8 MB text; FTS index (porter, positions) ~ 1.5-2.5 MB. The database file is currently ~1.7 MB on dev,
  so prod DB is dominated by recording metadata; adding FTS is negligible. Growth: ~4.3k rows/day x 365
  = ~1.6M rows/yr, ~110 MB text + ~150 MB index per year. Fine for SQLite on a VM; see retention.

## 6. Train and GTFS history: what is possible

- Live GTFS-RT is in-memory only, and static feeds are parsed in memory. For "what train was near K Tower at 14:05 yesterday"
  there is **no data**. MVP: the agent answers with schedule (static timetable for that day via `station_board(place, at=...)` /
  `find_train(number, day)`) and says so honestly; for "now" it uses live vehicles.
- Stretch (D6): `train_sighting(ts, source, train, route, lat, lon, delay_s)` written by a background task every 60 s for
  vehicles within 25 km of any recording node (about 5-20 trains) -> ~15k rows/day, ~5 MB/day; prune at 14 days; index
  `(ts)`. Enables "which trains were near SDR-01 at the time of this transmission", and lets the digest annotate
  "Amtrak 231 was 2 km from K Tower, 12 min late". Costs one table, one task, no new infra. Recommend doing it in sprint 7 only
  if the PM judges "digest with train context" a headline feature; otherwise sprint 8. Starting early matters because the history
  is only valuable from the day it begins.

## 7. Data quality: empty, garbled and hallucinated transcripts

Whisper on squelch tails/hiss emits the classic phantoms ("Thank you.", "Thanks for watching!", "Bye.", "you", ".", "Okay.", repeated
single word, music notes). The transcriber already uses `vad_filter=True`, `condition_on_previous_text=False` and
an initial prompt, which cuts but does not eliminate this. Proposed filter, `is_noise(text, duration_s) -> bool` in
`backend/app/queries/quality.py` (pure function, unit-testable, thresholds in constants):

1. Empty or only punctuation/whitespace after stripping -> noise. (`transcript_state='empty'` rows are never returned.)
2. Normalised text (lowercase, letters and digits only) in `PHANTOMS = {"thank you", "thanks", "thanks for watching", "thank you for watching",
   "bye", "you", "okay", "ok", "yeah", "so", "oh", "uh", "um", "hmm", "the", "i", "subtitles by ...", "amara org"}` -> noise **when the
   clip is short** (`duration_s < 2.5`) or text is exactly one phantom; a 9 s clip that really says "Thank you" is rare, ok to drop.
3. Too fast for speech: chars/second > 30 or < 1 on clips > 3 s (word soup vs stale text) -> `suspect`, not dropped by default
   (shown flagged to the model: `"q":"low"`).
4. Repetition loops: a word or 2-3 word n-gram repeated >= 4 times in a row ("the the the the", "on the track on the track ...") -> noise.
5. Non-ASCII dominant (> 30 % letters outside Latin-1) -> noise (the model is `.en`, so non-Latin is hallucination).
6. Very short (< 3 characters) -> noise.

Where it runs: **query time** (default `quality="clean"`; tool param `include_noise: bool=False`), so a retuned rule applies to all
history with no migration. Cost: Python over <= a few hundred rows per request (for FTS searches over-fetch `limit*3` then filter).
For `activity_summary`, counts report `tx` (all), `with_text` (done rows) and `clean_text` (post filter) so stats do not mislead.
Optional (D4): a `junk` boolean column on `recording` set by the transcription worker via the same function and backfilled once; it
lets the FTS trigger skip junk and lets SQL aggregate noise rates. I recommend adding it only if profiling (section 9) shows
> 20 % noise, since otherwise the query-time filter is simpler. Digest dedupe also swallows repeated phantoms.

Other gotchas to tell the model (tool descriptions): transcripts are machine-made, numbers may be misheard; no speaker labels;
recording gaps before `recording_since` mean "not recording yet" (reuse the existing `since()` semantics; include `recording_since`
in `transcript_stats`); `pending` rows are untranscribed, so a recent window may be incomplete (return `pending_count` in the
window envelope; the transcription worker runs oldest-first and can lag after a burst).

## 8. Indexes, performance, retention

- Existing: `ix_recording_started_at`, `ix_recording_frequency_id`, `ix_recording_node_id`. Add (migration, `CREATE INDEX IF NOT EXISTS`):
  `ix_recording_freq_started ON recording (frequency_id, started_at)` for per-frequency windows and the digest; optional
  `ix_recording_state_started ON recording (transcript_state, started_at)` (the worker's `WHERE state='pending' ORDER BY started_at`
  currently scans; this helps it too). No index on `transcript`.
- All queries are bounded by a time window or an FTS match; at 26k-1.6M rows these are millisecond-level. No materialised stats.
- Concurrency: WAL is on (db.py). The agent reads in a worker thread (`asyncio.to_thread`) with its own session; the transcriber thread
  writes; no lock issue. Set `PRAGMA query_only=ON` and a `busy_timeout=2000` on the read connection.
- Retention: today rows are kept forever by design (decision 57: audio expires, rows stay). The data is tiny (section 5), so
  **keep forever for now**; revisit at ~1 M rows (~mid-year): options are dropping `empty/failed` rows older than 90 days, or archiving
  transcripts older than 1 year to a separate file. FTS `optimize` (`INSERT INTO recording_fts(recording_fts) VALUES('optimize')`)
  monthly via the existing hourly retention task is optional. `train_sighting` (if built) prunes at 14 days.
- Privacy: transcripts are public radio but the chat sees them via authenticated API; roles: viewers may use the agent (read-only
  queries only). No write function exists in `queries/`.

## 9. Profiling to run first (on a copy of prod, not prod)

```sql
SELECT transcript_state, COUNT(*), ROUND(AVG(LENGTH(transcript)),1), MAX(LENGTH(transcript)) FROM recording GROUP BY 1;
SELECT LOWER(TRIM(transcript,' .!?')) t, COUNT(*) c FROM recording WHERE transcript_state='done' GROUP BY t ORDER BY c DESC LIMIT 40;  -- phantoms
SELECT strftime('%Y-%m-%d %H', started_at) h, COUNT(*) FROM recording GROUP BY h ORDER BY 2 DESC LIMIT 10;                                 -- peak hour
SELECT frequency_id, COUNT(*), SUM(duration_s) FROM recording GROUP BY 1 ORDER BY 2 DESC;
SELECT COUNT(*) FROM recording WHERE transcript_state='pending';                                                                           -- lag
```
These calibrate `PHANTOMS`, `MAX_DIGEST_CHARS`, and decide D4.

## 10. Implementation plan (small, testable chunks)

1. `db.py`: `_add_recording_fts` (DDL + backfill, only on first creation) and `_add_recording_indexes`; test: insert/update/delete rows,
   MATCH returns them, pending->done indexes, rebuild idempotent on a second `create_schema`.
2. `app/timeutil.py` (`TZ`, `parse_when`, `local_iso`) and `queries/common.py` (caps, cursor, resolve_frequency/node, envelope).
3. `queries/quality.py` + tests with a table of real-looking phantoms.
4. `queries/recordings.py`: search/get/activity/top/stats; tests on a seeded in-memory DB.
5. `queries/digest.py`: `build_digest_input` with tests on size caps and dedupe.
6. `queries/transit.py` wrappers over `TransitService` with a fake provider in tests.
7. (stretch) `train_sighting`.

## 11. Open questions for the PM

- Q1. Digest windows: fixed 1 h/3 h presets only, or arbitrary? (Affects caching; presets recommended, plus "since I last looked".)
- Q2. Is "digest with train context" (D6, history table) in scope this sprint, or schedule-only and honest about it?
- Q3. Who owns the `digest` cache table and cadence (on-demand with cache vs a scheduled job at :00/:30)? On-demand + 10 min cache is simplest.
- Q4. Accept query-time noise filtering (default) vs the stored `junk` column? Decide after the profiling in section 9.
- Q5. Should the agent see the 280-char cap and the "suspect" flags, or should those be silent? I recommend visible (honesty about data).
- Q6. Embeddings: confirmed deferred; agree to revisit after logging "no results" chat questions? (Needs the backend to log tool calls.)
- Q7. Tool naming and registration are shared by the MCP and AI engineers: I propose the function names above verbatim become the tool
  names, with one JSON-schema generated from the type hints, to keep chat and MCP identical.

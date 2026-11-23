# AI: Ask and Digest

sdrviz can answer questions about what was said on the radio (**Ask**, a chat) and summarise the last hour or three
(**Digest**). Both are built on Claude and use the same read-only tools that the [MCP server](mcp.md) offers. They
are off until the server has an Anthropic API key; everything else in sdrviz works without one.

All paths are under `/api/ai` and need a session ([Authentication and roles](auth.md)). Examples use `https://dispatch.andyvwhitman.com`
and a cookie jar `cookies.txt` from a login.

Contents: [Status](#get-apiaistatus) · [Chat](#post-apiaichat) · [A chat turn](#a-chat-turn) · [Consuming the stream](#consuming-the-stream-in-python) ·
[Conversations](#conversations) · [Digest](#digest) · [Usage](#get-apiaiusage-admin) · [Errors](#errors) · [Limits and budgets](#limits-and-budgets)

## What the model can do

Claude answers with a fixed set of read-only tools; it cannot change anything. The ten tools are the same ones the MCP
server exposes (descriptions and arguments are in `GET /mcp` `tools/list`, see [MCP: connect your own Claude](mcp.md#the-tools)):

`system_status`, `list_frequencies`, `search_transcripts`, `list_transmissions`, `get_recordings`, `get_conversation`,
`activity_stats`, `list_trains`, `get_train`, `station_board`.

Answers cite recordings as `[rec:41207]`. The server checks each cited id against what the tools returned during the
conversation and reports it as `verified` or not in the `citations` event. Transcripts are machine speech-to-text:
names and numbers may be wrong.

## `GET /api/ai/status`

Any role. Cheap; the Ask panel calls it when it opens. It also gives the browser its id (see
[conversations](#conversations)).

```json
{
  "enabled": true,
  "reason": null,
  "chat": true,
  "chat_reason": null,
  "digest": true,
  "digest_reason": null,
  "model": "claude-opus-5-5",
  "digest_model": "claude-opus-5-5",
  "windows": [1, 3],
  "fresh_min": 15,
  "spend": null,
  "mcp": {"enabled": true, "url": "https://dispatch.andyvwhitman.com/mcp"}
}
```

| Field | Meaning |
|---|---|
| `enabled` | The server can reach Claude: a key is set and Anthropic has not rejected it |
| `reason` | Why not, when `enabled` is false: `"no_api_key"` or `"bad_api_key"` (Anthropic answered 401 or 403; AI stays off until the server restarts). Otherwise `null` |
| `chat`, `chat_reason` | Whether this caller can ask now. `chat_reason` is `null`, `"no_api_key"`, `"bad_api_key"`, `"viewers_off"` (a viewer, and chat is admin-only on this server), `"budget_zero"` (the chat budget is 0) or `"budget_exhausted"` |
| `digest`, `digest_reason` | The same for generating a digest; reasons are `null`, `"no_api_key"`, `"bad_api_key"`, `"budget_zero"`, `"budget_exhausted"` |
| `model`, `digest_model` | The model ids in use |
| `windows` | The digest windows in hours: `[1, 3]` |
| `fresh_min` | A digest younger than this many minutes is served as is (default 15) |
| `spend` | `null` for a viewer. For an admin, today's spend and caps (below) |
| `mcp` | Whether `/mcp` is on, and its address. The address is fixed in the code as `https://dispatch.andyvwhitman.com/mcp`; it is not derived from `SDRVIZ_PUBLIC_URL` |

`spend` for an admin:

```json
{
  "chat_usd": 0.4121,
  "chat_limit_usd": 2.0,
  "digest_usd": 0.0873,
  "digest_limit_usd": 1.0,
  "resets_at": "2026-11-23T00:00:00-05:00"
}
```

The day is the Eastern calendar day; spend resets at Eastern midnight.

## `POST /api/ai/chat`

Any role (unless the server limits chat to admins). Asks one question and streams the answer as server-sent events
(`text/event-stream`).

Request body:

```json
{"conversation_id": null, "text": "What was said about train 2150 this morning?"}
```

| Field | Type | Notes |
|---|---|---|
| `conversation_id` | string or `null` | Omit or `null` to start a conversation; send the id from the `start` event to continue one |
| `text` | string | 1 to 2000 characters after trimming. Anything else is a `422` in FastAPI's list form (see [README.md](README.md#conventions)) |

Refusals that happen before the stream starts are ordinary JSON responses `{"detail": "...", "code": "..."}` (see
[Errors](#errors)). Once the stream has started, the status is `200` and problems arrive as an `error` event.

Response headers: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`. A comment
line `: ping` is sent every 15 seconds while nothing else is happening, so proxies keep the connection open. Ignore
lines that start with `:`.

### Events

Each event is `event: <name>` and one `data:` line of compact JSON, then a blank line. A stream always ends with
exactly one `done` or one `error` event, after which the server closes it. The events, in the order they can occur:

| Event | When | `data` fields |
|---|---|---|
| `start` | First, once | `conversation_id`, `title`, `restarted` |
| `status` | Each time Claude begins a tool call | `tool`, `label` |
| `text` | Many times; the answer in pieces | `delta` |
| `citations` | Once, just before `done`, if the answer cites any recording | `items` |
| `done` | Last, on success | `stop_reason`, `cost_usd` |
| `error` | Last, on failure | `code`, `message` |

`start`:

```
event: start
data: {"conversation_id":"3f6c0f1d2a4b4f0f9d7e5c1a8b2e4d60","title":"What was said about train 2150 this morning?","restarted":false}
```

`title` is the first 60 characters of the conversation's first question. `restarted` is `true` when you sent a
`conversation_id` but the server started a fresh conversation instead, because the old one was begun under a
different prompt version or model (the new `conversation_id` is in this event; use it from now on).

`status` (one per tool call, so a step with several parallel calls gives several events; `label` is for display):

```
event: status
data: {"tool":"search_transcripts","label":"SEARCHING TRANSCRIPTS"}
```

`text`:

```
event: text
data: {"delta":"Train 2150 was mentioned twice on the Amtrak NEC channel "}
```

Append the `delta` values in order to build the answer. The text between tool calls is part of the same answer. The
answer may contain `[rec:ID]` markers.

`citations`:

```
event: citations
data: {"items":[{"id":41207,"time":"2026-11-22T08:14:31-05:00","freq":"amtk-nec-road","label":"Amtrak NEC Road","verified":true},{"id":99999,"time":null,"freq":null,"label":null,"verified":false}]}
```

One item per distinct cited id, in order of first use. `verified` is `true` when a tool returned that recording in this
conversation (then `time`, `freq` and `label` are filled); `false` means the model cited an id it was never given, so
treat it as unreliable (`time`, `freq` and `label` are `null`). A recording is fetched with
`GET /api/recordings/{id}` ([REST API](rest.md#recordings)). A citation may also carry a time, as `[rec:41207@08:14]`;
the marker is matched on the id.

`done`:

```
event: done
data: {"stop_reason":"end_turn","cost_usd":0.1842}
```

| `stop_reason` | Meaning |
|---|---|
| `end_turn` | Claude finished its answer |
| `max_steps` | The turn reached the tool-step limit (8 by default). The last tool calls were not run; the answer may be partial |
| `max_cost` | The turn reached the per-question cost cap (`$0.50` by default). The same applies |

`cost_usd` is the cost of the whole turn, rounded to 4 decimals.

`error` (nothing from a turn that ends in an error is stored, so that question does not count towards the
conversation's turns and its cost is not recorded, but it does count towards the hourly question limit):

```
event: error
data: {"code":"upstream_busy","message":"Claude is busy. Try again in a minute."}
```

| `code` | Meaning |
|---|---|
| `refused` | Claude declined to answer this question |
| `truncated` | The answer was cut off before it finished; ask a narrower question |
| `upstream_busy` | Anthropic rate-limited or overloaded; try again in a minute |
| `upstream_error` | Anthropic could not be reached, timed out, or returned something unusable, or the server hit an unexpected error |
| `bad_api_key` | Anthropic rejected the server's key. AI is off for everyone until the server restarts with a good key |

`message` is a sentence safe to show a person. It never contains the upstream response or the key.

### `curl` example

`-N` turns off curl's buffering. Keep the cookie jar in both directions (`-b` and `-c`): the server stores a random
browser id in the session cookie, and conversations belong to that id.

```sh
curl -N -b cookies.txt -c cookies.txt -X POST https://dispatch.andyvwhitman.com/api/ai/chat \
  -H 'Content-Type: application/json' \
  -d '{"text": "How busy was the radio in the last hour?"}'
```

```
event: start
data: {"conversation_id":"3f6c0f1d2a4b4f0f9d7e5c1a8b2e4d60","title":"How busy was the radio in the last hour?","restarted":false}

event: status
data: {"tool":"activity_stats","label":"COUNTING TRAFFIC"}

event: text
data: {"delta":"Between 13:00 and 14:00 there were "}

...

event: done
data: {"stop_reason":"end_turn","cost_usd":0.0961}
```

## A chat turn

Claude may call tools several times before it answers. The server runs the tools itself (read-only, against the
database and the live train data) and keeps streaming. The turn is stored only when it finishes.

```mermaid
sequenceDiagram
    participant B as Client
    participant S as sdrviz API
    participant C as Claude
    participant T as Tools (read-only)
    B->>S: POST /api/ai/chat {text}
    S->>S: checks: AI on, role, budget, conversation, busy, hourly limit
    alt a check fails
        S-->>B: 4xx or 503 JSON {detail, code}
    else accepted
        S-->>B: 200 text/event-stream, event start
        loop until Claude answers without a tool call, or a limit is reached
            S->>C: messages + tools (streamed)
            C-->>S: text deltas
            S-->>B: event text
            C-->>S: tool_use block
            S-->>B: event status (tool, label)
            S->>T: run the tool(s) of this step
            T-->>S: results (JSON text, at most 24,000 characters)
        end
        S->>S: store the turn and its cost
        S-->>B: event citations (if any), event done
    end
```

Details that follow from the code:

- Tool calls of one step run together. If Claude asks for tools after the step limit or the cost cap is reached, they
  are not run and the turn ends with `max_steps` or `max_cost`.
- A tool that fails (bad argument, unknown frequency, window too long) does not end the turn: the message goes back to
  Claude, which can retry.
- If your client disconnects, the server finishes the turn anyway and stores it (the money is already spent). Fetch it
  with `GET /api/ai/conversations/{id}`.

## Consuming the stream in Python

`pip install httpx`. This reads the stream, prints the answer as it arrives, and returns the conversation id.

```python
import json

import httpx

BASE = "https://dispatch.andyvwhitman.com"


def ask(client: httpx.Client, text: str, conversation_id: str | None = None) -> str | None:
    body = {"conversation_id": conversation_id, "text": text}
    with client.stream("POST", "/api/ai/chat", json=body, timeout=None) as response:
        if response.status_code != 200:  # refused before the stream: JSON with detail and code
            response.read()
            raise RuntimeError(f"{response.status_code} {response.json()}")
        event = None
        for line in response.iter_lines():
            if line.startswith("event: "):
                event = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
                if event == "start":
                    conversation_id = data["conversation_id"]
                elif event == "status":
                    print(f"\n[{data['label']}]", end="", flush=True)
                elif event == "text":
                    print(data["delta"], end="", flush=True)
                elif event == "citations":
                    cited = ", ".join(f"{i['id']}{'' if i['verified'] else '?'}" for i in data["items"])
                    print(f"\nrecordings: {cited}")
                elif event == "done":
                    print(f"\n({data['stop_reason']}, ${data['cost_usd']})")
                elif event == "error":
                    raise RuntimeError(f"{data['code']}: {data['message']}")
            # blank lines separate events; lines starting with ":" are keep-alive pings
    return conversation_id


with httpx.Client(base_url=BASE) as client:
    client.post("/api/auth/login", json={"password": "YOUR_PASSWORD"}).raise_for_status()
    first = ask(client, "What was said about train 2150 this morning?")
    ask(client, "And on the Baltimore channels?", conversation_id=first)
```

The client keeps the session cookie in its jar, including the browser id the server adds to it, so the follow-up
question finds the first conversation.

## Conversations

A conversation is a thread of questions and answers that Claude sees in full, so a follow-up can say "that train".
Conversations belong to a **browser id**: a random value the server puts in the signed session cookie
(`sdrviz_session`) the first time it is needed (`GET /api/ai/status` or a chat). There are no accounts. Consequences:

- Another browser, another cookie jar, or a cleared cookie sees none of your conversations. The session cookie lasts 14
  days, and logging out clears it; after either, the old conversations are no longer reachable (they are deleted
  after the retention period).
- Asking about someone else's conversation id is `404 not_found`, the same as an id that does not exist.
- A conversation is stored with its first finished turn, so a question that fails leaves nothing behind.
- A conversation is pinned to the prompt version and model it began with. Continuing one after either changes starts a
  new conversation (`restarted: true`).
- A conversation holds at most 30 turns (`SDRVIZ_AI_CONVERSATION_MAX_TURNS`); then `409 conversation_full`.
- Conversations and digests are deleted after 30 days without use (`SDRVIZ_AI_RETENTION_DAYS`). The cleanup runs when a
  new conversation is started.

### `GET /api/ai/conversations`

This browser's conversations, newest first, at most 50. Empty list when the browser has none.

```json
[
  {
    "id": "3f6c0f1d2a4b4f0f9d7e5c1a8b2e4d60",
    "title": "What was said about train 2150 this morning?",
    "created_at": "2026-11-22T09:02:11-05:00",
    "updated_at": "2026-11-22T09:04:40-05:00",
    "turns": 2
  }
]
```

### `GET /api/ai/conversations/{id}`

One of this browser's conversations, as text only: your questions and Claude's answers. The tool traffic, Claude's
reasoning and the time notes are left out, and all the answer text of one question is one message.

```json
{
  "id": "3f6c0f1d2a4b4f0f9d7e5c1a8b2e4d60",
  "title": "What was said about train 2150 this morning?",
  "created_at": "2026-11-22T09:02:11-05:00",
  "messages": [
    {"role": "user", "text": "What was said about train 2150 this morning?", "citations": [], "created_at": "2026-11-22T09:02:11-05:00"},
    {
      "role": "assistant",
      "text": "Train 2150 was mentioned twice ... [rec:41207]",
      "citations": [{"id": 41207, "time": "2026-11-22T08:14:31-05:00", "freq": "amtk-nec-road", "label": "Amtrak NEC Road", "verified": true}],
      "created_at": "2026-11-22T09:02:19-05:00"
    }
  ]
}
```

`404` `{"detail": "No such conversation.", "code": "not_found"}` for an unknown or foreign id.

### `DELETE /api/ai/conversations/{id}`

Deletes the conversation and its messages. `204`, or the same `404`. Spend records are kept.

## Digest

A digest is a short summary of what the radio carried in the last 1 or 3 hours: a headline, topics with the
recordings behind each, and a note on transcript quality. `window` is the number of hours and must be `1` or `3`.

### `GET /api/ai/digest?window=1`

Any role. Returns the newest stored digest for the window. **It never calls Claude and never costs anything**, so a page
can show it freely.

- `404` `{"detail": "No digest has been made for this window yet.", "code": "no_digest"}` when none exists.
- `422` `{"detail": "window must be 1 or 3", "code": "bad_window"}` for any other window (a non-number gives FastAPI's
  list form).
- A failed attempt is never served; `GET` skips it and returns the last good or quiet one.

```json
{
  "id": 17,
  "window_hours": 3,
  "since": "2026-11-22T11:05:09-05:00",
  "until": "2026-11-22T14:05:09-05:00",
  "generated_at": "2026-11-22T14:05:09-05:00",
  "age_s": 312,
  "fresh": true,
  "state": "done",
  "model": "claude-opus-5-5",
  "headline": "Slow orders on the NEC south of Baltimore; one late Acela",
  "topics": [
    {
      "title": "Slow order near Bowie",
      "summary": "The dispatcher issued a 30 mph slow order between MP 98 and MP 101 for track work.",
      "frequency_ids": ["amtk-nec-road"],
      "first_at": "2026-11-22T12:41:00-05:00",
      "last_at": "2026-11-22T13:02:00-05:00",
      "recording_ids": [41102, 41120],
      "confidence": "medium",
      "recordings": [
        {"id": 41102, "time": "2026-11-22T12:41:07-05:00", "freq": "amtk-nec-road", "label": "Amtrak NEC Road"},
        {"id": 41120, "time": "2026-11-22T13:02:44-05:00", "freq": "amtk-nec-road", "label": "Amtrak NEC Road"}
      ]
    }
  ],
  "quality_note": "About a third of the transmissions were too short or garbled to use.",
  "stats": {
    "transmissions": 212,
    "with_text": 150,
    "noise": 41,
    "used": 138,
    "omitted": 0,
    "pending": 3,
    "by_frequency": [{"freq": "amtk-nec-road", "label": "Amtrak NEC Road", "tx": 120, "airtime_s": 614.2}]
  }
}
```

| Field | Meaning |
|---|---|
| `id` | Row id of the stored digest |
| `window_hours` | 1 or 3 |
| `since`, `until` | The window, local time with offset (`until` is when it was made) |
| `generated_at` | When the digest was made, or last confirmed current (see the rules below) |
| `age_s` | Seconds since `generated_at` at the time of the request |
| `fresh` | `age_s` is below `fresh_min` minutes |
| `state` | `"done"` (made by Claude) or `"quiet"` (too little traffic; no call was made) |
| `model` | The model that wrote it; empty for a quiet digest |
| `headline` | One line |
| `topics` | The topics, possibly none |
| `quality_note` | A sentence on how usable the transcripts were; may be empty |
| `stats` | What the window held: `transmissions` (all), `with_text`, `noise` (dropped as noise), `used` (shown to Claude), `omitted` (left out to fit), `pending` (not yet transcribed), and `by_frequency` with `tx` and `airtime_s` |

Each topic:

| Field | Meaning |
|---|---|
| `title`, `summary` | Text |
| `frequency_ids` | Frequency ids involved. Ids that were not in the window's data are removed |
| `first_at`, `last_at` | When the topic began and ended, as Claude wrote them (a time string; not guaranteed to be a full ISO 8601 value) |
| `recording_ids` | The recordings behind the topic. Ids that were not in the window's data are removed |
| `confidence` | `"low"`, `"medium"` or `"high"` |
| `recordings` | The same recordings, filled in by the server: `id`, `time`, `freq`, `label`. Use it to link without a second request |

A `quiet` digest has `topics: []`, an empty `model`, and a headline such as `"Quiet: 2 usable transmissions"`.

### `POST /api/ai/digest`

Any role. Body `{"window": 1}` or `{"window": 3}` (anything else is a `422` in FastAPI's list form). Returns the same
object as `GET`, making a new digest only when it has to. It can take many seconds when it calls Claude.

The rules, in order:

1. If the newest good (done or quiet) digest for the window is younger than `fresh_min` minutes (15), return it. No
   call.
2. If the last attempt failed less than 2 minutes ago and is newer than the last good digest, do not retry yet: return
   the last good digest if there is one (stale), else `502 digest_failed`.
3. Collect the window's transcripts. If they are identical to what the last good digest was made from (same input
   hash), return that digest with `generated_at` moved to now. No call.
4. If fewer than 3 usable transmissions: store and return a `quiet` digest. No call.
5. If the digest budget is gone: `503 budget_exhausted`.
6. Otherwise call Claude once. On success store and return a `done` digest and record the cost. On failure store a
   failed attempt and return the last good digest if there is one (stale, `fresh` false), else `502 digest_failed`.

Only one digest call per window runs at a time: a second caller while one is running waits and gets the same
result. A caller that leaves does not cancel the call.

Because a stale digest is returned on failure, check `fresh` or `age_s` if you need to know whether the refresh
worked.

## `GET /api/ai/usage` (admin)

Spend per Eastern day, newest first. `days` is 1 to 90 (default 14); days with no AI calls are not listed.

```json
{"days": [{"date": "2026-11-22", "chat_usd": 0.4121, "digest_usd": 0.0873, "calls": 9}]}
```

`calls` counts chat turns and digest calls together. A viewer gets `403 {"detail": "Admin only"}`. This route is
not in the original plan; it was added for the Settings card.

## Errors

Refusals before a stream (and every digest and conversation error) are JSON with a stable `code`:

```json
{"detail": "Today's AI chat budget is used up. It resets at 12:00 AM Eastern.", "code": "budget_exhausted"}
```

`detail` is a sentence to show a person; match on `code`. (Errors from the rest of `/api`, such as 401, 403 for admin
routes and FastAPI validation, keep their usual shape without `code`; see [README.md](README.md#conventions).)

| Status | `code` | Where | Meaning |
|---|---|---|---|
| 503 | `ai_off` | chat, digest `POST` | No key, or Anthropic rejected it |
| 403 | `chat_not_allowed` | chat | A viewer asked and the server limits chat to admins |
| 404 | `not_found` | chat, conversations | No such conversation, or it is another browser's |
| 409 | `conversation_full` | chat | The conversation has reached 30 turns; start a new one |
| 409 | `busy` | chat | This browser's last question is still being answered (one at a time) |
| 429 | `rate_limited` | chat | Over the hourly question limit. `Retry-After` gives the seconds |
| 503 | `budget_exhausted` | chat, digest `POST` | Today's budget is used up (resets at Eastern midnight), or the budget is set to zero. The `detail` says which |
| 404 | `no_digest` | digest `GET` | No stored digest for the window |
| 422 | `bad_window` | digest `GET` | `window` is not 1 or 3 |
| 502 | `digest_failed` | digest `POST` | Claude failed and there is no earlier digest to serve |

The checks run in this order for chat: AI on, role, today's chat budget, conversation lookup and limits, then
`busy`, then the hourly limit. A question refused for any of these costs nothing and does not count towards the
hourly limit.

## Limits and budgets

All are server settings (see `deploy/README.md` in the repository); the defaults are:

| Limit | Default | Setting |
|---|---|---|
| Chat budget per Eastern day | $2.00 (0 turns chat off) | `SDRVIZ_AI_CHAT_DAILY_USD` |
| Digest budget per Eastern day | $1.00 (0 turns digest generation off) | `SDRVIZ_AI_DIGEST_DAILY_USD` |
| One question's cost | $0.50. The turn stops after the step that crosses it (`max_cost`) | `SDRVIZ_AI_QUESTION_MAX_USD` |
| Tool steps per question | 8 (`max_steps`) | `SDRVIZ_AI_MAX_TOOL_STEPS` |
| Questions per browser per hour | 20, sliding window, kept in memory (a restart clears it) | `SDRVIZ_AI_CHAT_PER_HOUR` |
| Questions at once per browser | 1 | fixed |
| Turns per conversation | 30 | `SDRVIZ_AI_CONVERSATION_MAX_TURNS` |
| Viewers may chat | yes | `SDRVIZ_AI_CHAT_VIEWERS` |
| Retention of conversations and digests | 30 days | `SDRVIZ_AI_RETENTION_DAYS` |
| Digest freshness | 15 minutes | `SDRVIZ_AI_DIGEST_FRESH_MIN` |
| Question length | 2000 characters | fixed |
| Tool result size | 24,000 characters; longer results drop rows from the end and say `"truncated": true` | fixed |

The budget is checked before a question starts, so one question can take a day's spend slightly past the cap; the next
one is then refused. Budgets only count what the server's key spent (chat and digest). The [MCP](mcp.md) server uses
no Claude calls of its own: the person's own client pays for those.

# Authentication and roles

sdrviz uses one shared password per role and a signed session cookie. There are no user accounts or OAuth. Receiver
nodes do not use this at all; they have their own credentials ([nodes.md](nodes.md)). The one exception to the
session is the MCP server at `/mcp`, which uses bearer tokens (below).

## Auth flow

```mermaid
sequenceDiagram
    participant C as Client
    participant S as sdrviz backend
    C->>S: POST /api/auth/login {"password": "..."}
    alt password matches
        S-->>C: 204 + Set-Cookie sdrviz_session=...
    else wrong password
        S-->>C: 401 {"detail": "Wrong password"}
    end
    C->>S: GET /api/... (Cookie: sdrviz_session=...)
    S-->>C: 200 JSON
    C->>S: WebSocket /ws/live (Cookie: sdrviz_session=...)
    S-->>C: accept, then hello + snapshot
    Note over C,S: no cookie or a bad one: socket accepted, then closed with code 4401
    C->>S: POST /api/auth/logout
    S-->>C: 204 (session cleared)
```

## Endpoints

These three are the only `/api` calls that work without a session.

### `POST /api/auth/login`

Body: `{"password": "YOUR_PASSWORD"}` (at most 256 characters). Answers `204 No Content` and sets the cookie.

| Status | When |
|---|---|
| 204 | Password accepted; the role is in the cookie |
| 401 | `{"detail": "Wrong password"}` |
| 422 | Body is not `{"password": <string>}` |
| 429 | Too many wrong passwords recently. `Retry-After` gives the seconds to wait. |
| 423 | Locked out after repeated wrong passwords. `Retry-After` gives the seconds left. |

### `POST /api/auth/logout`

Clears the session cookie. Always `204`.

### `GET /api/auth/session`

Works with or without a session. Use it to find out who you are.

```json
{"authenticated": true, "sim": true, "role": "viewer", "version": "0.1.0", "commit": "c36afb0"}
```

| Field | Type | Meaning |
|---|---|---|
| `authenticated` | bool | A valid session cookie was sent |
| `role` | `"viewer"`, `"admin"` or `null` | `null` when not logged in |
| `sim` | bool | `true` when the server plays back a recorded day (replay mode), `false` when it serves live nodes. Same value as `sim` in `GET /api/system` |
| `version` | string | The server version. The footer shows it as `BUILD <version>` |
| `commit` | string or `null` | The short git hash, or `null` when the server has no git checkout (the container) |

## The cookie

| Property | Value |
|---|---|
| Name | `sdrviz_session` |
| Content | Signed (Starlette `SessionMiddleware`), body is base64 JSON such as `{"user": "viewer"}`. Signed, not encrypted. |
| Lifetime | 14 days (`Max-Age=1209600`), `HttpOnly`, `SameSite=Lax`, `Secure` on an `https://` deployment |
| Scope | `/` |

Sessions are stateless: logout only asks the client to drop the cookie. A copy of the cookie stays valid until it
expires or the server's secret changes. Non-browser clients should store the `Set-Cookie` value and send it as a
`Cookie` header, including on the WebSocket handshake.

## Roles

The server has a viewer password and, optionally, an admin password (`SDRVIZ_PASSWORD`, `SDRVIZ_ADMIN_PASSWORD`).
The role is decided by which password you send.

- Both passwords set: the viewer password logs in as `viewer`, the admin password as `admin`.
- Only the viewer password set: it logs in as `admin` (single-password mode). Everyone is an admin.

### What a viewer may do

- Every `GET` under `/api` except those listed below as admin only.
- Open `/ws/live` and use all of its client ops, including `listen`, `audio`, `watch`, and hold-to-listen
  (`listen_hold`, `listen_release`). Choosing which node you listen to is per connection and changes nothing shared.
- `POST /api/feeds/{id}/ack` (acknowledge a feed fault).

### What only an admin may do

| Area | Calls |
|---|---|
| Frequencies | `POST /api/frequencies`, `POST /api/frequencies/from-channel`, `PUT` and `DELETE /api/frequencies/{id}`, `PUT` and `DELETE /api/frequencies/{id}/assignments/{feed_id}` |
| Feeds | `POST /api/feeds`, `PUT` and `DELETE /api/feeds/{id}` |
| Nodes | everything under `/api/nodes`, including the GET calls |
| Receiver | `GET` and `PUT /api/radio/settings` |
| Replay clock | `POST /api/sim/jump` |
| Transit sources | `GET`, `POST`, `PUT`, `DELETE` under `/api/transit/sources`, and `POST /api/transit/sources/{id}/refresh` |

Every one answers `403 {"detail": "Admin only"}` to a viewer and `401` without a session.

## The browser id

The first call to `GET /api/ai/status` or `POST /api/ai/chat` adds a random `ai_owner` value to the session cookie
(the cookie's JSON body becomes, for example, `{"user": "viewer", "ai_owner": "9c1f..."}`). It is what ties AI
conversations to a browser: there are no accounts, so another browser or a cleared cookie sees none of them. It is not
a login and gives no rights. Programs must keep the cookie jar between calls, including the updated `Set-Cookie`
([ai.md](ai.md#conversations)).

## MCP bearer tokens

`/mcp` does not use the session cookie. It takes `Authorization: Bearer sdrviz_mcp_...` and nothing else.

- **Who creates them.** Only an admin: Settings, AI ACCESS, or `POST /api/mcp/tokens` (admin session). `GET
  /api/mcp/tokens` lists them (name, first 16 characters, created, last used, expiry; never the secret) and `DELETE
  /api/mcp/tokens/{id}` revokes one. A viewer gets `403 {"detail": "Admin only"}`.
- **What a token is.** `sdrviz_mcp_` plus 43 random URL-safe characters. The server stores only its SHA-256 hash, so a
  lost token cannot be recovered; it can only be replaced. It may expire after 30, 90 or 365 days, or never.
- **What it opens.** `/mcp` and nothing else: the ten read-only tools and one prompt ([mcp.md](mcp.md)). A token sent to
  any `/api` route is `401`, and a session cookie sent to `/mcp` is `401`.
- **Failures.** No or bad token: `401 {"detail": "Invalid or missing token"}` with `WWW-Authenticate: Bearer`. Over
  60 calls a minute on one token: `429` with `Retry-After`. Repeated bad tokens from one address are locked out by the
  same limiter as login attempts (below).

## Rate limiting and lockout

Wrong passwords are counted per client address, in memory (lost on restart).

| Rule | Result |
|---|---|
| 5 wrong passwords within 60 s | `429` until the oldest of them is 60 s old |
| 15 wrong passwords within 15 min | `423` for 15 min |
| A correct password | Clears the client's count |

Behind a reverse proxy the "client address" is whatever the server sees; it is only the real client when the
server runs with proxy headers enabled.

## WebSocket authentication

`/ws/live` reads the same cookie. The server accepts the connection first and then closes it with code `4401` if the
cookie is missing or invalid, so a client can tell "not logged in" from a network error. A browser-style `Origin`
header that does not match the site closes the handshake (code 1008). `/ws/node` does not use the cookie; see
[nodes.md](nodes.md#authentication).

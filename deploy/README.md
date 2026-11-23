# Deploying sdrviz with Docker Compose

Two containers: `caddy` (TLS, the built Svelte app, proxy for `/api` and `/ws`) and `api` (FastAPI).
State lives in three named volumes: `data` (SQLite, transit caches, audio), `caddy_data` (certificates), `caddy_config`.

## Run on a laptop

```sh
cd deploy
cp .env.example .env        # then set SDRVIZ_PASSWORD and SDRVIZ_SECRET
docker compose up --build
```

Open https://localhost (accept the warning: Caddy signs with its own CA). If ports 80 or 443 are taken, set
`SDRVIZ_HTTP_PORT` and `SDRVIZ_HTTPS_PORT` in `.env` and open `https://localhost:<port>`.

Stop with `docker compose down` (add `-v` to also delete the data volumes).

## What changes on a server

- `SDRVIZ_DOMAIN` is the real host name; DNS must point at the server and ports 80 and 443 must be open, then
  Caddy gets a Let's Encrypt certificate by itself.
- Use a long `SDRVIZ_PASSWORD` and a random `SDRVIZ_SECRET`. Keep `.env` mode 0600.
- The API port 8100 is not published; only Caddy is reachable.
- Litestream backups are set aside for now.

## On Hetzner Cloud

1. Once, in the console: create a project, then an API token in it (Read & Write). On your Mac:
   `brew install hcloud` and `hcloud context create sdrviz` (paste the token).
2. `deploy/hetzner/provision.sh`: creates the SSH key, private network, firewall (80, 443 and 22 open; SSH is key only,
   using the first key in ~/.ssh/*.pub), a 20 GB Volume and the server in Ashburn, then prints the IP. Safe to re-run. Settings are at the top of the script.
3. Add an A record (and AAAA) for your subdomain pointing at that IP.
4. `scp deploy/server/setup.sh root@<ip>:` then `ssh root@<ip> 'bash setup.sh sdrviz.<yourdomain>'`. It installs
   Docker and git, keeps Docker's storage (database, certificates) on the Volume, clones the repo to /opt/sdrviz,
   writes `deploy/.env` with a generated password (printed once) and starts the stack. Re-run it to update.

The server clones from GitHub, so push `main` first. No VPN: SSH is open to the internet with password login turned off (keys only). To narrow it, re-run
provision.sh with `SDRVIZ_SSH_FROM=<your ip>/32`. A new server's `.env` has `SDRVIZ_SIM=false`: no simulated radio, feeds or trains, only real transit data and your nodes.

## AI over the radio (optional)

Ask, the digest and the MCP server ship with the app. Without an Anthropic API key, Ask and the digest are off (the
panel says so) and everything else works. MCP does not need the key: it only reads the database for the person who
connects ([docs/api/mcp.md](../docs/api/mcp.md)).

**Turn AI on.** Add the key to the server's `deploy/.env` (mode 0600, never in git) and recreate the api container. Use a dedicated Console workspace key with a monthly
spend limit, so the account itself caps the cost. `docker compose restart api` does not re-read `.env`; `up -d` does:

```sh
echo 'ANTHROPIC_API_KEY=sk-ant-...' >> deploy/.env     # on the server; your own key
docker compose up -d api                               # recreates the api container with the new environment
```

Then check `GET /api/ai/status`: `"enabled": true`. Never put the key in the repository, in `compose.yml`, in
`.env.example` or in an image. An empty value counts as no key. If Anthropic rejects the key, AI turns itself off (`reason:
"bad_api_key"`) until the api is recreated. To turn AI off again, remove the line (or empty it) and run `docker compose up -d api`.

Compose supplies a default for every setting below, so none has to be in `.env`. A variable set in `.env` replaces its
default. The settings are read by the api container as `SDRVIZ_*` variables (the key as `ANTHROPIC_API_KEY`).

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | empty (AI off) | The Anthropic key. `SDRVIZ_ANTHROPIC_API_KEY` also works when the app is run outside compose |
| `SDRVIZ_AI_MODEL` | `claude-opus-5-5` | Model for Ask |
| `SDRVIZ_AI_DIGEST_MODEL` | `claude-opus-5-5` | Model for the digest |
| `SDRVIZ_AI_CHAT_EFFORT` | `medium` | Reasoning effort for Ask |
| `SDRVIZ_AI_DIGEST_EFFORT` | `low` | Reasoning effort for the digest |
| `SDRVIZ_AI_CHAT_DAILY_USD` | `2.00` | Ask budget per Eastern day; `0` turns Ask off |
| `SDRVIZ_AI_DIGEST_DAILY_USD` | `1.00` | Digest budget per Eastern day; `0` stops new digests |
| `SDRVIZ_AI_QUESTION_MAX_USD` | `0.50` | One question stops once it has cost this much |
| `SDRVIZ_AI_CHAT_VIEWERS` | `true` | `false`: only admins may ask |
| `SDRVIZ_AI_CHAT_PER_HOUR` | `20` | Questions per browser per hour |
| `SDRVIZ_AI_MAX_TOOL_STEPS` | `8` | Tool rounds per question |
| `SDRVIZ_AI_CONVERSATION_MAX_TURNS` | `30` | Questions per conversation |
| `SDRVIZ_AI_RETENTION_DAYS` | `30` | Conversations and digests are deleted after this many days without use |
| `SDRVIZ_AI_DIGEST_FRESH_MIN` | `15` | A digest younger than this is reused |
| `SDRVIZ_MCP_ENABLED` | `true` | `false`: `/mcp` answers 404 |
| `SDRVIZ_MCP_CALLS_PER_MINUTE` | `60` | MCP calls per token per minute |

What each does is in [docs/api/ai.md](../docs/api/ai.md#limits-and-budgets) and [docs/api/mcp.md](../docs/api/mcp.md#limits).
The spend is on your Anthropic account; the budgets are a cap, and the Settings page (AI ACCESS) shows today's spend.

**Caddy.** `deploy/caddy/Caddyfile` has two blocks for the streaming routes, above the general `/api/*` block:

- `handle /api/ai/*` proxies to the api with `flush_interval -1`, so the chat's event stream reaches the browser as it is
  written instead of being buffered.
- `handle /mcp*` does the same for MCP and also limits the request body to 64 KB (`request_body { max_size 64KB }`).

MCP checks the `Host` header: it must be the site's host from `SDRVIZ_PUBLIC_URL` (or localhost), or the answer is `421`.
Keep `SDRVIZ_PUBLIC_URL` equal to the public address. Validate a changed Caddyfile before deploying with
`docker compose run --rm caddy caddy validate --config /etc/caddy/Caddyfile`.

**Before upgrading to a version with AI**, back up the database once; the first start creates the new tables and the
transcript search index (`recording_fts`) and fills it from existing recordings:

```sh
docker compose exec api python -c "import sqlite3; s=sqlite3.connect('/data/db/sdrviz.sqlite'); d=sqlite3.connect('/data/db/pre-ai.sqlite'); s.backup(d); d.close()"
```

## LAN receiver

Set `SDRVIZ_RTLTCP_HOST` (for example `sdr.local`) in `.env` and the API container streams from that rtl_tcp server.
The container must be able to resolve and reach that host.

## Notes

- The API image has no `.env`, tests or `node_modules`. Check: `docker compose run --rm --entrypoint ls api -a /srv/sdrviz`.
- The API healthcheck uses `/api/auth/session` until a dedicated `/api/health` route exists.

# Sprint 7 brief: AI over the radio (owner request, 2026-11-22)

Owner's words: "A capability I'd like to architect in is AI integration. I want 2 things, I want to be able to connect
to the backend through a chatbot window and ask questions about transmissions, stats, gtfs data, but most importantly,
what is or has been discussed by people on frequency (this taps into the transcribed message text). The other thing is
I'd like to eventually be able to poll the same thing - what is being discussed on frequency over the last hour or
three hours for example, directly in the frontend."

The owner asked for a backend engineer, a data engineer, an MCP engineer and an AI engineer to architect it, a sprint
planned around it, and the sprint executed with full authority given to a product manager agent.

## Two capabilities

1. **Ask:** a chat window in dispatch (and an MCP server so outside AI clients can connect to the backend) answering
   questions about transmissions, stats, GTFS/transit data, and above all what people said on frequency (transcripts).
2. **Digest:** "what is being discussed on frequency over the last 1 h / 3 h", shown directly in the frontend.

## Ground facts

- Backend: FastAPI + SQLModel + SQLite (`/data/db/sdrviz.sqlite` in production), Python 3, pythonic and simple code is
  the owner's rule. `Recording` (backend/app/models.py) has `transcript`, `transcript_state`, `node_id`, feed lat/lon,
  frequency/channel ids, start time. Transcripts come from faster-whisper on the server. Production: ~26k recordings,
  sim off, one Pi node (SDR-01) recording the 8-9 NEC frequencies around DC; GTFS-RT transit for Amtrak, MARC, VRE,
  Brightline (backend/app/transit). API docs for outside developers: docs/api/*.md.
- Auth: session cookie, roles admin and viewer (docs/api/auth.md). Live WebSocket /ws/live.
- Frontend: Svelte 5 + TS, HUD design language directed by the gmunk-director agent (docs/sprint-6/direction.md).
- Deployment: Hetzner VM, docker compose (deploy/), Caddy in front (`/api/*` and `/ws/*` to the API). Secrets live in
  the server's .env and never in the repo or chat.
- Claude API: the Anthropic Python SDK (`anthropic`). Default model `claude-opus-5-5` (model choice and any cheaper
  model are the owner's call; make the model a setting). Skill reference for exact SDK usage, read before writing any
  Claude code: /private/tmp/claude-501/bundled-skills/2.1.322/6a18ccad9f076af47be1a4a12e176329/claude-api/
  (SKILL is summarised there; read python/claude-api/README.md, python/claude-api/tool-use.md,
  python/claude-api/streaming.md, shared/tool-use-concepts.md, shared/prompt-caching.md, shared/agent-design.md).
  Opus 5.5: adaptive thinking only (cannot disable; control with `output_config.effort`, default medium), no forced
  tool_choice (use auto + strict tools), no assistant prefill, handle `stop_reason == "refusal"` and use server-side
  `fallbacks: "default"` with beta `server-side-fallback-2026-07-01`; stream long requests.
- The owner must supply `ANTHROPIC_API_KEY` in the server .env; the app must run (AI features off, clearly said so)
  without it.

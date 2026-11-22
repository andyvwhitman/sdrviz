/** The AI endpoints (docs/sprint-7/sprint-7.md, Interface 6): status, digest, conversations and the chat stream. */

import { session } from "$lib/stores/session.svelte";
import { readSse } from "./sse";

export type AiReason = "no_api_key" | "bad_api_key" | "budget_zero" | "budget_exhausted" | "viewers_off";

export interface AiStatus {
  enabled: boolean;
  reason: AiReason | null;
  chat: boolean;
  chat_reason: AiReason | null;
  digest: boolean;
  digest_reason: AiReason | null;
  model: string;
  digest_model: string;
  windows: number[];
  fresh_min: number;
  /** null for viewers */
  spend: {
    chat_usd: number;
    chat_limit_usd: number;
    digest_usd: number;
    digest_limit_usd: number;
    resets_at: string;
  } | null;
  mcp: { enabled: boolean; url: string };
}

export type DigestWindow = 1 | 3;
export type Confidence = "low" | "medium" | "high";

/** A recording a topic or an answer points at (the citation item without `verified`). */
export interface RecordingRef {
  id: number;
  time: string;
  freq: string;
  label: string;
}

export interface Citation extends RecordingRef {
  verified: boolean;
}

export interface DigestTopic {
  title: string;
  summary: string;
  frequency_ids: string[];
  first_at: string;
  last_at: string;
  recording_ids: number[];
  recordings: RecordingRef[];
  confidence: Confidence;
}

export interface DigestStats {
  transmissions: number;
  with_text: number;
  noise: number;
  used: number;
  omitted: number;
  pending: number;
  by_frequency: { freq: string; label: string; tx: number; airtime_s: number }[];
}

export interface Digest {
  id: number;
  window_hours: number;
  since: string;
  until: string;
  generated_at: string;
  age_s: number;
  fresh: boolean;
  state: "done" | "quiet" | "failed";
  model: string;
  headline: string;
  topics: DigestTopic[];
  quality_note: string;
  stats: DigestStats;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  turns: number;
}

export interface StoredMessage {
  role: "user" | "assistant";
  text: string;
  citations: Citation[];
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  messages: StoredMessage[];
}

/** The events of the chat stream, as the server sends them. */
export type ChatEvent =
  | { event: "start"; data: { conversation_id: string; title: string; restarted: boolean } }
  | { event: "status"; data: { tool: string; label: string } }
  | { event: "text"; data: { delta: string } }
  | { event: "citations"; data: { items: Citation[] } }
  | { event: "done"; data: { stop_reason: string; cost_usd: number } }
  | { event: "error"; data: { code: string; message: string } };

/** A failed call: the HTTP status, the server's `code` when it sent one, and the sentence it gave. */
export class AiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string | null,
    message: string,
    /** the Retry-After header of a 429, in seconds */
    readonly retryAfterS: number | null = null,
  ) {
    super(message);
  }
}

/** How long a digest `POST` may take (the server's own limit is about 60 s). */
export const DIGEST_TIMEOUT_MS = 90_000;

async function call(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  const response = await fetch(`/api/ai${path}`, {
    method,
    signal,
    credentials: "same-origin",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 401) session.expire();
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as { detail?: unknown; code?: unknown };
    const retryAfter = Number(response.headers.get("Retry-After"));
    throw new AiError(
      response.status,
      typeof payload.code === "string" ? payload.code : null,
      typeof payload.detail === "string" ? payload.detail : response.statusText,
      retryAfter > 0 ? retryAfter : null,
    );
  }
  return response;
}

const json = async <T>(response: Promise<Response>): Promise<T> => (await response).json() as Promise<T>;

export const aiApi = {
  status: () => json<AiStatus>(call("GET", "/status")),
  /** never calls Claude; 404 `no_digest` is an AiError */
  digest: (window: DigestWindow) => json<Digest>(call("GET", `/digest?window=${window}`)),
  /** the cached digest, or a new one: up to about a minute */
  refreshDigest: (window: DigestWindow) => json<Digest>(call("POST", "/digest", { window }, AbortSignal.timeout(DIGEST_TIMEOUT_MS))),
  conversations: () => json<ConversationSummary[]>(call("GET", "/conversations")),
  conversation: (id: string) => json<Conversation>(call("GET", `/conversations/${encodeURIComponent(id)}`)),
  deleteConversation: async (id: string): Promise<void> => {
    await call("DELETE", `/conversations/${encodeURIComponent(id)}`);
  },
  /** The events of one answer. Pre-stream failures throw an AiError; a stream that breaks throws what fetch threw. */
  async *chat(conversationId: string | null, text: string, signal: AbortSignal): AsyncGenerator<ChatEvent> {
    const response = await call("POST", "/chat", { conversation_id: conversationId, text }, signal);
    if (!response.body) throw new AiError(502, null, "The answer had no body");
    for await (const event of readSse(response.body)) yield event as ChatEvent;
  },
};

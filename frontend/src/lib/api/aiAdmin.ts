/** The admin side of the AI feature: its status with spend, and the MCP tokens (sprint 7, Interface 6). */

import { http } from "./client";

export type AiReason = "no_api_key" | "bad_api_key" | "budget_zero" | "budget_exhausted" | "viewers_off";

/** Today's spend against the caps. `null` in the status of a viewer. */
export interface AiSpend {
  chat_usd: number;
  chat_limit_usd: number;
  digest_usd: number;
  digest_limit_usd: number;
  /** when the day's budget starts again, in the server's local time */
  resets_at: string;
}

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
  spend: AiSpend | null;
  mcp: { enabled: boolean; url: string };
}

/** A token as listed: the secret is never part of it, only its first characters. */
export interface McpToken {
  id: number;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
}

/** The answer to creating a token: the only time `token` is ever sent. */
export interface NewMcpToken {
  id: number;
  name: string;
  prefix: string;
  token: string;
  expires_at: string | null;
}

export type ExpiresDays = 30 | 90 | 365 | null;

export const aiAdmin = {
  status: () => http.get<AiStatus>("/ai/status"),
  tokens: {
    list: () => http.get<McpToken[]>("/mcp/tokens"),
    create: (name: string, expiresDays: ExpiresDays) => http.post<NewMcpToken>("/mcp/tokens", { name, expires_days: expiresDays }),
    revoke: (id: number) => http.del(`/mcp/tokens/${id}`),
  },
};

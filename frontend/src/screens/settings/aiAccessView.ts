/** How the AI ACCESS card reads: marks, sentences, spend and token lines (direction.md section 11). */

import type { AiReason, AiSpend, AiStatus, McpToken } from "$lib/api/aiAdmin";
import { agoText } from "$lib/components/ai/format";

export type Mark = "on" | "off" | "limit";

const WEEK_MS = 7 * 86_400_000;

/** ON, OFF, or LIMIT when only today's budget is used up. */
export const markOf = (on: boolean, reason: AiReason | null): Mark => (on ? "on" : reason === "budget_exhausted" ? "limit" : "off");

/** `HH:MM` of a server-local ISO time, read from the text so the browser's own zone never shifts it. */
export const clockOf = (iso: string | undefined): string => iso?.slice(11, 16) ?? "00:00";

export interface Off {
  text: string;
  /** a fault you can fix (a refused key), not just a setting */
  fault: boolean;
  fix: string;
}

/** The line under STATUS when AI is off altogether, with what to do about it. The STATUS cell already says OFF. */
export function offOf(status: AiStatus): Off | null {
  if (status.enabled) return null;
  const reset = clockOf(status.spend?.resets_at);
  switch (status.reason) {
    case "bad_api_key":
      return { text: "The server's API key was refused.", fault: true, fix: "Check ANTHROPIC_API_KEY in the server .env and restart the api." };
    case "no_api_key":
      return { text: "No API key on the server.", fault: false, fix: "Add ANTHROPIC_API_KEY to the server .env and restart the api." };
    case "budget_zero":
      return { text: "The daily AI budget is set to $0.", fault: false, fix: "" };
    case "budget_exhausted":
      return { text: `Today's AI budget is used up, back at ${reset}.`, fault: false, fix: "" };
    default:
      return { text: "", fault: false, fix: "" };
  }
}

/** True when nothing is spent and nothing is capped in: a meter with nothing to say. */
export const spendIdle = (spend: AiSpend): boolean => spend.chat_usd === 0 && spend.digest_usd === 0;

export const usd = (value: number): string => `$${value.toFixed(2)}`;

export interface SpendRow {
  name: "CHAT" | "DIGEST";
  used: string;
  limit: string;
  /** 0 to 1; null with a cap of $0 (no meter) */
  fill: number | null;
  tag: "" | "USED UP" | "OFF · CAP $0";
}

export function spendRows(spend: AiSpend): SpendRow[] {
  const row = (name: SpendRow["name"], used: number, limit: number): SpendRow => ({
    name,
    used: usd(used),
    limit: ` / ${usd(limit)}`,
    fill: limit > 0 ? Math.min(1, used / limit) : null,
    tag: limit <= 0 ? "OFF · CAP $0" : used >= limit ? "USED UP" : "",
  });
  return [row("CHAT", spend.chat_usd, spend.chat_limit_usd), row("DIGEST", spend.digest_usd, spend.digest_limit_usd)];
}

/** `IN 6 H 48 MIN`, or `IN 12 MIN`. */
export function untilText(iso: string, nowMs: number): string {
  const minutes = Math.max(0, Math.ceil((Date.parse(iso) - nowMs) / 60_000));
  const hours = Math.floor(minutes / 60);
  return hours ? `IN ${hours} H ${minutes % 60} MIN` : `IN ${minutes} MIN`;
}

const day = (iso: string): string => iso.slice(0, 10);

export const isExpired = (token: McpToken, nowMs: number): boolean => token.expires_at != null && Date.parse(token.expires_at) <= nowMs;

/** The facts of line 2 of a token row, in order. `expired` is the one the row paints in `state-stale`. */
export function tokenFacts(token: McpToken, nowMs: number): { facts: string[]; expired: string | null } {
  const used = token.last_used_at == null ? "NEVER USED" : nowMs - Date.parse(token.last_used_at) < WEEK_MS ? `USED ${agoText((nowMs - Date.parse(token.last_used_at)) / 1000)}` : `USED ${day(token.last_used_at)}`;
  const facts = [token.prefix, used];
  if (token.expires_at == null) return { facts: [...facts, "NEVER EXPIRES"], expired: null };
  if (isExpired(token, nowMs)) return { facts, expired: `EXPIRED ${day(token.expires_at)}` };
  return { facts: [...facts, `EXPIRES ${day(token.expires_at)}`], expired: null };
}

/** The line a person pastes to connect Claude Code. */
export const claudeCodeCommand = (url: string, token: string): string => `claude mcp add --transport http sdrviz ${url} --header "Authorization: Bearer ${token}"`;

/** Every sentence the AI panel says about AI being off, used up or failing (docs/sprint-7/direction.md, 4.5 and 7). */

import type { AiReason, AiStatus } from "$lib/api/ai";
import { clockHM } from "./format";

export interface Notice {
  /** calm: a limit, a refusal or a setting (`line-faint` rule); fault: something failed and can be retried (`state-fault`) */
  tone: "calm" | "fault";
  text: string;
  /** the one action a notice can carry */
  action?: "new";
}

/** `00:00`, or the local reset time an admin's status carries */
export function resetTime(status: AiStatus | null): string {
  return status?.spend?.resets_at ? clockHM(status.spend.resets_at) : "00:00";
}

/**
 * The sentence for the whole feature being off or used up; null when it is on. A band has no title, so it gets the
 * long form ("AI is off: no API key on the server."). A block already titled AI OFF gets the short form, and a bare
 * "AI is off." has no short form at all (an empty sentence).
 */
export function offSentence(status: AiStatus, short = false): string | null {
  if (status.enabled) return null;
  const lead = short ? "" : "AI is off: ";
  const cap = (text: string): string => (short ? text[0].toUpperCase() + text.slice(1) : text);
  switch (status.reason) {
    case "no_api_key":
      return `${lead}${cap("no API key on the server.")}`;
    case "bad_api_key":
      return `${lead}${cap("the server's API key was refused.")}`;
    case "budget_zero":
      return short ? "The daily AI budget is set to $0." : "AI is off: its daily budget is set to $0.";
    case "budget_exhausted":
      return `Today's AI budget is used up, back at ${resetTime(status)}.`;
    default:
      return short ? "" : "AI is off.";
  }
}

function partSentence(feature: "chat" | "digest", reason: AiReason | null, status: AiStatus): string {
  if (reason === "viewers_off") return "Chat is for admins on this server.";
  if (reason === "budget_exhausted") return `Today's ${feature} budget is used up, back at ${resetTime(status)}.`;
  return `${feature === "chat" ? "Chat" : "Digest"} is off on this server.`;
}

/** The chat sentence and the block title above it; null when chat is available. */
export function chatOff(status: AiStatus): { title: "AI OFF" | "ADMIN ONLY" | "LIMIT REACHED"; sentence: string } | null {
  if (!status.enabled) {
    return { title: status.reason === "budget_exhausted" ? "LIMIT REACHED" : "AI OFF", sentence: offSentence(status, true) ?? "" };
  }
  if (status.chat) return null;
  const title = status.chat_reason === "viewers_off" ? "ADMIN ONLY" : status.chat_reason === "budget_exhausted" ? "LIMIT REACHED" : "AI OFF";
  return { title, sentence: partSentence("chat", status.chat_reason, status) };
}

/** The digest sentence (short form for a block titled AI OFF); null when the digest is available. */
export function digestOff(status: AiStatus, short = false): string | null {
  if (!status.enabled) return offSentence(status, short);
  return status.digest ? null : partSentence("digest", status.digest_reason, status);
}

/** True when the key itself is the problem, so an admin is offered the AI ACCESS link. */
export const needsKeyFix = (status: AiStatus): boolean =>
  !status.enabled && (status.reason === "no_api_key" || status.reason === "bad_api_key" || status.reason === "budget_zero");

const NETWORK: Notice = { tone: "fault", text: "Could not reach the AI service. Nothing was saved. Try again." };

/**
 * The notice for a failed question: a pre-stream HTTP failure (status and code) or an in-stream `error` event (code
 * only). Anything unknown reads as the network sentence.
 */
export function chatNotice(failure: { status?: number; code: string | null; retryAfterS?: number | null }, status: AiStatus | null): Notice {
  const { code } = failure;
  if (failure.status === 422) return { tone: "calm", text: "A question is 1 to 2,000 characters." };
  switch (code) {
    case "ai_off":
      return { tone: "calm", text: (status && chatOff(status)?.sentence) || "AI is off." };
    case "budget_exhausted":
      return { tone: "calm", text: `Today's chat budget is used up, back at ${resetTime(status)}.` };
    case "chat_not_allowed":
      return { tone: "calm", text: "Chat is for admins on this server." };
    case "rate_limited": {
      const minutes = Math.max(1, Math.ceil((failure.retryAfterS ?? 60) / 60));
      return { tone: "calm", text: `That is 20 questions this hour from this browser. Try again in ${minutes} min.` };
    }
    case "busy":
      return { tone: "calm", text: "One question at a time: an answer is still running for this browser." };
    case "conversation_full":
      return { tone: "calm", text: "This conversation has reached 30 questions. Start a new one to keep asking.", action: "new" };
    case "not_found":
      return { tone: "calm", text: "That conversation is gone (they are kept 30 days).", action: "new" };
    case "refused":
      return { tone: "calm", text: "The AI declined to answer that. Nothing was saved. Try asking another way." };
    case "bad_api_key":
      return { tone: "calm", text: "AI is off: the server's API key was refused." };
    case "upstream_busy":
      return { tone: "fault", text: "The AI service is busy. Nothing was saved. Try again in a minute." };
    case "upstream_error":
      return { tone: "fault", text: "The AI service failed partway through. Nothing was saved. Try again." };
    case "truncated":
      return { tone: "fault", text: "The answer was cut off before it finished. Nothing was saved. Try again." };
    default:
      return NETWORK;
  }
}

/** codes after which the status is read again, because what the panel believed about AI has changed */
export const REREAD_STATUS_CODES = ["ai_off", "budget_exhausted", "bad_api_key", "chat_not_allowed"];

export const CAPTION = "AI summary of radio transcripts: may be wrong. Listen to the cited audio.";
export const CONVERSATION_GONE = "That conversation is gone (they are kept 30 days).";
export const MAX_TURNS = 30;

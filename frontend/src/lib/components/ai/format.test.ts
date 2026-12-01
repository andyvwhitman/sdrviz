import { describe, expect, it } from "vitest";
import { agoText, airtime, clockHM, clockHMS, count, frequencyHref, money, span } from "./format";
import { chatNotice, chatOff, digestOff, offSentence } from "./sentences";
import type { AiStatus } from "$lib/api/ai";

describe("panel formats", () => {
  it("writes times in Eastern whatever the offset it was given in", () => {
    expect(clockHMS("2026-11-22T19:03:12Z")).toBe("14:03:12");
    expect(clockHM("2026-11-22T14:03:12-05:00")).toBe("14:03");
    expect(clockHM("2026-07-01T18:03:00Z")).toBe("14:03"); // daylight time
    expect(clockHM("nonsense")).toBe("—");
  });

  it("joins a span with an en dash", () => {
    expect(span("2026-11-22T14:03:00-05:00", "2026-11-22T14:41:00-05:00")).toBe("14:03–14:41");
  });

  it("words ages as JUST NOW, minutes, hours and days", () => {
    expect([0, 59, 60, 240, 3599, 4320, 86399, 2 * 86400].map(agoText)).toEqual(["JUST NOW", "JUST NOW", "1 MIN AGO", "4 MIN AGO", "59 MIN AGO", "1 H 12 MIN AGO", "23 H 59 MIN AGO", "2 D AGO"]);
    expect(agoText(7200)).toBe("2 H AGO");
  });

  it("groups counts, rounds money to cents and airtime to minutes", () => {
    expect(count(1890)).toBe("1,890");
    expect(money(0.4)).toBe("$0.40");
    expect([20, 3300].map(airtime)).toEqual(["<1 MIN", "55 MIN"]);
  });

  it("links to the frequency page, at a moment when it has one", () => {
    expect(frequencyHref("amtk-k-tower")).toBe("/frequency/amtk-k-tower");
    expect(frequencyHref("a b", "2026-11-22T14:03:12-05:00")).toBe("/frequency/a%20b?at=2026-11-22T19%3A03%3A12.000Z");
  });
});

const status = (over: Partial<AiStatus>): AiStatus =>
  ({ enabled: true, reason: null, chat: true, chat_reason: null, digest: true, digest_reason: null, spend: null, ...over }) as AiStatus;

describe("the sentences", () => {
  it("says why AI is off, word for word", () => {
    expect(offSentence(status({ enabled: false, reason: "bad_api_key" }))).toBe("AI is off: the server's API key was refused.");
    expect(offSentence(status({ enabled: false, reason: "budget_zero" }))).toBe("AI is off: its daily budget is set to $0.");
    expect(offSentence(status({}))).toBeNull();
  });

  it("has a short form for a block already titled AI OFF, and none for a bare AI is off", () => {
    expect(offSentence(status({ enabled: false, reason: "no_api_key" }), true)).toBe("No API key on the server.");
    expect(offSentence(status({ enabled: false, reason: "bad_api_key" }), true)).toBe("The server's API key was refused.");
    expect(offSentence(status({ enabled: false, reason: "budget_zero" }), true)).toBe("The daily AI budget is set to $0.");
    expect(offSentence(status({ enabled: false, reason: null }), true)).toBe("");
    expect(offSentence(status({ enabled: false, reason: null }))).toBe("AI is off.");
    expect(chatOff(status({ enabled: false, reason: "no_api_key" }))).toEqual({ title: "AI OFF", sentence: "No API key on the server." });
    expect(digestOff(status({ enabled: false, reason: "no_api_key" }), true)).toBe("No API key on the server.");
  });

  it("takes the reset time from the status when an admin has one", () => {
    const spend = { chat_usd: 0, chat_limit_usd: 0, digest_usd: 0, digest_limit_usd: 0, resets_at: "2026-11-23T00:00:00-05:00" };
    expect(chatOff(status({ chat: false, chat_reason: "budget_exhausted", spend }))?.sentence).toBe("Today's chat budget is used up, back at 00:00.");
    expect(digestOff(status({ digest: false, digest_reason: "budget_exhausted" }))).toBe("Today's digest budget is used up, back at 00:00.");
    expect(digestOff(status({ digest: false, digest_reason: "budget_zero" }))).toBe("Digest is off on this server.");
  });

  it("has a sentence for every error code of the contract", () => {
    const codes = ["ai_off", "budget_exhausted", "chat_not_allowed", "rate_limited", "busy", "conversation_full", "not_found", "refused", "bad_api_key", "upstream_busy", "upstream_error", "truncated"];
    for (const code of codes) expect(chatNotice({ code }, null).text.length).toBeGreaterThanOrEqual(10);
    expect(chatNotice({ status: 422, code: null }, null).text).toBe("A question is 1 to 2,000 characters.");
    expect(chatNotice({ code: "mystery" }, null).text).toBe("Could not reach the AI service. Nothing was saved. Try again.");
    expect(chatNotice({ code: "conversation_full" }, null).action).toBe("new");
  });

  it("rounds a Retry-After up to whole minutes", () => {
    expect(chatNotice({ code: "rate_limited", retryAfterS: 61 }, null).text).toBe("That is 20 questions this hour from this browser. Try again in 2 min.");
  });

  it("marks only the used-up and network-ish failures as faults to retry", () => {
    for (const code of ["upstream_busy", "upstream_error", "truncated", null]) expect(chatNotice({ code }, null).tone).toBe("fault");
    for (const code of ["busy", "refused", "rate_limited", "budget_exhausted"]) expect(chatNotice({ code }, null).tone).toBe("calm");
  });
});

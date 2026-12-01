// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AiStatus, Digest } from "$lib/api/ai";
import { AiStore } from "./ai.svelte";

// ---- a scripted backend --------------------------------------------------------------------------------------------

const status = (over: Partial<AiStatus> = {}): AiStatus => ({
  enabled: true, reason: null, chat: true, chat_reason: null, digest: true, digest_reason: null,
  model: "claude-opus-5-5", digest_model: "claude-opus-5-5", windows: [1, 3], fresh_min: 15,
  spend: { chat_usd: 0.42, chat_limit_usd: 2, digest_usd: 0.18, digest_limit_usd: 1, resets_at: "2026-11-23T00:00:00-05:00" },
  mcp: { enabled: true, url: "https://example.test/mcp" },
  ...over,
});

const digest = (over: Partial<Digest> = {}): Digest => ({
  id: 41, window_hours: 1, since: "2026-11-22T13:12:00-05:00", until: "2026-11-22T14:12:00-05:00", generated_at: "2026-11-22T14:08:00-05:00",
  age_s: 240, fresh: true, state: "done", model: "claude-opus-5-5", headline: "Slow order near CP Landover", topics: [], quality_note: "",
  stats: { transmissions: 10, with_text: 9, noise: 1, used: 8, omitted: 0, pending: 0, by_frequency: [] },
  ...over,
});

const json = (body: unknown, status = 200, headers: Record<string, string> = {}): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

const encoder = new TextEncoder();
const sse = (event: string, data: unknown): string => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

/** a chat body the test feeds by hand, so it can look at the screen between events */
function liveStream() {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({ start: (c) => (controller = c) });
  return {
    response: new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } }),
    send: (event: string, data: unknown) => controller.enqueue(encoder.encode(sse(event, data))),
    raw: (text: string) => controller.enqueue(encoder.encode(text)),
    end: () => controller.close(),
  };
}

type Handler = (init: RequestInit) => Response | Promise<Response>;
let routes: Record<string, Handler>;
let calls: string[];

function stubFetch(): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const key = `${init.method ?? "GET"} ${url}`;
      calls.push(key);
      const handler = routes[key];
      if (!handler) return json({ detail: "no route", code: "not_found" }, 404);
      return handler(init);
    }),
  );
}

const posts = (): number => calls.filter((c) => c === "POST /api/ai/digest").length;
const settle = async (): Promise<void> => {
  await vi.advanceTimersByTimeAsync(0);
};

function setVisibility(state: "visible" | "hidden"): void {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => state });
  document.dispatchEvent(new Event("visibilitychange"));
}

let store: AiStore;

beforeEach(() => {
  vi.useFakeTimers();
  calls = [];
  routes = { "GET /api/ai/status": () => json(status()) };
  stubFetch();
  localStorage.clear();
  store = new AiStore();
  setVisibility("visible");
});

afterEach(() => {
  store.stop();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

// ---- digest refresh (decision 87) ------------------------------------------------------------------------------------

describe("the digest refresh rule", () => {
  it("opens on DIGEST with a GET, then one POST when the digest is stale", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json(digest({ fresh: false, age_s: 3000 }));
    routes["POST /api/ai/digest"] = () => json(digest({ id: 42 }));
    store.start();
    store.show("digest");
    await settle();
    expect(calls.indexOf("GET /api/ai/digest?window=1")).toBeLessThan(calls.indexOf("POST /api/ai/digest"));
    expect(posts()).toBe(1);
    expect(store.digests[1].digest?.id).toBe(42);
  });

  it("does not POST when the digest it opened on is fresh", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json(digest());
    routes["POST /api/ai/digest"] = () => json(digest());
    store.start();
    store.show("digest");
    await settle();
    expect(posts()).toBe(0);
    expect(store.digests[1].digest?.id).toBe(41);
  });

  it("POSTs when there is no digest yet, then shows the one it gets", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json({ detail: "No digest yet", code: "no_digest" }, 404);
    routes["POST /api/ai/digest"] = () => json(digest({ id: 7 }));
    store.start();
    store.show("digest");
    await settle();
    expect(posts()).toBe(1);
    expect(store.digests[1].none).toBe(false);
    expect(store.digests[1].digest?.id).toBe(7);
  });

  it("POSTs again every fresh_min minutes while open on DIGEST and visible", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json(digest({ fresh: false }));
    routes["POST /api/ai/digest"] = () => json(digest({ id: 42 }));
    store.start();
    store.show("digest");
    await settle();
    expect(posts()).toBe(1);
    await vi.advanceTimersByTimeAsync(14 * 60_000);
    expect(posts()).toBe(1);
    await vi.advanceTimersByTimeAsync(61_000);
    expect(posts()).toBe(2);
    await vi.advanceTimersByTimeAsync(15 * 60_000);
    expect(posts()).toBe(3);
  });

  it("makes no call while the tab is hidden, and catches up when it shows again", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json(digest({ fresh: false }));
    routes["POST /api/ai/digest"] = () => json(digest({ id: 42 }));
    store.start();
    store.show("digest");
    await settle();
    expect(posts()).toBe(1);
    setVisibility("hidden");
    await vi.advanceTimersByTimeAsync(60 * 60_000);
    expect(posts()).toBe(1);
    setVisibility("visible");
    await settle();
    expect(posts()).toBe(2); // the last one is older than fresh_min
  });

  it("makes no call while the panel is closed, or open on ASK", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json(digest({ fresh: false }));
    routes["POST /api/ai/digest"] = () => json(digest({ id: 42 }));
    store.start();
    await vi.advanceTimersByTimeAsync(60 * 60_000);
    expect(posts()).toBe(0);
    expect(calls.some((c) => c.includes("/digest"))).toBe(false);

    store.show("digest");
    await settle();
    expect(posts()).toBe(1);
    store.close();
    await vi.advanceTimersByTimeAsync(60 * 60_000);
    expect(posts()).toBe(1);

    store.show("ask");
    await vi.advanceTimersByTimeAsync(60 * 60_000);
    expect(posts()).toBe(1);
  });

  it("REFRESH POSTs at once, one at a time", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json(digest());
    let release!: () => void;
    routes["POST /api/ai/digest"] = () => new Promise((resolve) => (release = () => resolve(json(digest({ id: 43 })))));
    store.start();
    store.show("digest");
    await settle();
    void store.refreshDigest();
    void store.refreshDigest();
    await settle();
    expect(posts()).toBe(1);
    expect(store.digests[1].generating).toBe(true);
    release();
    await settle();
    expect(store.digests[1].generating).toBe(false);
    expect(store.digests[1].digest?.id).toBe(43);
  });

  it("says UP TO DATE for a moment when the POST returns the digest already shown", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json(digest());
    routes["POST /api/ai/digest"] = () => json(digest());
    store.start();
    store.show("digest");
    await settle();
    await store.refreshDigest();
    expect(store.digests[1].upToDate).toBe(true);
    await vi.advanceTimersByTimeAsync(1300);
    expect(store.digests[1].upToDate).toBe(false);
  });

  it("keeps the digest it has when the POST fails, and marks the failure", async () => {
    routes["GET /api/ai/digest?window=1"] = () => json(digest({ fresh: false }));
    routes["POST /api/ai/digest"] = () => json({ detail: "boom" }, 502);
    store.start();
    store.show("digest");
    await settle();
    expect(store.digests[1].digest?.id).toBe(41);
    expect(store.digests[1].failed).toBe(true);
  });

  it("makes no POST when digest is off, and reads the GET anyway", async () => {
    routes["GET /api/ai/status"] = () => json(status({ enabled: false, reason: "no_api_key", chat: false, digest: false }));
    routes["GET /api/ai/digest?window=1"] = () => json(digest({ fresh: false }));
    store.start();
    store.show("digest");
    await settle();
    expect(posts()).toBe(0);
    expect(store.digests[1].digest?.id).toBe(41);
    expect(store.digestOffSentence).toBe("AI is off: no API key on the server.");
    expect(store.digestOffShort).toBe("No API key on the server.");
  });

  it("remembers the window per device and switches to its own digest", async () => {
    routes["GET /api/ai/digest?window=3"] = () => json(digest({ id: 60, window_hours: 3 }));
    store.start();
    store.show("digest");
    store.selectWindow(3);
    await settle();
    expect(localStorage.getItem("sdrviz.ai.window")).toBe("3");
    expect(store.digests[3].digest?.id).toBe(60);
  });
});

// ---- chat ------------------------------------------------------------------------------------------------------------

describe("chat", () => {
  it("streams an answer: working, a status label, text, citations, done", async () => {
    const stream = liveStream();
    routes["POST /api/ai/chat"] = () => stream.response;
    store.start();
    store.show("ask");
    await settle();

    const sent = store.send("What was said on K TOWER?");
    await settle();
    expect(store.streaming).toBe(true);
    expect(store.chip.mark).toBe("ticker");
    const answer = store.messages[1];
    expect(store.messages[0]).toMatchObject({ role: "user", text: "What was said on K TOWER?" });
    expect(answer.label).toBe("WORKING");

    stream.send("start", { conversation_id: "c1", title: "K TOWER", restarted: false });
    stream.send("status", { tool: "search_transcripts", label: "SEARCHING TRANSCRIPTS" });
    await settle();
    expect(answer.label).toBe("SEARCHING TRANSCRIPTS");
    expect(store.conversationId).toBe("c1");
    expect(localStorage.getItem("sdrviz.ai.conversation")).toBe("c1");

    stream.send("text", { delta: "A slow order [rec:41" });
    await vi.advanceTimersByTimeAsync(20); // text is drawn once per animation frame
    expect(answer.label).toBeNull();
    expect(answer.text).toBe("A slow order [rec:41");
    expect(answer.citations).toBeNull(); // pending

    stream.send("text", { delta: "207]." });
    stream.send("citations", { items: [{ id: 41207, time: "2026-11-22T14:05:09-05:00", freq: "amtk-k-tower", label: "K TOWER", verified: true }] });
    stream.send("done", { stop_reason: "end_turn", cost_usd: 0.11 });
    stream.end();
    await sent;

    expect(answer).toMatchObject({ phase: "done", text: "A slow order [rec:41207].", costUsd: 0.11, label: null });
    expect(answer.citations).toHaveLength(1);
    expect(store.streaming).toBe(false);
    expect(store.announcement).toBe("Answer ready, 1 sources.");
  });

  it("sends the open conversation id and the question text", async () => {
    let body = "";
    routes["POST /api/ai/chat"] = (init) => {
      body = String(init.body);
      const stream = liveStream();
      stream.send("done", { stop_reason: "end_turn", cost_usd: 0 });
      stream.end();
      return stream.response;
    };
    store.conversationId = "c9";
    await store.send("  hello  ");
    expect(JSON.parse(body)).toEqual({ conversation_id: "c9", text: "hello" });
  });

  it("marks an answer unread when it finishes with the thread off screen, and clears it on ASK", async () => {
    routes["POST /api/ai/chat"] = () => {
      const stream = liveStream();
      stream.send("done", { stop_reason: "end_turn", cost_usd: 0 });
      stream.end();
      return stream.response;
    };
    routes["GET /api/ai/digest?window=1"] = () => json(digest());
    store.start();
    store.show("digest");
    await settle();
    await store.send("hi");
    expect(store.unread).toBe(true);
    expect(store.chip.label).toContain(", new answer");
    store.selectTab("ask");
    expect(store.unread).toBe(false);
  });

  it("keeps the partial answer and puts the question back when STOP is pressed", async () => {
    const stream = liveStream();
    routes["POST /api/ai/chat"] = (init) => {
      init.signal?.addEventListener("abort", () => stream.end());
      return stream.response;
    };
    const sent = store.send("long question");
    await settle();
    stream.send("text", { delta: "Part of an answer" });
    await settle();
    store.stopAnswer();
    await sent;
    const [user, answer] = store.messages;
    expect(answer).toMatchObject({ phase: "stopped", text: "Part of an answer" });
    expect(user.notSaved).toBe(true);
    expect(store.draft).toBe("long question");
    expect(store.streaming).toBe(false);
  });

  it("shows the network sentence when the stream ends with neither done nor error", async () => {
    routes["POST /api/ai/chat"] = () => {
      const stream = liveStream();
      stream.send("text", { delta: "half" });
      stream.end();
      return stream.response;
    };
    await store.send("q");
    expect(store.messages[1]).toMatchObject({ phase: "failed", text: "half" });
    expect(store.messages[1].notice).toEqual({ tone: "fault", text: "Could not reach the AI service. Nothing was saved. Try again." });
  });

  it("turns an in-stream error into its sentence, and ends there", async () => {
    routes["POST /api/ai/chat"] = () => {
      const stream = liveStream();
      stream.send("error", { code: "upstream_busy", message: "x" });
      stream.end();
      return stream.response;
    };
    await store.send("q");
    expect(store.messages[1].notice).toEqual({ tone: "fault", text: "The AI service is busy. Nothing was saved. Try again in a minute." });
    expect(store.messages[0].notSaved).toBe(true);
    expect(store.draft).toBe("q");
  });

  it.each([
    ["rate_limited", 429, { "Retry-After": "720" }, "That is 20 questions this hour from this browser. Try again in 12 min."],
    ["busy", 409, {}, "One question at a time: an answer is still running for this browser."],
  ])("shows the calm sentence for %s and keeps the failed turn", async (code, httpStatus, headers, sentence) => {
    routes["POST /api/ai/chat"] = () => json({ detail: "x", code }, httpStatus, headers);
    await store.send("q");
    expect(store.messages[1].notice).toEqual({ tone: "calm", text: sentence });
    expect(store.messages[0].notSaved).toBe(true);
  });

  it("replaces the composer with the full notice on conversation_full, and drops the failed turn", async () => {
    routes["POST /api/ai/chat"] = () => json({ detail: "x", code: "conversation_full" }, 409);
    await store.send("q");
    expect(store.conversationFull).toBe(true);
    expect(store.messages).toHaveLength(0);
    expect(store.draft).toBe("q");
    store.newConversation();
    expect(store.conversationFull).toBe(false);
  });

  it("starts fresh on not_found, keeping the draft and saying the conversation is gone", async () => {
    store.conversationId = "old";
    routes["POST /api/ai/chat"] = () => json({ detail: "x", code: "not_found" }, 404);
    await store.send("q");
    expect(store.conversationId).toBeNull();
    expect(store.draft).toBe("q");
    expect(store.threadNotice?.text).toBe("That conversation is gone (they are kept 30 days).");
  });

  it("turns the composer into the off block on 503 ai_off and re-reads the status", async () => {
    routes["POST /api/ai/chat"] = () => json({ detail: "x", code: "ai_off" }, 503);
    store.start();
    await settle();
    const before = calls.filter((c) => c === "GET /api/ai/status").length;
    routes["GET /api/ai/status"] = () => json(status({ enabled: false, reason: "no_api_key", chat: false, digest: false }));
    await store.send("q");
    await settle();
    expect(store.chatBlockView?.title).toBe("AI OFF");
    expect(calls.filter((c) => c === "GET /api/ai/status").length).toBeGreaterThan(before);
    await store.send("again");
    expect(calls.filter((c) => c === "POST /api/ai/chat")).toHaveLength(1); // no second attempt while off
  });

  it("says the chat budget is used up, with the reset time", async () => {
    routes["POST /api/ai/chat"] = () => json({ detail: "x", code: "budget_exhausted" }, 503);
    store.start();
    await settle();
    await store.send("q");
    expect(store.chatBlockView).toEqual({ title: "LIMIT REACHED", sentence: "Today's chat budget is used up, back at 00:00." });
  });

  it("adds a notice when the server started a new conversation", async () => {
    routes["POST /api/ai/chat"] = () => {
      const stream = liveStream();
      stream.send("start", { conversation_id: "c2", title: "t", restarted: true });
      stream.send("done", { stop_reason: "end_turn", cost_usd: 0 });
      stream.end();
      return stream.response;
    };
    await store.send("q");
    expect(store.messages[0].restarted).toBe(true);
  });

  it("does not send an empty question, or a second one while streaming", async () => {
    const stream = liveStream();
    routes["POST /api/ai/chat"] = () => stream.response;
    await store.send("   ");
    expect(calls.some((c) => c.startsWith("POST /api/ai/chat"))).toBe(false);
    const first = store.send("one");
    await settle();
    await store.send("two");
    expect(calls.filter((c) => c === "POST /api/ai/chat")).toHaveLength(1);
    stream.send("done", { stop_reason: "end_turn", cost_usd: 0 });
    stream.end();
    await first;
  });
});

// ---- conversations ---------------------------------------------------------------------------------------------------

describe("conversations", () => {
  it("opens a stored conversation with its citations and remembers its id", async () => {
    routes["GET /api/ai/conversations/c1"] = () =>
      json({
        id: "c1", title: "Slow orders", created_at: "2026-11-22T13:00:00-05:00",
        messages: [
          { role: "user", text: "q", citations: [], created_at: "2026-11-22T13:00:00-05:00" },
          { role: "assistant", text: "a [rec:1]", citations: [{ id: 1, time: "t", freq: "f", label: "L", verified: true }], created_at: "2026-11-22T13:00:05-05:00" },
        ],
      });
    await store.openConversation("c1");
    expect(store.messages.map((m) => m.role)).toEqual(["user", "assistant"]);
    expect(store.messages[1].citations).toHaveLength(1);
    expect(store.title).toBe("Slow orders");
    expect(localStorage.getItem("sdrviz.ai.conversation")).toBe("c1");
  });

  it("says a missing conversation is gone, and starts a new one", async () => {
    localStorage.setItem("sdrviz.ai.conversation", "gone");
    await store.openConversation("gone");
    expect(store.conversationId).toBeNull();
    expect(store.threadNotice?.text).toBe("That conversation is gone (they are kept 30 days).");
    expect(localStorage.getItem("sdrviz.ai.conversation")).toBeNull();
  });

  it("deletes a conversation and clears the thread when it was the open one", async () => {
    store.conversationId = "c1";
    store.conversations = [
      { id: "c1", title: "a", created_at: "", updated_at: "", turns: 1 },
      { id: "c2", title: "b", created_at: "", updated_at: "", turns: 2 },
    ];
    routes["DELETE /api/ai/conversations/c1"] = () => new Response(null, { status: 204 });
    expect(await store.deleteConversation("c1")).toBe(true);
    expect(store.conversations?.map((c) => c.id)).toEqual(["c2"]);
    expect(store.conversationId).toBeNull();
  });
});

// ---- the bar chip (direction 1.2) ------------------------------------------------------------------------------------

describe("the bar chip", () => {
  it("reads `checking` before the status arrives and `status unavailable` when it fails", async () => {
    expect(store.chip).toMatchObject({ text: "AI", kind: "nominal", dim: true, label: "AI panel (A): checking" });
    routes["GET /api/ai/status"] = () => json({ detail: "x" }, 500);
    await store.readStatus();
    expect(store.chip).toMatchObject({ kind: "offline", mark: "hollow", label: "AI panel (A): status unavailable" });
  });

  it("is a filled square when on, and active while the panel is open", async () => {
    await store.readStatus();
    expect(store.chip).toMatchObject({ text: "AI", kind: "nominal", mark: "filled", label: "AI panel (A)" });
    store.show("ask");
    expect(store.chip.kind).toBe("active");
  });

  it("reads AI OFF with the sentence for an off server, and AI LIMIT for a used-up budget", async () => {
    routes["GET /api/ai/status"] = () => json(status({ enabled: false, reason: "no_api_key", chat: false, digest: false }));
    await store.readStatus();
    expect(store.chip).toMatchObject({ text: "AI OFF", kind: "offline", label: "AI panel (A): AI is off: no API key on the server." });
    routes["GET /api/ai/status"] = () => json(status({ enabled: false, reason: "budget_exhausted", chat: false, digest: false }));
    await store.readStatus();
    expect(store.chip).toMatchObject({ text: "AI LIMIT", kind: "degraded", mark: "hollow-stale" });
    expect(store.chip.label).toBe("AI panel (A): Today's AI budget is used up, back at 00:00.");
  });

  it("leaves the chip at AI when only one part is off, and the tab says so", async () => {
    routes["GET /api/ai/status"] = () => json(status({ chat: false, chat_reason: "viewers_off", spend: null }));
    await store.readStatus();
    expect(store.chip.text).toBe("AI");
    expect(store.chatBlockView).toEqual({ title: "ADMIN ONLY", sentence: "Chat is for admins on this server." });
  });
});

// ---- keys and the URL ------------------------------------------------------------------------------------------------

describe("opening", () => {
  it("toggles on A, but not while typing or with a modifier", () => {
    const press = (init: KeyboardEventInit, target: Element = document.body): void => {
      const event = new KeyboardEvent("keydown", { bubbles: true, cancelable: true, ...init });
      Object.defineProperty(event, "target", { value: target });
      store.handleKey(event);
    };
    press({ key: "a" });
    expect(store.open).toBe(true);
    press({ key: "A" });
    expect(store.open).toBe(false);
    press({ key: "a", ctrlKey: true });
    press({ key: "a", metaKey: true });
    expect(store.open).toBe(false);
    const input = document.createElement("textarea");
    document.body.append(input);
    press({ key: "a" }, input);
    expect(store.open).toBe(false);
    input.remove();
  });

  it("remembers the tab per device and opens closed on a reload", () => {
    store.show("ask");
    expect(localStorage.getItem("sdrviz.ai.tab")).toBe("ask");
    const again = new AiStore();
    expect(again.tab).toBe("ask");
    expect(again.open).toBe(false);
  });
});

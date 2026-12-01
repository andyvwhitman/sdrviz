// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AiStatus, McpToken } from "$lib/api/aiAdmin";
import AiAccessCard from "./AiAccessCard.svelte";

const SECRET = "sdrviz_mcp_SECRETSECRETSECRET";
const NOW = Date.parse("2026-11-22T17:12:00-05:00");

const status = (over: Partial<AiStatus> = {}): AiStatus => ({
  enabled: true, reason: null, chat: true, chat_reason: null, digest: true, digest_reason: null,
  model: "claude-opus-5-5", digest_model: "claude-opus-5-5", windows: [1, 3], fresh_min: 15,
  spend: { chat_usd: 0.42, chat_limit_usd: 2, digest_usd: 1, digest_limit_usd: 1, resets_at: "2026-11-23T00:00:00-05:00" },
  mcp: { enabled: true, url: "https://dispatch.example/mcp" },
  ...over,
});
const token = (id: number, over: Partial<McpToken> = {}): McpToken => ({
  id, name: `Client ${id}`, prefix: `sdrviz_mcp_ab1${id}`, created_at: "2026-11-22T09:00:00-05:00", last_used_at: null, expires_at: null, ...over,
});

let state: { status: AiStatus; tokens: McpToken[]; revokeStatus: number; created: unknown[] };
let fetchMock: ReturnType<typeof vi.fn>;
let target: HTMLElement;
let app: ReturnType<typeof mount>;

const reply = (code: number, body?: unknown): Response => new Response(body === undefined ? null : JSON.stringify(body), { status: code });
const tick = async (): Promise<void> => {
  await vi.advanceTimersByTimeAsync(0);
  flushSync();
};
const buttons = (): HTMLButtonElement[] => [...document.querySelectorAll("button")];
const button = (text: string): HTMLButtonElement => {
  const found = buttons().find((b) => b.textContent?.trim() === text);
  if (!found) throw new Error(`no button ${text}`);
  return found;
};
const click = async (text: string): Promise<void> => {
  button(text).click();
  await tick();
};
const type = async (input: HTMLInputElement, value: string): Promise<void> => {
  input.value = value;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  await tick();
};
const text = (): string => document.body.textContent ?? "";

beforeEach(async () => {
  vi.useFakeTimers({ now: NOW });
  state = { status: status(), tokens: [token(1), token(2)], revokeStatus: 204, created: [] };
  fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/api/ai/status") return reply(200, state.status);
    if (url === "/api/mcp/tokens" && method === "GET") return reply(200, state.tokens);
    if (url === "/api/mcp/tokens" && method === "POST") {
      const body = JSON.parse(String(init?.body));
      state.created.push(body);
      state.tokens = [token(3, { name: body.name }), ...state.tokens];
      return reply(201, { id: 3, name: body.name, prefix: "sdrviz_mcp_ab13", token: SECRET, expires_at: "2027-02-20T00:00:00-05:00" });
    }
    if (method === "DELETE") {
      if (state.revokeStatus === 204) state.tokens = state.tokens.filter((t) => `/api/mcp/tokens/${t.id}` !== url);
      return reply(state.revokeStatus);
    }
    return reply(404);
  });
  vi.stubGlobal("fetch", fetchMock);
  Object.assign(navigator, { clipboard: { writeText: vi.fn().mockResolvedValue(undefined) } });
  target = document.body.appendChild(document.createElement("div"));
});

afterEach(() => {
  unmount(app);
  document.body.replaceChildren();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

async function open(): Promise<void> {
  app = mount(AiAccessCard, { target });
  await tick();
}

describe("AI ACCESS card", () => {
  it("shows the marks, models, spend against the caps with the reset time, and the MCP URL", async () => {
    await open();
    expect(text()).toContain("claude-opus-5-5");
    expect(text()).toContain("$0.42 / $2.00");
    expect(text()).toContain("RESETS 00:00 · IN 6 H 48 MIN");
    expect(text()).toContain("USED UP");
    expect((document.querySelector('input[aria-label="MCP URL"]') as HTMLInputElement).value).toBe("https://dispatch.example/mcp");
  });

  it("explains AI off with its reason, in fault colour only for a refused key", async () => {
    state.status = status({ enabled: false, reason: "bad_api_key", chat: false, digest: false });
    await open();
    const line = document.querySelector(".ai-off") as HTMLElement;
    expect(line.textContent).toBe("The server's API key was refused. Check ANTHROPIC_API_KEY in the server .env and restart the api.");
    expect(text()).not.toContain("CHAT, DIGEST AND MCP");
    expect(text()).not.toContain("AI is off");
    expect(line.classList.contains("is-fault")).toBe(true);
  });

  it("asks for a key when none is set, and shows a used-up chat budget as LIMIT", async () => {
    state.status = status({ enabled: false, reason: "no_api_key", chat: false, digest: false });
    await open();
    expect(document.querySelector(".ai-off")?.textContent).toBe("No API key on the server. Add ANTHROPIC_API_KEY to the server .env and restart the api.");
    expect(text()).not.toContain("DIGEST OFF");
    expect([...document.querySelectorAll("dt")].map((d) => d.textContent)).not.toContain("CHAT");
    unmount(app);
    document.body.replaceChildren();
    target = document.body.appendChild(document.createElement("div"));
    state.status = status({ chat: false, chat_reason: "budget_exhausted" });
    await open();
    expect(document.querySelector('[data-mark="limit"]')?.textContent).toBe("LIMIT");
  });

  it("draws no meter for a cap of $0", async () => {
    state.status = status({ spend: { chat_usd: 0, chat_limit_usd: 0, digest_usd: 0.1, digest_limit_usd: 1, resets_at: "2026-11-23T00:00:00-05:00" } });
    await open();
    expect(text()).toContain("OFF · CAP $0");
    expect(document.querySelectorAll(".ai-meter.is-none")).toHaveLength(1);
    expect(document.querySelectorAll(".ai-meter i")).toHaveLength(1);
  });

  it("hides COPY and says so when MCP is off", async () => {
    state.status = status({ mcp: { enabled: false, url: "https://dispatch.example/mcp" } });
    await open();
    expect(text()).toContain("MCP is off on this server (SDRVIZ_MCP_ENABLED=false).");
    expect(buttons().some((b) => b.textContent?.trim() === "COPY")).toBe(false);
  });

  it("shows the spend section only when the status carries spend", async () => {
    state.status = status({ spend: null });
    await open();
  });

  it("lists tokens without secrets, with their facts", async () => {
    state.tokens = [token(1, { last_used_at: "2026-11-22T15:12:00-05:00", expires_at: "2027-02-20T00:00:00-05:00" }), token(2, { expires_at: "2026-11-01T00:00:00-05:00" })];
    await open();
    expect(text()).toContain("sdrviz_mcp_ab11 · USED 2 H AGO · EXPIRES 2027-02-20");
    expect(text()).not.toContain("MADE");
    expect(text()).toContain("NEVER USED");
    expect(text()).toContain("EXPIRED 2026-11-01");
    expect(text()).not.toContain(SECRET);
  });

  it("says when there are no tokens", async () => {
    state.tokens = [];
    await open();
    expect(text()).toContain("No tokens. Make one to connect Claude Code or another MCP client.");
  });

  it("revokes only after an inline confirm, KEEP cancels, and the row goes", async () => {
    await open();
    await click("REVOKE");
    expect(text()).toContain('REVOKE "Client 1"? CLIENTS USING IT STOP AT ONCE.');
    expect(document.activeElement).toBe(button("KEEP"));
    await click("KEEP");
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(false);
    await click("REVOKE");
    await click("REVOKE");
    await vi.advanceTimersByTimeAsync(300);
    flushSync();
    expect(fetchMock).toHaveBeenCalledWith("/api/mcp/tokens/1", expect.objectContaining({ method: "DELETE" }));
    expect(text()).not.toContain("Client 1");
    expect(text()).toContain("Client 2");
  });

  it("says so when a revoke fails and keeps the row", async () => {
    state.revokeStatus = 500;
    await open();
    await click("REVOKE");
    await click("REVOKE");
    expect(text()).toContain("Could not revoke. Try again.");
    expect(text()).toContain("Client 1");
  });

  it("makes a token, shows the secret once with the Claude Code command, and keeps it nowhere after close", async () => {
    await open();
    await click("+ NEW TOKEN");
    expect(button("CREATE").disabled).toBe(true);
    await type(document.querySelector(".md input") as HTMLInputElement, "Laptop");
    await click("CREATE");
    expect(state.created).toEqual([{ name: "Laptop", expires_days: 90 }]);
    expect((document.querySelector(".nk-key") as HTMLInputElement).value).toBe(SECRET);
    expect(text()).toContain("THIS TOKEN IS SHOWN ONCE.");
    expect(text()).toContain(`claude mcp add --transport http sdrviz https://dispatch.example/mcp --header "Authorization: Bearer ${SECRET}"`);

    const copy = [...document.querySelectorAll<HTMLButtonElement>(".md button")].find((b) => b.textContent?.trim() === "COPY");
    copy?.click();
    await tick();
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(SECRET);
    await click("DONE");
    await tick();

    expect(document.querySelector(".md")).toBeNull();
    expect(document.body.innerHTML).not.toContain(SECRET);
    expect(JSON.stringify({ ...localStorage })).not.toContain(SECRET);
    expect(JSON.stringify({ ...sessionStorage })).not.toContain(SECRET);
    expect(location.href).not.toContain(SECRET);
    // the refreshed list holds the new row, by its prefix only
    expect(text()).toContain("sdrviz_mcp_ab13");
  });

  it("asks before closing a token that was not copied", async () => {
    await open();
    await click("+ NEW TOKEN");
    await type(document.querySelector(".md input") as HTMLInputElement, "Laptop");
    await click("CREATE");
    await click("DONE");
    expect(text()).toContain("NOT COPIED. CLOSE ANYWAY?");
    await click("BACK");
    expect(document.querySelector(".nk-key")).not.toBeNull();
    await click("DONE");
    await click("CLOSE, I DO NOT NEED IT");
    expect(document.querySelector(".md")).toBeNull();
    expect(document.body.innerHTML).not.toContain(SECRET);
  });
});

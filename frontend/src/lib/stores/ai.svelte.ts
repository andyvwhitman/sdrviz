import {
  aiApi,
  AiError,
  type AiStatus,
  type Citation,
  type ConversationSummary,
  type Digest,
  type DigestWindow,
  type StoredMessage,
} from "$lib/api/ai";
import {
  chatNotice,
  chatOff,
  CONVERSATION_GONE,
  digestOff,
  MAX_TURNS,
  offSentence,
  REREAD_STATUS_CODES,
  type Notice,
} from "$lib/components/ai/sentences";
import { router } from "$lib/router.svelte";
import { viewport } from "./viewport.svelte";

/**
 * The AI panel's state (docs/sprint-7/direction.md): open or closed, the tab, the digest of each window and the chat
 * conversation. It lives here, not in the panel, so an answer keeps streaming while the panel is closed and a draft
 * survives navigation. Nothing is fetched while the panel is closed except the status, which feeds the bar chip.
 */

export type AiTab = "digest" | "ask";

/** the panel stays a sheet under this window width (the shell's own switch) */
export const SHEET_MAX_PX = 899;
const STATUS_OPEN_MS = 60_000;
const STATUS_CLOSED_MS = 5 * 60_000;
const CLOCK_MS = 30_000;
const UP_TO_DATE_MS = 1200;
const DEFAULT_FRESH_MIN = 15;

const KEY_TAB = "sdrviz.ai.tab";
const KEY_WINDOW = "sdrviz.ai.window";
const KEY_CONVERSATION = "sdrviz.ai.conversation";

function stored(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function remember(key: string, value: string | null): void {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // not remembered; it still holds for this page
  }
}

export type Phase = "done" | "streaming" | "failed" | "stopped";

/** One line of the thread: what the user typed, or what the AI answered. */
export interface Message {
  key: number;
  role: "user" | "assistant";
  text: string;
  /** ISO time */
  time: string;
  /** null while the answer streams: the chips are pending until the server says which citations hold */
  citations: Citation[] | null;
  phase: Phase;
  /** the status line of a streaming answer; null hides it */
  label: string | null;
  costUsd: number | null;
  stopReason: string | null;
  /** a question whose answer failed or was stopped */
  notSaved: boolean;
  notice: Notice | null;
  /** the server started a new conversation before this question */
  restarted: boolean;
}

export interface DigestSlot {
  digest: Digest | null;
  /** when the digest arrived, for its age */
  receivedAt: number;
  /** the first read has finished */
  checked: boolean;
  /** the server has no digest for this window yet */
  none: boolean;
  generating: boolean;
  failed: boolean;
  /** when the last POST finished, for the refresh rule */
  lastPostDone: number;
  /** the POST gave the digest already shown */
  upToDate: boolean;
}

const blankSlot = (): DigestSlot => ({ digest: null, receivedAt: 0, checked: false, none: false, generating: false, failed: false, lastPostDone: 0, upToDate: false });

/** How the bar chip looks, for AiChip.svelte (direction 1.2). */
export interface ChipView {
  text: string;
  kind: "nominal" | "offline" | "active" | "degraded";
  mark: "none" | "hollow" | "hollow-stale" | "filled" | "ticker";
  /** the text is `ink-3` (status not read yet) */
  dim: boolean;
  label: string;
}

let nextKey = 1;

function message(role: Message["role"], text: string, time = new Date().toISOString()): Message {
  return { key: nextKey++, role, text, time, citations: role === "assistant" ? null : [], phase: "done", label: null, costUsd: null, stopReason: null, notSaved: false, notice: null, restarted: false };
}

const sentenceCase = (label: string): string => label.charAt(0) + label.slice(1).toLowerCase();

export class AiStore {
  open = $state(false);
  tab = $state<AiTab>(stored(KEY_TAB) === "ask" ? "ask" : "digest");
  window = $state<DigestWindow>(stored(KEY_WINDOW) === "3" ? 3 : 1);
  status = $state.raw<AiStatus | null>(null);
  /** the last status read failed (the last good one is kept) */
  statusFailed = $state(false);
  /** the last answer finished while the thread was not on screen */
  unread = $state(false);
  /** a sentence for the panel's polite live region */
  announcement = $state("");
  /** every 30 s while open, so ages move */
  now = $state(Date.now());

  digests = $state<Record<DigestWindow, DigestSlot>>({ 1: blankSlot(), 3: blankSlot() });
  /** a POST said AI is off or used up, whatever the status believed */
  digestBlock = $state<string | null>(null);

  messages = $state<Message[]>([]);
  conversationId = $state<string | null>(stored(KEY_CONVERSATION));
  title = $state<string | null>(null);
  draft = $state("");
  streaming = $state(false);
  /** counts every open and close, so a remounted panel can tell a new one from the one it already handled */
  openSeq = $state(0);
  /** the panel was opened a moment ago: it plays its opening motion */
  entering = $state(false);
  /** the conversation menu is open (Esc closes it before the panel) */
  menuOpen = $state(false);
  /** a sentence over the thread (a conversation that is gone) */
  threadNotice = $state<Notice | null>(null);
  /** the server said this conversation has reached its limit */
  full = $state(false);
  /** a pre-stream refusal that turns the composer into a block until the panel is opened again */
  chatBlock = $state<{ title: "AI OFF" | "ADMIN ONLY" | "LIMIT REACHED"; sentence: string } | null>(null);
  conversations = $state.raw<ConversationSummary[] | null>(null);
  conversationsFailed = $state(false);
  /** a stored conversation is being read */
  loadingConversation = $state(false);

  /** the sheet (phone) or the docked panel */
  sheet = $derived(viewport.width <= SHEET_MAX_PX);
  askVisible = $derived(this.open && this.tab === "ask");
  digestOffSentence = $derived((this.status && digestOff(this.status)) || this.digestBlock);
  /** the same, for a block already titled AI OFF: no "AI is off:" lead, and nothing for a bare "AI is off." */
  digestOffShort = $derived((this.status && digestOff(this.status, true)) || this.digestBlock || "");
  chatBlockView = $derived(this.chatBlock ?? (this.status ? chatOff(this.status) : null));
  turnCount = $derived(this.messages.filter((m) => m.role === "user" && !m.notSaved).length);
  conversationFull = $derived(this.full || this.turnCount >= MAX_TURNS);

  private started = false;
  private abort: AbortController | null = null;
  private pending = "";
  private frame = 0;
  private digestTimer: ReturnType<typeof setTimeout> | undefined;
  private clockTimer: ReturnType<typeof setInterval> | undefined;
  private statusTimer: ReturnType<typeof setInterval> | undefined;
  private lastStatusRead = 0;
  /** the latest status read, so the digest can wait for the one the open already started */
  private statusRead: Promise<void> | null = null;
  /** the sheet pushed a history entry and it is still ours to pop */
  private pushed = false;
  private navigateTo: string | null = null;

  // ---- the bar chip ----------------------------------------------------------------------------------------------

  chip = $derived.by((): ChipView => {
    const status = this.status;
    const unread = this.unread;
    const tail = unread ? ", new answer" : "";
    if (!status && !this.statusFailed) return { text: "AI", kind: "nominal", mark: "none", dim: true, label: "AI panel (A): checking" };
    if (this.statusFailed) return { text: "AI", kind: "offline", mark: "hollow", dim: false, label: `AI panel (A): status unavailable${tail}` };
    if (this.streaming) return { text: "AI", kind: "active", mark: "ticker", dim: false, label: `AI panel (A): answering${tail}` };
    if (status && !status.enabled) {
      const limit = status.reason === "budget_exhausted";
      const label = `AI panel (A): ${offSentence(status)}${tail}`;
      return limit
        ? { text: "AI LIMIT", kind: "degraded", mark: "hollow-stale", dim: false, label }
        : { text: "AI OFF", kind: "offline", mark: "hollow", dim: false, label };
    }
    return { text: "AI", kind: this.open ? "active" : "nominal", mark: "filled", dim: false, label: `AI panel (A)${tail}` };
  });

  // ---- lifecycle -------------------------------------------------------------------------------------------------

  /** Called once the shell is on screen (a session exists). Reads the status and honours `?ai=digest|ask`. */
  start(): void {
    if (this.started) return;
    this.started = true;
    document.addEventListener("visibilitychange", this.onVisibility);
    addEventListener("popstate", this.onPopState);
    this.statusTimer = setInterval(() => {
      if (this.open || Date.now() - this.lastStatusRead >= STATUS_CLOSED_MS) void this.readStatus();
    }, STATUS_OPEN_MS);
    void this.readStatus();
    const wanted = new URLSearchParams(location.search).get("ai");
    if (wanted === "digest" || wanted === "ask") this.show(wanted);
  }

  /** For tests: forget every timer and listener. */
  stop(): void {
    this.started = false;
    document.removeEventListener("visibilitychange", this.onVisibility);
    removeEventListener("popstate", this.onPopState);
    clearInterval(this.statusTimer);
    clearInterval(this.clockTimer);
    clearTimeout(this.digestTimer);
  }

  /** A toggles the panel from anywhere except while typing (the HeaderNav guard). */
  handleKey(event: KeyboardEvent): void {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target instanceof Element && event.target.closest("input, textarea, select, [contenteditable]")) return;
    if (event.key.length !== 1 || event.key.toLowerCase() !== "a") return;
    event.preventDefault();
    this.toggle();
  }

  toggle(): void {
    if (this.open) this.close();
    else this.show();
  }

  show(tab?: AiTab): void {
    if (tab && tab !== this.tab) this.selectTab(tab);
    if (this.open) return;
    this.open = true;
    this.openSeq += 1;
    this.entering = true;
    setTimeout(() => (this.entering = false), 300);
    this.chatBlock = null;
    if (this.sheet) {
      history.pushState({ aiSheet: true }, "");
      this.pushed = true;
    }
    this.now = Date.now();
    this.clockTimer = setInterval(() => (this.now = Date.now()), CLOCK_MS);
    void this.readStatus();
    this.enterTab();
  }

  /** Back and the close button are the same thing: the sheet's history entry goes with it. */
  close(): void {
    if (!this.open) return;
    if (this.pushed && history.state?.aiSheet) history.back(); // onPopState closes it
    else this.finishClose();
  }

  private finishClose(): void {
    this.pushed = false;
    this.open = false;
    this.openSeq += 1;
    this.menuOpen = false;
    clearInterval(this.clockTimer);
    clearTimeout(this.digestTimer);
  }

  private onPopState = (): void => {
    if (!this.open || !this.pushed) return;
    this.finishClose();
    const to = this.navigateTo;
    this.navigateTo = null;
    if (to) this.goTo(to);
  };

  /** A link in the panel: on the phone the sheet closes first, because the user must see the page they asked for. */
  follow(href: string): void {
    if (!(this.open && this.sheet)) {
      router.go(href);
      return;
    }
    if (this.pushed && history.state?.aiSheet) {
      this.navigateTo = href;
      history.back();
    } else {
      this.finishClose();
      this.goTo(href);
    }
  }

  private goTo(href: string): void {
    router.go(href);
    // focus goes to the new page's main
    setTimeout(() => {
      const main = document.querySelector<HTMLElement>("main");
      if (!main) return;
      main.tabIndex = -1;
      main.focus({ preventScroll: true });
    }, 0);
  }

  selectTab(tab: AiTab): void {
    this.tab = tab;
    remember(KEY_TAB, tab);
    if (tab === "ask") this.unread = false;
    if (this.open) this.enterTab();
  }

  selectWindow(window: DigestWindow): void {
    this.window = window;
    remember(KEY_WINDOW, String(window));
    if (this.open && this.tab === "digest") void this.enterDigest();
  }

  private enterTab(): void {
    clearTimeout(this.digestTimer);
    if (this.tab === "digest") void this.enterDigest();
    else {
      this.unread = false;
      if (this.conversationId && !this.messages.length && !this.loadingConversation) void this.openConversation(this.conversationId);
    }
  }

  private onVisibility = (): void => {
    if (document.visibilityState !== "visible") {
      clearTimeout(this.digestTimer);
      return;
    }
    void this.readStatus();
    if (this.digestActive && this.digestWanted(this.window)) void this.refreshDigest(this.window);
    else this.scheduleDigest();
  };

  // ---- status ----------------------------------------------------------------------------------------------------

  readStatus(): Promise<void> {
    this.statusRead = this.fetchStatus();
    return this.statusRead;
  }

  private async fetchStatus(): Promise<void> {
    try {
      this.status = await aiApi.status();
      this.statusFailed = false;
    } catch {
      this.statusFailed = true;
    }
    this.lastStatusRead = Date.now();
  }

  // ---- digest (decision 87: GET on open, POST only when stale, only while open, on DIGEST and visible) -------------

  private get freshMs(): number {
    return (this.status?.fresh_min ?? DEFAULT_FRESH_MIN) * 60_000;
  }

  private get digestActive(): boolean {
    return this.open && this.tab === "digest" && document.visibilityState === "visible";
  }

  /** the shown digest's age in seconds, moving with the clock */
  ageSeconds(window: DigestWindow): number | null {
    const slot = this.digests[window];
    return slot.digest ? slot.digest.age_s + Math.max(0, (this.now - slot.receivedAt) / 1000) : null;
  }

  private anchor(slot: DigestSlot): number {
    const generated = slot.digest ? slot.receivedAt - slot.digest.age_s * 1000 : 0;
    return Math.max(slot.lastPostDone, generated);
  }

  private digestWanted(window: DigestWindow): boolean {
    const slot = this.digests[window];
    if (slot.generating || this.digestOffSentence) return false;
    if (!slot.digest || !slot.digest.fresh) return true;
    return Date.now() - this.anchor(slot) >= this.freshMs;
  }

  private async enterDigest(): Promise<void> {
    const window = this.window;
    await Promise.all([this.loadDigest(window), this.statusRead ?? this.readStatus()]);
    if (!this.digestActive || this.window !== window) return;
    if (this.digestWanted(window)) void this.refreshDigest(window);
    else this.scheduleDigest();
  }

  /** `GET`: whatever the server holds, never a call to Claude */
  private async loadDigest(window: DigestWindow): Promise<void> {
    const slot = this.digests[window];
    // with AI off nothing can make a digest, so a window that already answered 404 will answer 404 again
    if (slot.none && this.digestOffSentence) return;
    try {
      const digest = await aiApi.digest(window);
      if (!slot.digest || !slot.generating) this.adopt(slot, digest);
      slot.none = false;
      slot.failed = false;
    } catch (error) {
      if (error instanceof AiError && error.status === 404) slot.none = true;
      else if (!slot.digest) slot.failed = true;
    }
    slot.checked = true;
  }

  private adopt(slot: DigestSlot, digest: Digest): void {
    slot.digest = digest;
    slot.receivedAt = Date.now();
    this.now = Date.now();
  }

  /** REFRESH, the timer and the stale rule all come here: one POST at a time per window. */
  async refreshDigest(window: DigestWindow = this.window): Promise<void> {
    const slot = this.digests[window];
    if (slot.generating) return;
    slot.generating = true;
    slot.failed = false;
    clearTimeout(this.digestTimer);
    const before = slot.digest?.id ?? null;
    try {
      const digest = await aiApi.refreshDigest(window);
      if (digest.state === "failed") {
        slot.failed = true;
      } else {
        this.adopt(slot, digest);
        slot.none = false;
        this.digestBlock = null;
        if (digest.id === before) this.flashUpToDate(slot);
        else if (before !== null) this.announcement = `Digest updated: ${digest.headline}`;
      }
    } catch (error) {
      slot.failed = true;
      if (error instanceof AiError && error.status === 503) {
        slot.failed = false;
        this.digestBlock = digestBlockSentence(error.code, this.status);
        void this.readStatus();
      }
    } finally {
      slot.generating = false;
      slot.lastPostDone = Date.now();
      this.scheduleDigest();
    }
  }

  private flashUpToDate(slot: DigestSlot): void {
    slot.upToDate = true;
    setTimeout(() => (slot.upToDate = false), UP_TO_DATE_MS);
  }

  /** the next POST: `fresh_min` after the last one finished, only while the panel is open on DIGEST and visible */
  private scheduleDigest(): void {
    clearTimeout(this.digestTimer);
    const window = this.window;
    const slot = this.digests[window];
    if (!this.digestActive || slot.generating || this.digestOffSentence) return;
    const anchor = this.anchor(slot) || Date.now();
    const delay = Math.max(0, anchor + this.freshMs - Date.now());
    this.digestTimer = setTimeout(() => {
      if (this.digestActive && this.window === window) void this.refreshDigest(window);
    }, delay);
  }

  // ---- ask -------------------------------------------------------------------------------------------------------

  async loadConversations(): Promise<void> {
    try {
      this.conversations = await aiApi.conversations();
      this.conversationsFailed = false;
    } catch {
      this.conversationsFailed = true;
    }
  }

  async openConversation(id: string): Promise<void> {
    if (this.streaming) return;
    this.loadingConversation = true;
    this.threadNotice = null;
    try {
      const conversation = await aiApi.conversation(id);
      this.messages = conversation.messages.map(storedMessage);
      this.conversationId = conversation.id;
      this.title = conversation.title;
      this.full = false;
      remember(KEY_CONVERSATION, conversation.id);
    } catch (error) {
      if (error instanceof AiError && error.status === 404) {
        this.newConversation();
        this.threadNotice = { tone: "calm", text: CONVERSATION_GONE };
      } else {
        this.threadNotice = { tone: "fault", text: "Could not load the conversation. Try again." };
      }
    } finally {
      this.loadingConversation = false;
    }
  }

  /** NEW: clears the thread and forgets the open conversation; the draft stays */
  newConversation(): void {
    if (!this.streaming) this.resetThread();
  }

  private resetThread(): void {
    this.conversationId = null;
    this.title = null;
    this.messages = [];
    this.full = false;
    this.threadNotice = null;
    remember(KEY_CONVERSATION, null);
  }

  async deleteConversation(id: string): Promise<boolean> {
    try {
      await aiApi.deleteConversation(id);
    } catch {
      return false;
    }
    this.conversations = this.conversations?.filter((c) => c.id !== id) ?? null;
    if (id === this.conversationId) this.newConversation();
    return true;
  }

  /** Send a question and stream the answer into the thread. */
  async send(text: string): Promise<void> {
    const question = text.trim();
    if (!question || this.streaming || this.chatBlockView || this.conversationFull) return;
    this.draft = "";
    this.threadNotice = null;
    this.messages.push(message("user", question), message("assistant", ""));
    const user = this.messages.at(-2) as Message;
    const answer = this.messages.at(-1) as Message;
    answer.phase = "streaming";
    answer.label = "WORKING";
    this.streaming = true;
    const abort = new AbortController();
    this.abort = abort;
    let ended = false;
    try {
      for await (const event of aiApi.chat(this.conversationId, question, abort.signal)) {
        switch (event.event) {
          case "start":
            this.conversationId = event.data.conversation_id;
            this.title = event.data.title;
            user.restarted = event.data.restarted;
            remember(KEY_CONVERSATION, this.conversationId);
            break;
          case "status":
            answer.label = event.data.label;
            this.announcement = sentenceCase(event.data.label);
            break;
          case "text":
            answer.label = null;
            this.appendText(answer, event.data.delta);
            break;
          case "citations":
            this.flushText(answer);
            answer.citations = event.data.items;
            answer.label = null;
            break;
          case "done":
            ended = true;
            this.finish(answer, event.data.cost_usd, event.data.stop_reason);
            break;
          case "error":
            ended = true;
            this.fail(user, answer, chatNotice({ code: event.data.code }, this.status), event.data.code);
            break;
        }
      }
      if (!ended) {
        if (abort.signal.aborted) this.stopped(user, answer);
        else this.fail(user, answer, chatNotice({ code: null }, this.status), null);
      }
    } catch (error) {
      if (abort.signal.aborted) this.stopped(user, answer);
      else if (error instanceof AiError) this.fail(user, answer, chatNotice(error, this.status), error.code ?? String(error.status));
      else this.fail(user, answer, chatNotice({ code: null }, this.status), null);
    } finally {
      this.flushText(answer);
      this.streaming = false;
      this.abort = null;
    }
  }

  /** STOP: the partial answer stays, marked as not saved */
  stopAnswer(): void {
    this.abort?.abort();
  }

  private appendText(answer: Message, delta: string): void {
    this.pending += delta;
    if (this.frame) return;
    if (typeof requestAnimationFrame !== "function") {
      this.flushText(answer);
      return;
    }
    this.frame = requestAnimationFrame(() => this.flushText(answer));
  }

  private flushText(answer: Message): void {
    if (this.frame && typeof cancelAnimationFrame === "function") cancelAnimationFrame(this.frame);
    this.frame = 0;
    answer.text += this.pending;
    this.pending = "";
  }

  private finish(answer: Message, costUsd: number, stopReason: string): void {
    this.flushText(answer);
    answer.phase = "done";
    answer.label = null;
    answer.costUsd = costUsd;
    answer.stopReason = stopReason;
    answer.citations ??= [];
    this.conversations = null; // stale: read again when the menu next opens
    if (!this.askVisible) this.unread = true;
    const sources = answer.citations.filter((c) => c.verified).length;
    this.announcement = sources ? `Answer ready, ${sources} sources.` : "Answer ready.";
  }

  private stopped(user: Message, answer: Message): void {
    this.flushText(answer);
    user.notSaved = true;
    answer.phase = "stopped";
    answer.label = null;
    if (!this.draft) this.draft = user.text;
  }

  /**
   * The answer failed. A failed turn keeps its place with the sentence under it, and the question goes back into the
   * composer. Four refusals instead replace the composer (AI off, used up, admins only, a key problem) and two ask for
   * a new conversation; for those the turn is dropped, because nothing was ever started.
   */
  private fail(user: Message, answer: Message, notice: Notice, code: string | null): void {
    this.flushText(answer);
    if (code && REREAD_STATUS_CODES.includes(code)) void this.readStatus();
    const dropped = code !== null && ["ai_off", "budget_exhausted", "chat_not_allowed", "bad_api_key", "conversation_full", "not_found"].includes(code);
    if (dropped) {
      this.messages = this.messages.filter((m) => m !== user && m !== answer);
      if (!this.draft) this.draft = user.text;
      if (code === "conversation_full") this.full = true;
      else if (code === "not_found") {
        this.resetThread();
        this.threadNotice = notice;
      } else {
        const title = code === "budget_exhausted" ? "LIMIT REACHED" : code === "chat_not_allowed" ? "ADMIN ONLY" : "AI OFF";
        this.chatBlock = { title, sentence: notice.text };
      }
      return;
    }
    user.notSaved = true;
    answer.phase = "failed";
    answer.label = null;
    answer.notice = notice;
    if (!this.draft) this.draft = user.text;
  }
}

function storedMessage(stored: StoredMessage): Message {
  const item = message(stored.role, stored.text, stored.created_at);
  item.citations = stored.role === "assistant" ? stored.citations : [];
  return item;
}

/** the sentence for a 503 from the digest POST, used when the status does not say why */
function digestBlockSentence(code: string | null, status: AiStatus | null): string {
  if (status && digestOff(status)) return digestOff(status) as string;
  return code === "budget_exhausted" ? "Today's digest budget is used up, back at 00:00." : "AI is off.";
}

export const ai = new AiStore();

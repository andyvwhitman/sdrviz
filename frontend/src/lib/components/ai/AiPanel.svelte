<script lang="ts" module>
  /** the open/close this panel last acted on: the shell remounts the panel between routes, and that must not steal focus */
  let handledSeq = 0;
</script>

<script lang="ts">
  /**
   * The AI panel (direction 2): docked right on the desktop, a full-screen sheet on the phone. It is moved to <body>,
   * never reflows the page, and tells the map how much room it takes through `--ai-inset`. All state is in the store.
   */
  import { tick, untrack } from "svelte";
  import Glyph from "$lib/components/Glyph.svelte";
  import { ai, type AiTab } from "$lib/stores/ai.svelte";
  import AskTab from "./AskTab.svelte";
  import Composer from "./Composer.svelte";
  import DigestTab from "./DigestTab.svelte";
  import { portal } from "./portal";
  import { CAPTION } from "./sentences";

  const TABS: { id: AiTab; name: string }[] = [
    { id: "digest", name: "DIGEST" },
    { id: "ask", name: "ASK" },
  ];
  const CLOSE_MS = 120;

  let root = $state<HTMLElement>();
  /** stays true for the close animation after `ai.open` goes false */
  let rendered = $state(untrack(() => ai.open));

  $effect(() => {
    if (ai.open) {
      rendered = true;
      return;
    }
    if (!rendered) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timer = setTimeout(() => (rendered = false), reduced ? 0 : CLOSE_MS);
    return () => clearTimeout(timer);
  });

  // the map and other fixed controls keep clear of the docked panel (decision 100)
  $effect(() => {
    document.documentElement.style.setProperty("--ai-inset", ai.open && !ai.sheet ? "var(--ai-w)" : "0px");
    return () => document.documentElement.style.setProperty("--ai-inset", "0px");
  });

  // the phone sheet is modal: the page under it is inert, and it rides above the on-screen keyboard
  $effect(() => {
    if (!ai.open || !ai.sheet || !root) return;
    const page = [...document.querySelectorAll<HTMLElement>(".pg, .hud-stage")];
    page.forEach((el) => (el.inert = true));
    const viewport = window.visualViewport;
    const fit = (): void => root?.style.setProperty("--ai-vh", `${viewport?.height ?? innerHeight}px`);
    fit();
    viewport?.addEventListener("resize", fit);
    return () => {
      page.forEach((el) => (el.inert = false));
      viewport?.removeEventListener("resize", fit);
    };
  });

  // focus moves in on open and back to the bar control on close
  $effect(() => {
    if (ai.openSeq === handledSeq) return;
    handledSeq = ai.openSeq;
    if (ai.open) {
      void tick().then(() => {
        const composer = ai.tab === "ask" && !ai.chatBlockView ? document.getElementById("ai-composer") : null;
        (composer ?? document.getElementById(`ai-tab-${ai.tab}`))?.focus();
      });
    } else {
      document.querySelector<HTMLElement>(ai.sheet ? ".ai-btn--phone" : ".ai-btn--bar")?.focus();
    }
  });

  /** Esc is caught before the page under the panel sees it, so a Live Ops pane or the map panel does not also close. */
  function escape(event: KeyboardEvent): void {
    if (event.key !== "Escape" || !ai.open) return;
    if (document.querySelector('[aria-modal="true"]:not(#ai-panel)')) return;
    event.preventDefault();
    event.stopPropagation();
    if (ai.menuOpen) ai.menuOpen = false;
    else ai.close();
  }

  function tabKeys(event: KeyboardEvent): void {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = TABS[(TABS.findIndex((t) => t.id === ai.tab) + step + TABS.length) % TABS.length].id;
    ai.selectTab(next);
    void tick().then(() => document.getElementById(`ai-tab-${next}`)?.focus());
  }

  /** the sheet traps Tab inside itself */
  function trap(event: KeyboardEvent): void {
    if (event.key !== "Tab" || !ai.sheet || !root) return;
    const focusable = [...root.querySelectorAll<HTMLElement>("button, a[href], textarea, [tabindex]:not([tabindex='-1'])")].filter((el) => !el.hasAttribute("disabled") && el.offsetParent !== null);
    if (!focusable.length) return;
    const first = focusable[0];
    const lastEl = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      lastEl.focus();
    } else if (!event.shiftKey && document.activeElement === lastEl) {
      event.preventDefault();
      first.focus();
    }
  }
</script>

<svelte:window onkeydowncapture={escape} />

{#if rendered}
  <div
    id="ai-panel"
    class="ai-panel"
    class:is-closing={!ai.open}
    class:is-entering={ai.entering}
    role="dialog"
    aria-modal={ai.sheet ? "true" : "false"}
    aria-label="AI"
    tabindex="-1"
    bind:this={root}
    use:portal
    onkeydown={trap}
  >
    {#if !ai.sheet}<i class="ai-reg ai-reg--top"></i><i class="ai-reg ai-reg--bottom"></i>{/if}

    <div class="ai-head">
      <div class="tabs ai-tabs" role="tablist" aria-label="AI" tabindex="-1" onkeydown={tabKeys}>
        {#each TABS as tab (tab.id)}
          <button
            id="ai-tab-{tab.id}"
            class="tab"
            type="button"
            role="tab"
            aria-selected={ai.tab === tab.id}
            aria-controls="ai-tabpanel-{tab.id}"
            tabindex={ai.tab === tab.id ? 0 : -1}
            onclick={() => ai.selectTab(tab.id)}>{tab.name}</button
          >
        {/each}
      </div>
      <button class="ai-close" type="button" aria-label="Close AI panel (Esc)" title="Close AI panel (Esc)" onclick={() => ai.close()}><Glyph name="close" size={16} /></button>
    </div>

    {#key ai.tab}
      <div class="ai-tp">
        {#if ai.tab === "digest"}<DigestTab />{:else}<AskTab />{/if}
      </div>
    {/key}

    <div class="ai-caption" title={CAPTION}>{CAPTION}</div>
    {#if ai.tab === "ask"}<Composer />{/if}

    <div class="ai-live" role="status" aria-live="polite">{ai.announcement}</div>
  </div>
{/if}

<style>
  :global(:root) { --ai-w: 480px; --ai-inset: 0px; }
  @media (max-width: 1279px) { :global(:root) { --ai-w: 420px; } }

  .ai-panel {
    position: fixed; top: var(--header-h); bottom: var(--status-h); right: 0; width: var(--ai-w); z-index: 24;
    display: flex; flex-direction: column; background: var(--bg-panel); outline: none;
    box-shadow: -16px 0 32px rgb(0 0 0 / 0.45);
  }
  /* the left hairline, drawn top to bottom when the panel opens */
  .ai-panel::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 1px; background: var(--line-faint); pointer-events: none; }
  .ai-panel.is-entering { animation: ai-in var(--t-commit) var(--ease-instrument); }
  .ai-panel.is-entering::before { animation: ai-line var(--t-commit) var(--ease-instrument); transform-origin: top; }
  .ai-panel.is-entering > :global(.ai-head), .ai-panel.is-entering > :global(.ai-tp), .ai-panel.is-entering > :global(.ai-caption) { animation: ai-fade var(--t-flash) var(--ease-instrument) 80ms backwards; }
  .ai-panel.is-closing { opacity: 0; transform: translateX(8px); transition: opacity var(--t-flash) var(--ease-in-out), transform var(--t-flash) var(--ease-in-out); pointer-events: none; }
  @keyframes ai-in { from { opacity: 0; transform: translateX(16px); } }
  @keyframes ai-line { from { transform: scaleY(0); } }
  @keyframes ai-fade { from { opacity: 0; } }

  /* registration marks: top-left and bottom-left only, the right edge is the window */
  .ai-reg { position: absolute; left: 0; width: 8px; height: 8px; pointer-events: none; }
  .ai-reg--top { top: 0; border-top: 1px solid var(--line); border-left: 1px solid var(--line); }
  .ai-reg--bottom { bottom: 0; border-bottom: 1px solid var(--line); border-left: 1px solid var(--line); }

  .ai-head { flex: none; height: 40px; display: flex; align-items: flex-end; justify-content: space-between; padding: 0 4px 0 20px; border-bottom: 1px solid var(--grid); box-sizing: border-box; }
  .ai-tabs { --tabs-h: 32px; --chamfer: 6px; margin-bottom: -1px; }
  .ai-tabs :global(.tab) { padding: 0 18px 0 14px; font-size: var(--fs-12); letter-spacing: 0.12em; border: 0; cursor: pointer; }
  .ai-close { align-self: center; width: 32px; height: 32px; display: grid; place-items: center; padding: 0; border: 0; background: none; color: var(--ink-2); cursor: pointer; }
  .ai-close:hover { color: var(--ink); }
  .ai-close:focus-visible, .ai-tabs :global(.tab:focus-visible) { outline: none; box-shadow: inset 0 0 0 1px var(--state-select); }

  .ai-tp { flex: 1; min-height: 0; display: flex; flex-direction: column; animation: ai-fade var(--t-micro) var(--ease-instrument); }
  .ai-panel :global(.ai-toolbar) {
    flex: none; height: 40px; box-sizing: border-box; display: flex; align-items: center; gap: 12px; padding: 0 20px; border-bottom: 1px solid var(--grid);
  }
  .ai-panel :global(.ai-body) {
    flex: 1; min-height: 0; overflow-y: auto; padding: 16px 20px 24px; scrollbar-width: thin; scrollbar-color: var(--line-faint) transparent; scrollbar-gutter: stable;
    overscroll-behavior: contain;
  }
  .ai-caption {
    flex: none; height: 28px; line-height: 28px; padding: 0 20px; border-top: 1px solid var(--grid); box-sizing: border-box; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    font: 400 var(--fs-11)/27px var(--font-read); color: var(--ink-3);
  }
  .ai-live { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

  @media (max-width: 899px) {
    .ai-panel { inset: 0 0 auto 0; width: auto; height: var(--ai-vh, 100dvh); z-index: 40; background: var(--bg-void); box-shadow: none; }
    .ai-panel::before { display: none; }
    .ai-panel.is-entering { animation-name: ai-in-sheet; }
    .ai-head { height: 44px; padding-left: 16px; padding-right: 0; }
    .ai-tabs { --tabs-h: 44px; }
    .ai-close { width: 44px; height: 44px; }
    .ai-panel :global(.ai-toolbar) { height: 44px; padding: 0 16px; }
    .ai-panel :global(.ai-body) { padding: 16px 16px 24px; scrollbar-gutter: auto; }
    /* safety copy: it wraps to two lines on a phone, never an ellipsis */
    .ai-caption { height: auto; min-height: 28px; padding: 6px 16px; white-space: normal; overflow: visible; text-overflow: clip; font-size: var(--fs-11); line-height: 1.35; }
    .ai-panel.is-closing { transform: translateY(8px); }
    @keyframes ai-in-sheet { from { opacity: 0; transform: translateY(24px); } }
  }
  @media (prefers-reduced-motion: reduce) {
    .ai-panel.is-entering, .ai-panel.is-entering::before, .ai-panel.is-entering > :global(*), .ai-tp { animation: none; }
    .ai-panel.is-closing { transition: none; }
  }
</style>

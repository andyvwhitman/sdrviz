<script lang="ts">
  /**
   * The bar's one AI control (direction 1). On the desktop bar it is a 24 px bracketed chip; under 900 it is a 44 x 44
   * button that draws the same chip. Its mark and kind follow the status; the panel opens from it and from the A key.
   */
  import { ai } from "$lib/stores/ai.svelte";
  import Ticker from "./Ticker.svelte";

  interface Props {
    /** `bar` on the desktop bar, `phone` in the narrow bar's row */
    variant?: "bar" | "phone";
  }
  let { variant = "bar" }: Props = $props();

  const view = $derived(ai.chip);
  /** the narrow bar has no room for the words LIMIT and OFF: the hollow square and the title say it */
  const text = $derived(variant === "phone" ? "AI" : view.text);
</script>

<button
  class="ai-btn ai-btn--{variant}"
  type="button"
  aria-haspopup="dialog"
  aria-expanded={ai.open}
  aria-controls="ai-panel"
  aria-keyshortcuts="A"
  aria-label={view.label}
  title={view.label}
  onclick={() => ai.toggle()}
>
  <span class="chip ai-chip" data-chip={view.kind}>
    {#if view.mark === "ticker"}<Ticker />{:else if view.mark !== "none"}<i class="ai-mark ai-mark--{view.mark}"></i>{/if}
    <span class:is-dim={view.dim}>{text}</span>
    {#if ai.unread}<i class="ai-unread"></i>{/if}
  </span>
</button>

<style>
  .ai-btn { display: inline-flex; align-items: center; justify-content: center; padding: 0; border: 0; background: none; color: inherit; cursor: pointer; }
  .ai-btn--bar { height: 24px; }
  .ai-btn--phone { width: 44px; height: 44px; }
  .ai-btn:focus-visible { outline: none; }
  .ai-btn:focus-visible .ai-chip { box-shadow: inset 0 0 0 1px var(--state-select); }

  :global(.hud-header) .ai-chip {
    min-width: 44px; justify-content: center; gap: 6px; padding: 0 10px; --arm: 3px;
    font: 600 12px/1 var(--font-label); letter-spacing: 0.12em; text-transform: uppercase;
  }
  .ai-btn:hover .ai-chip { color: var(--ink); }
  .ai-btn--phone .ai-chip { font-size: 13px; }
  .is-dim { color: var(--ink-3); }

  .ai-mark { flex: none; width: 6px; height: 6px; box-sizing: border-box; }
  .ai-mark--filled { background: var(--state-idle); }
  .ai-mark--hollow { box-shadow: inset 0 0 0 1px var(--ink-3); }
  .ai-mark--hollow-stale { box-shadow: inset 0 0 0 1px var(--state-stale); }
  .ai-unread { flex: none; width: 5px; height: 5px; margin-left: 0; background: var(--state-select); }
</style>

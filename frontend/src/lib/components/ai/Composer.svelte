<script lang="ts">
  /** The question box: Enter sends, Shift+Enter is a new line, and SEND becomes STOP while an answer streams (direction 4.4). */
  import Button from "$lib/components/Button.svelte";
  import { ai } from "$lib/stores/ai.svelte";
  import Band from "./Band.svelte";
  import { count } from "./format";
  import { MAX_TURNS } from "./sentences";

  const LIMIT = 2000;
  const COUNTER_FROM = 1800;
  const MAX_ROWS = 6;

  let field = $state<HTMLTextAreaElement>();
  const empty = $derived(!ai.draft.trim());

  // one row, growing to six, then it scrolls
  $effect(() => {
    void ai.draft;
    if (!field) return;
    field.style.height = "auto";
    const line = parseFloat(getComputedStyle(field).lineHeight) || 24;
    const max = line * MAX_ROWS + 16;
    field.style.height = `${Math.min(field.scrollHeight, max)}px`;
  });

  const coarse = (): boolean => typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;

  function keys(event: KeyboardEvent): void {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing || coarse()) return;
    event.preventDefault();
    if (ai.streaming) return;
    void ai.send(ai.draft);
  }
</script>

{#if ai.chatBlockView}
  <!-- the body above says why: no composer -->
{:else if ai.conversationFull}
  <div class="cp cp--full">
    <Band notice={{ tone: "calm", text: `This conversation has reached ${MAX_TURNS} questions. Start a new one to keep asking.` }}>
      <Button sm primary onclick={() => ai.newConversation()}>NEW CONVERSATION</Button>
    </Band>
  </div>
{:else}
  <form class="cp" onsubmit={(e) => { e.preventDefault(); if (!ai.streaming) void ai.send(ai.draft); }}>
    <div class="cp-row">
      <textarea
        id="ai-composer"
        bind:this={field}
        bind:value={ai.draft}
        class="cp-field"
        rows="1"
        maxlength={LIMIT}
        placeholder="Ask about what was said on the radio"
        aria-label="Question for the AI"
        readonly={ai.streaming}
        aria-disabled={ai.streaming}
        onkeydown={keys}
      ></textarea>
      {#if ai.streaming}
        <Button sm onclick={() => ai.stopAnswer()}>STOP</Button>
      {:else}
        <Button sm primary type="submit" disabled={empty}>SEND</Button>
      {/if}
    </div>
    <div class="cp-hint t-micro">
      <span class="cp-keys">ENTER SENDS &middot; SHIFT+ENTER NEW LINE</span>
      {#if ai.draft.length >= COUNTER_FROM}
        <span class="cp-count" class:is-full={ai.draft.length >= LIMIT}>{count(ai.draft.length)} / {count(LIMIT)}</span>
      {/if}
    </div>
  </form>
{/if}

<style>
  .cp { padding: 12px 20px; border-top: 1px solid var(--grid); }
  .cp--full { padding-bottom: 4px; }
  .cp--full :global(.bd) { margin-bottom: 8px; }
  .cp-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; align-items: end; }
  .cp-field {
    box-sizing: border-box; width: 100%; min-height: 40px; resize: none; margin: 0; padding: 8px 10px; border: 0; border-radius: 0;
    background: var(--bg-void); box-shadow: inset 0 0 0 1px var(--line-faint); color: var(--ink); outline: none;
    font: 400 var(--fs-13)/1.45 var(--font-read); scrollbar-width: thin;
  }
  .cp-field:focus { box-shadow: inset 0 0 0 1px var(--line); }
  .cp-field:focus-visible { outline: none; }
  .cp-field[aria-disabled="true"] { color: var(--ink-3); }
  .cp-field::placeholder { color: var(--ink-3); }
  .cp-hint { margin-top: 6px; display: flex; justify-content: space-between; gap: 12px; min-height: 14px; }
  .cp-count { margin-left: auto; font: 400 var(--fs-11)/1 var(--font-data); letter-spacing: 0; color: var(--ink-2); }
  .cp-count.is-full { color: var(--ink); }
  @media (pointer: coarse) { .cp-keys { display: none; } }
  @media (max-width: 899px) {
    .cp { padding: 8px 16px calc(8px + env(safe-area-inset-bottom)); }
    .cp-row :global(.btn--sm) { height: 44px; }
  }
</style>

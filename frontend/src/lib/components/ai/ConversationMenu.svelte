<script lang="ts">
  /** The list of the user's conversations under the ASK toolbar (direction 4.1). Esc is handled by the panel (it closes the menu before the panel). */
  import { onMount, tick } from "svelte";
  import { slide } from "svelte/transition";
  import Button from "$lib/components/Button.svelte";
  import Glyph from "$lib/components/Glyph.svelte";
  import { ai } from "$lib/stores/ai.svelte";
  import { agoText } from "./format";

  interface Props {
    onclose: () => void;
  }
  let { onclose }: Props = $props();

  let list = $state<HTMLElement>();
  let active = $state(0);
  /** the row asking "delete this conversation?" */
  let confirming = $state<string | null>(null);
  const rows = $derived(ai.conversations ?? []);
  const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  onMount(() => {
    void ai.loadConversations().then(async () => {
      active = Math.max(0, rows.findIndex((c) => c.id === ai.conversationId));
      await tick();
      focusRow();
    });
    list?.focus();
    const outside = (event: PointerEvent): void => {
      if (event.target instanceof Node && !list?.contains(event.target) && !(event.target as Element).closest?.(".as-picker")) onclose();
    };
    document.addEventListener("pointerdown", outside, true);
    return () => document.removeEventListener("pointerdown", outside, true);
  });

  const focusRow = (): void => list?.querySelector<HTMLElement>(`[data-row="${active}"]`)?.focus();

  function open(id: string): void {
    onclose();
    void ai.openConversation(id);
  }

  async function remove(id: string): Promise<void> {
    confirming = null;
    await ai.deleteConversation(id);
    active = Math.min(active, Math.max(0, rows.length - 1));
    await tick();
    focusRow();
  }

  async function ask(index: number): Promise<void> {
    confirming = rows[index].id;
    await tick();
    list?.querySelector<HTMLElement>("[data-keep] button")?.focus();
  }

  async function keys(event: KeyboardEvent): Promise<void> {
    if (confirming || !rows.length) return;
    let next = active;
    if (event.key === "ArrowDown") next = (active + 1) % rows.length;
    else if (event.key === "ArrowUp") next = (active - 1 + rows.length) % rows.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = rows.length - 1;
    else if (event.key === "Enter") return void (event.preventDefault(), open(rows[active].id));
    else if (event.key === "Delete" || event.key === "Backspace") return void (event.preventDefault(), await ask(active));
    else if (event.key === "Tab") return onclose();
    else return;
    event.preventDefault();
    active = next;
    await tick();
    focusRow();
  }
</script>

<div class="cm br br--line" bind:this={list} role="listbox" aria-label="Conversations" tabindex="-1" onkeydown={keys}>
  <div class="cm-head"><span class="t-micro">CONVERSATIONS</span><span class="t-micro">KEPT 30 DAYS &middot; THIS BROWSER</span></div>
  {#if ai.conversationsFailed && !ai.conversations}
    <div class="cm-empty">CONVERSATIONS UNAVAILABLE</div>
  {:else if ai.conversations && !rows.length}
    <div class="cm-empty cm-empty--none">NO CONVERSATIONS YET</div>
  {:else}
    <div class="cm-rows">
      {#each rows as conversation, i (conversation.id)}
        <!-- the keys of the whole list are handled by the listbox -->
        <!-- svelte-ignore a11y_click_events_have_key_events -->
        <div
          class="cm-row"
          class:is-open={conversation.id === ai.conversationId}
          role="option"
          aria-selected={conversation.id === ai.conversationId}
          data-row={i}
          tabindex={i === active ? 0 : -1}
          out:slide={{ duration: reduced ? 0 : 250 }}
          onfocus={() => (active = i)}
          onclick={() => confirming !== conversation.id && open(conversation.id)}
        >
          {#if confirming === conversation.id}
            <span class="cm-ask">DELETE THIS CONVERSATION?</span>
            <Button sm onclick={() => void remove(conversation.id)}>DELETE</Button>
            <span data-keep><Button sm onclick={() => (confirming = null)}>KEEP</Button></span>
          {:else}
            <span class="cm-title">{conversation.title}</span>
            <span class="cm-meta">{conversation.turns} TURNS &middot; {agoText((Date.now() - new Date(conversation.updated_at).getTime()) / 1000)}</span>
            <button
              class="cm-del"
              type="button"
              tabindex="-1"
              aria-label="Delete conversation"
              onclick={(e) => { e.stopPropagation(); void ask(i); }}><Glyph name="close" size={12} /></button
            >
          {/if}
        </div>
      {/each}
    </div>
  {/if}
</div>

<style>
  .cm { position: absolute; z-index: 2; left: 12px; right: 12px; top: calc(100% + 4px); background: var(--bg-raised); outline: none; box-shadow: 0 12px 32px rgb(0 0 0 / 0.5); }
  .cm-head { display: flex; justify-content: space-between; align-items: center; height: 28px; padding: 0 12px; border-bottom: 1px solid var(--grid); }
  .cm-rows { max-height: 352px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: var(--line-faint) transparent; }
  .cm-row { display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 0 4px 0 12px; cursor: pointer; outline: none; overflow: hidden; }
  .cm-row:hover, .cm-row:focus-visible { background: var(--bg-panel); }
  .cm-row:focus-visible { box-shadow: inset 0 0 0 1px var(--state-select); }
  .cm-row.is-open { box-shadow: inset 2px 0 0 var(--state-select); }
  .cm-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 500 var(--fs-12)/1.2 var(--font-read); color: var(--ink-2); }
  .cm-row.is-open .cm-title { color: var(--ink); }
  .cm-meta { flex: none; font: 400 var(--fs-11)/1 var(--font-data); color: var(--ink-3); white-space: nowrap; }
  .cm-del { flex: none; width: 32px; height: 32px; display: grid; place-items: center; padding: 0; border: 0; background: none; color: var(--ink-3); cursor: pointer; }
  .cm-del:hover { color: var(--ink); }
  .cm-ask { flex: 1; font: 500 var(--fs-11)/1.2 var(--font-label); letter-spacing: var(--track-label); color: var(--ink); }
  .cm-empty { padding: 14px 12px; font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); color: var(--ink-2); }
  .cm-empty--none { color: var(--ink-3); }
  @media (max-width: 899px) { .cm-row { min-height: 48px; } }
</style>

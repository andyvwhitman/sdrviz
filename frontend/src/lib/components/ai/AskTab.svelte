<script lang="ts">
  /** The ASK tab: the conversation picker and NEW, the thread, and what replaces them when chat is off (direction 4 and 7). */
  import { tick } from "svelte";
  import Button from "$lib/components/Button.svelte";
  import Glyph from "$lib/components/Glyph.svelte";
  import { ai } from "$lib/stores/ai.svelte";
  import { session } from "$lib/stores/session.svelte";
  import Band from "./Band.svelte";
  import Block from "./Block.svelte";
  import ConversationMenu from "./ConversationMenu.svelte";
  import { needsKeyFix } from "./sentences";
  import Thread from "./Thread.svelte";

  const EXAMPLES = [
    "What was said on K TOWER in the last hour?",
    "Were any slow orders or speed restrictions given today?",
    "Which frequency was busiest this morning?",
    "Where is Amtrak 2216 right now?",
  ];
  /** follow the bottom only when the reader was this close to it */
  const NEAR_BOTTOM_PX = 48;

  let body = $state<HTMLElement>();
  let picker = $state<HTMLButtonElement>();
  let nearBottom = true;
  let hasNewText = $state(false);

  const off = $derived(ai.chatBlockView);
  const last = $derived(ai.messages.at(-1));
  const textMark = $derived(`${ai.messages.length}:${last?.text.length ?? 0}:${last?.phase}`);

  function scrollToBottom(): void {
    if (!body) return;
    body.scrollTop = body.scrollHeight;
    nearBottom = true;
    hasNewText = false;
  }

  function onscroll(): void {
    if (!body) return;
    nearBottom = body.scrollHeight - body.scrollTop - body.clientHeight <= NEAR_BOTTOM_PX;
    if (nearBottom) hasNewText = false;
  }

  // new text: stay at the bottom if the reader is there, else offer NEW TEXT
  $effect(() => {
    void textMark;
    void tick().then(() => {
      if (nearBottom) scrollToBottom();
      else if (ai.streaming) hasNewText = true;
    });
  });

  // opening the panel or another conversation starts at the bottom
  $effect(() => {
    void ai.conversationId;
    void ai.loadingConversation;
    if (!ai.loadingConversation) void tick().then(scrollToBottom);
  });

  // focus goes back to the picker when the menu closes with the focus lost in it
  let wasOpen = false;
  $effect(() => {
    if (wasOpen && !ai.menuOpen && (document.activeElement === document.body || document.activeElement?.closest(".cm"))) picker?.focus();
    wasOpen = ai.menuOpen;
  });

  function useExample(text: string): void {
    ai.draft = text;
    document.getElementById("ai-composer")?.focus();
  }

  function newConversation(): void {
    ai.menuOpen = false;
    ai.newConversation();
    document.getElementById("ai-composer")?.focus();
  }

  function followSettings(event: MouseEvent): void {
    event.preventDefault();
    ai.follow("/settings");
  }
</script>

<div class="ai-toolbar as-bar">
  {#if !off}
    <button
      bind:this={picker}
      class="as-picker"
      type="button"
      aria-haspopup="listbox"
      aria-expanded={ai.menuOpen}
      onclick={() => (ai.menuOpen = !ai.menuOpen)}
    >
      {#if ai.title && ai.conversationId}<span class="as-title">{ai.title}</span>{:else}<span class="as-none">NEW CONVERSATION</span>{/if}
      <Glyph name="chevron-down" size={12} />
    </button>
    <Button sm disabled={ai.streaming} onclick={newConversation}>NEW</Button>
    {#if ai.menuOpen}<ConversationMenu onclose={() => (ai.menuOpen = false)} />{/if}
  {/if}
</div>

<div class="as-wrap">
  <div class="ai-body" role="tabpanel" aria-labelledby="ai-tab-ask" id="ai-tabpanel-ask" bind:this={body} {onscroll}>
    {#if ai.threadNotice}<Band notice={ai.threadNotice} />{/if}
    {#if ai.messages.length}
      <Thread />
    {:else if ai.loadingConversation}
      <div class="t-micro as-loading" role="status">READING CONVERSATION</div>
    {:else if !off}
      <Block title="ASK ABOUT THE RADIO" sentence="Answers come from the transcripts, traffic counts, the channel map and live trains, and cite the recordings they used." />
      <ul class="as-examples">
        {#each EXAMPLES as example (example)}
          <li>
            <button type="button" class="as-example" onclick={() => useExample(example)}>
              <Glyph name="arrow-right" size={12} /><span>{example}</span>
            </button>
          </li>
        {/each}
      </ul>
    {/if}
    {#if off}
      <Block title={off.title} sentence={off.sentence}>
        {#if session.isAdmin && ai.status && needsKeyFix(ai.status)}
          <a class="btn btn--sm" href="/settings" onclick={followSettings}>AI ACCESS <Glyph name="chevron-right" size={12} /></a>
        {/if}
      </Block>
    {/if}
  </div>
  {#if hasNewText}
    <button class="chip as-newtext" type="button" onclick={scrollToBottom}><Glyph name="arrow-down" size={12} />NEW TEXT</button>
  {/if}
</div>

<style>
  .as-bar { position: relative; }
  .as-picker {
    flex: 1; min-width: 0; height: 32px; display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 0 8px 0 0;
    border: 0; background: none; cursor: pointer; color: var(--ink-2); text-align: left;
  }
  .as-picker:hover { color: var(--ink); }
  .as-title { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 500 var(--fs-12)/1.2 var(--font-read); color: var(--ink); }
  .as-none { font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); color: var(--ink-2); }
  .as-wrap { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; }
  .as-loading { padding-top: 8px; color: var(--ink-2); }
  .as-examples { margin: 16px 0 0; padding: 0; list-style: none; }
  .as-example {
    width: 100%; height: 40px; display: flex; align-items: center; gap: 10px; padding: 0; border: 0; border-bottom: 1px solid var(--grid);
    background: none; cursor: pointer; text-align: left; color: var(--ink-3);
    font: 400 var(--fs-12)/1.2 var(--font-read);
  }
  .as-example span { color: var(--ink-2); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .as-example:hover span { color: var(--ink); }
  .as-newtext { position: absolute; left: 50%; bottom: 12px; transform: translateX(-50%); height: 24px; background: var(--bg-raised); cursor: pointer; color: var(--ink); }
  .as-wrap :global(a.btn) { text-decoration: none; }
  @media (max-width: 899px) {
    .as-example { height: auto; min-height: 48px; padding: 12px 0; align-items: flex-start; }
    .as-example span { white-space: normal; overflow: visible; }
  }
</style>

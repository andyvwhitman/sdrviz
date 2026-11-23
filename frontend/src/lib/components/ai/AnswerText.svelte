<script lang="ts">
  /**
   * Model text, drawn as Svelte text nodes only (direction 6): paragraphs, one-level lists and citation chips. There is no
   * HTML path and no link from this text is ever clickable.
   */
  import type { Citation, RecordingRef } from "$lib/api/ai";
  import { parseAnswer, type Segment } from "./answer";
  import RecordingChip from "./RecordingChip.svelte";

  interface Props {
    text: string;
    streaming?: boolean;
    /** draw the static caret after the last character while streaming */
    caret?: boolean;
    /** the server's verdict on the citations; null while it is pending (chips are dashed) */
    citations?: Citation[] | null;
    /** chips for ids the list does not hold: struck through (chat) or shown as plain text (a digest has no such state) */
    unknown?: "unverified" | "plain";
    size?: "inline" | "row";
  }
  let { text, streaming = false, caret = true, citations = [], unknown = "unverified", size = "inline" }: Props = $props();

  /** punctuation that stays on the chip's line when the sentence wraps */
  const TRAILING_PUNCT = /^[.,;:!?)]+/;

  const showCaret = $derived(streaming && caret);
  const blocks = $derived(parseAnswer(text, { streaming }));
  const byId = $derived(new Map((citations ?? []).map((c) => [c.id, c])));

  function chipOf(id: number): { item: RecordingRef | null; state: "pending" | "verified" | "unverified" } | null {
    if (citations === null) return { item: null, state: "pending" };
    const found = byId.get(id);
    if (found?.verified) return { item: found, state: "verified" };
    if (found) return { item: found, state: "unverified" };
    return unknown === "plain" ? null : { item: null, state: "unverified" };
  }
</script>

{#snippet segments(list: Segment[])}
  {#each list as segment, i (i)}
    {#if segment.type === "text"}{i > 0 && list[i - 1].type === "cite" ? segment.text.replace(TRAILING_PUNCT, "") : segment.text}{:else}
      {@const chip = chipOf(segment.id)}
      {@const next = list[i + 1]}
      {@const punct = next?.type === "text" ? (next.text.match(TRAILING_PUNCT)?.[0] ?? "") : ""}
      {#if chip}<span class="an__nb"><RecordingChip id={segment.id} item={chip.item} state={chip.state} {size} />{punct}</span>{:else}REC {segment.id}{punct}{/if}
    {/if}
  {/each}
{/snippet}

<div class="an" class:is-streaming={streaming}>
  {#each blocks as block, i (i)}
    {#if block.kind === "p"}
      <p class="an__p">{@render segments(block.segments)}{#if showCaret && i === blocks.length - 1}<span class="an__caret"></span>{/if}</p>
    {:else}
      <svelte:element this={block.kind} class="an__list an__list--{block.kind}">
        {#each block.items as item, n (n)}
          <li>{@render segments(item)}{#if showCaret && i === blocks.length - 1 && n === block.items.length - 1}<span class="an__caret"></span>{/if}</li>
        {/each}
      </svelte:element>
    {/if}
  {/each}
  {#if showCaret && blocks.length === 0}<p class="an__p"><span class="an__caret"></span></p>{/if}
</div>

<style>
  .an { font: 400 var(--fs-13)/26px var(--font-read); color: var(--ink); overflow-wrap: anywhere; }
  .an__nb { white-space: nowrap; }
  .an__p { margin: 0 0 10px; white-space: pre-wrap; }
  .an > :last-child { margin-bottom: 0; }
  .an__list { margin: 0 0 10px; padding: 0 0 0 20px; list-style: none; }
  .an__list li { position: relative; margin-bottom: 4px; white-space: pre-wrap; }
  .an__list--ul li::before { content: ""; position: absolute; left: -16px; top: 13px; width: 6px; height: 1px; background: var(--ink-3); }
  .an__list--ol { counter-reset: an; }
  .an__list--ol li { counter-increment: an; }
  .an__list--ol li::before { content: counter(an) "."; position: absolute; left: -20px; width: 20px; padding-right: 4px; box-sizing: border-box; text-align: right; font: 400 var(--fs-11)/26px var(--font-data); color: var(--ink-3); }
  /* a static caret while text arrives: it never blinks */
  .an__caret { display: inline-block; width: 2px; height: 14px; margin-left: 1px; background: var(--line); vertical-align: -2px; }
</style>

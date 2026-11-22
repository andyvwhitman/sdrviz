<script lang="ts">
  /**
   * One citation: a bracket with two targets (direction 5). The time half plays the clip through the shared player;
   * the channel half opens the frequency page at that moment. Pending while an answer streams, struck through and inert
   * when the server could not verify it.
   */
  import type { RecordingRef } from "$lib/api/ai";
  import Glyph from "$lib/components/Glyph.svelte";
  import { ai } from "$lib/stores/ai.svelte";
  import { player } from "../../../screens/frequency/player.svelte";
  import { citationClip } from "./clip";
  import { clockHMS, frequencyHref } from "./format";

  interface Props {
    id: number;
    /** what the server (or the digest) knows about the recording; null when nothing does */
    item?: RecordingRef | null;
    state?: "pending" | "verified" | "unverified";
    /** a row of chips (digest) is taller than a chip inside a sentence */
    size?: "inline" | "row";
  }
  let { id, item = null, state = "verified", size = "inline" }: Props = $props();

  const time = $derived(item ? clockHMS(item.time) : "");
  const label = $derived(item?.label ?? "");
  const href = $derived(item ? frequencyHref(item.freq, item.time) : "");
  const mine = $derived(player.playingId === id);
  const playing = $derived(mine && player.status === "playing");
  const loading = $derived(mine && player.status === "loading");
  const unavailable = $derived(player.isFailed(id) || !player.supported);
  const progress = $derived(mine && player.duration > 0 ? Math.min(1, player.position / player.duration) : 0);
  const unavailableTitle = $derived(player.supported ? "Audio unavailable (audio is kept 90 days)" : "This browser cannot play Ogg Opus");
  const unverifiedText = $derived(`Unverified citation: recording ${id} was not among what the AI read. It may be wrong.`);

  function play(): void {
    if (item) player.toggle(citationClip(item), label);
  }

  function open(event: MouseEvent): void {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    ai.follow(href);
  }
</script>

{#if state === "pending"}
  <span class="rc rc--pending" data-size={size}>REC {id}</span>
{:else if state === "unverified" || !item}
  <!-- focusable on purpose: the reason it is struck through is in its title and label -->
  <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
  <span class="rc rc--unverified" data-size={size} role="img" tabindex="0" title={unverifiedText} aria-label={unverifiedText}>
    {#if item}<span class="rc__time">{time}</span><span class="rc__label">{label}</span>{:else}<span class="rc__time">REC {id}</span>{/if}
  </span>
{:else}
  <span class="chip rc rc--ok" class:is-playing={mine && !loading} data-size={size}>
    <button
      class="rc__play"
      class:is-loading={loading}
      class:is-unavailable={unavailable}
      type="button"
      aria-label="Play {time} on {label}"
      aria-pressed={playing}
      title={unavailable ? unavailableTitle : undefined}
      onclick={play}
    >
      <span class="rc__ico"><Glyph name={playing ? "pause" : "play"} size={10} /></span>
      <span class="rc__time">{time}</span>
    </button>
    <i class="rc__sep"></i>
    <a class="rc__link" {href} aria-label="Open {label} at {time}" onclick={open}>{label}</a>
    {#if mine}<i class="rc__bar" style="width: {progress * 100}%"></i>{/if}
  </span>
{/if}

<style>
  .rc {
    --arm: 3px; position: relative; display: inline-flex; align-items: baseline; vertical-align: baseline;
    height: 22px; line-height: 22px; padding: 0 8px; margin: 0 2px; gap: 0; white-space: nowrap; box-sizing: border-box;
    font: 400 var(--fs-11)/22px var(--font-data); font-variant-numeric: tabular-nums;
  }
  .rc[data-size="row"] { height: 24px; line-height: 24px; margin: 0; vertical-align: middle; align-items: center; }
  @media (max-width: 899px) { .rc[data-size="row"] { height: 32px; line-height: 32px; } }

  .rc__play, .rc__link { display: inline-flex; align-items: center; height: 100%; padding: 0; border: 0; background: none; cursor: pointer; line-height: inherit; }
  .rc__play { gap: 6px; color: var(--ink); font: inherit; }
  .rc__ico { display: inline-flex; width: 12px; height: 12px; align-items: center; justify-content: center; }
  .rc__sep { align-self: center; width: 1px; height: 12px; margin: 0 6px; background: var(--line-faint); }
  .rc__link { color: var(--ink-2); font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: 0.06em; text-transform: uppercase; max-width: 112px; overflow: hidden; text-overflow: ellipsis; display: inline-block; line-height: inherit; }
  .rc__link:hover { color: var(--ink); }
  .rc--ok:has(.rc__link:hover)::before { --c: var(--line); }
  .rc.is-playing::before { --c: var(--line); }
  .rc__bar { position: absolute; left: 4px; bottom: 3px; height: 1px; max-width: calc(100% - 8px); background: var(--ink); pointer-events: none; }
  .rc__play.is-loading .rc__ico { outline: 1px dashed var(--line); outline-offset: 1px; }
  .rc__play.is-unavailable .rc__ico { outline: 1px dashed var(--state-stale); outline-offset: 1px; color: var(--state-stale); }

  /* pending: the provisional dashed outline, not interactive */
  .rc--pending { color: var(--ink-3); outline: 1px dashed var(--line-faint); outline-offset: -1px; }
  /* unverified: struck through, dotted stale outline, no play */
  .rc--unverified { color: var(--ink-3); text-decoration: line-through 1px var(--ink-3); outline: 1px dotted var(--state-stale); outline-offset: -1px; cursor: default; gap: 8px; }
  .rc--unverified .rc__label { font: 500 var(--fs-11)/inherit var(--font-label); letter-spacing: 0.06em; text-transform: uppercase; }
  .rc--ok { animation: rc-fill var(--t-micro) var(--ease-instrument); }
  @keyframes rc-fill { from { opacity: 0; } }
  @media (prefers-reduced-motion: reduce) { .rc--ok { animation: none; } }
</style>

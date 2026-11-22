<script lang="ts">
  /**
   * When each topic was discussed inside the window (direction 3.3). It shows topic spans only and does not label the
   * gaps between them: a gap is not proof of silence. With no topics only the axis and its labels draw.
   */
  import type { DigestTopic } from "$lib/api/ai";
  import { clockHM } from "./format";

  interface Props {
    since: string;
    until: string;
    windowHours: number;
    topics: DigestTopic[];
    /** the topic under the pointer or focus, 0-based */
    active?: number | null;
  }
  let { since, until, windowHours, topics, active = null }: Props = $props();

  const MAX_LANES = 8;
  const LANE_TOP = 24;
  const LANE_STEP = 5;

  let width = $state(0);
  const start = $derived(new Date(since).getTime());
  const end = $derived(new Date(until).getTime());
  const lanes = $derived(topics.slice(0, MAX_LANES));
  const height = $derived(LANE_TOP + 4 + LANE_STEP * Math.max(lanes.length, 1));

  const x = (ms: number): number => (end > start ? Math.min(1, Math.max(0, (ms - start) / (end - start))) * width : 0);

  /** a tick every quarter hour (1 H) or half hour (3 H), on the clock */
  const ticks = $derived.by((): number[] => {
    const step = (windowHours >= 3 ? 30 : 15) * 60_000;
    const list: number[] = [];
    for (let t = Math.ceil(start / step) * step; t <= end; t += step) list.push(t);
    return list;
  });

  const bars = $derived(
    lanes.map((topic, i) => {
      const from = x(new Date(topic.first_at).getTime());
      const to = x(new Date(topic.last_at).getTime());
      return { i, left: from, w: Math.max(2, to - from), y: LANE_TOP + LANE_STEP * i };
    }),
  );

  const label = $derived(
    lanes.length
      ? `When topics were discussed: ${lanes.map((t, i) => `${String(i + 1).padStart(2, "0")} ${clockHM(t.first_at)} to ${clockHM(t.last_at)}`).join(", ")}`
      : "No topics in this window",
  );
</script>

<div class="sr" bind:clientWidth={width}>
  {#if width > 0}
    <svg {width} {height} viewBox="0 0 {width} {height}" role="img" aria-label={label}>
      <path d="M0 0.5H{width}" class="sr__axis" />
      {#each ticks as tick (tick)}<path d="M{Math.round(x(tick)) + 0.5} 0V4" class="sr__axis" />{/each}
      <text x="0" y="17" text-anchor="start" class="sr__t">{clockHM(since)}</text>
      <text x={width / 2} y="17" text-anchor="middle" class="sr__t">{clockHM((start + end) / 2)}</text>
      <text x={width} y="17" text-anchor="end" class="sr__t">{clockHM(until)}</text>
      {#each bars as bar (bar.i)}
        <rect x={bar.left} y={bar.y} width={bar.w} height="2" class="sr__bar" class:is-on={active === bar.i} class:is-dim={active !== null && active !== bar.i} />
      {/each}
    </svg>
  {/if}
</div>

<style>
  .sr { width: 100%; margin: 16px 0; min-height: 28px; }
  .sr svg { display: block; overflow: visible; }
  .sr__axis { stroke: var(--line-faint); stroke-width: 1; fill: none; }
  .sr__t { font: 400 var(--fs-11) var(--font-data); fill: var(--ink-3); }
  .sr__bar { fill: var(--ink-2); transition: fill var(--t-micro) var(--ease-instrument); }
  .sr__bar.is-on { fill: var(--state-select); }
  .sr__bar.is-dim { fill: var(--ink-3); }
</style>

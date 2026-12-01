<script lang="ts">
  /** The DIGEST tab: a window switch, the headline, topics with their recordings, stats and traffic (direction 3). */
  import type { DigestTopic } from "$lib/api/ai";
  import Button from "$lib/components/Button.svelte";
  import { ai } from "$lib/stores/ai.svelte";
  import Band from "./Band.svelte";
  import Block from "./Block.svelte";
  import Count from "./Count.svelte";
  import AnswerText from "./AnswerText.svelte";
  import RecordingChip from "./RecordingChip.svelte";
  import SpanRuler from "./SpanRuler.svelte";
  import Ticker from "./Ticker.svelte";
  import { agoText, airtime, clockHM, clockHMS, count, frequencyHref, span } from "./format";

  const WINDOWS = [1, 3] as const;
  const TOPIC_CHIPS = 6;
  const TRAFFIC_ROWS = 8;

  const slot = $derived(ai.digests[ai.window]);
  const digest = $derived(slot.digest);
  const off = $derived(ai.digestOffSentence);
  const offTitle = $derived(ai.status?.reason === "budget_exhausted" || ai.status?.digest_reason === "budget_exhausted" ? "LIMIT REACHED" : "AI OFF");
  const age = $derived(ai.ageSeconds(ai.window));
  const stale = $derived(!!digest && !digest.fresh);
  const windowWord = $derived(ai.window === 1 ? "hour" : "3 hours");

  let activeTopic = $state<number | null>(null);
  let allChips = $state<number[]>([]);
  let allTraffic = $state(false);

  /** a digest that arrives while this tab is on screen builds on; the first one just appears */
  let seenId = $state<number | null>(null);
  let buildOn = $state(false);
  $effect(() => {
    const id = digest?.id ?? null;
    buildOn = seenId !== null && id !== null && id !== seenId;
    if (id !== null) seenId = id;
  });

  const labels = $derived(new Map((digest?.stats.by_frequency ?? []).map((f) => [f.freq, f.label])));
  const labelOf = (freq: string): string => labels.get(freq) ?? freq.toUpperCase();
  const confidenceLevel = { low: 1, medium: 2, high: 3 } as const;
  const confidenceWord = { low: "LOW", medium: "MED", high: "HIGH" } as const;

  const traffic = $derived(digest?.stats.by_frequency ?? []);
  const maxAirtime = $derived(Math.max(1, ...traffic.map((f) => f.airtime_s)));
  const shownTraffic = $derived(allTraffic ? traffic : traffic.slice(0, TRAFFIC_ROWS));

  function chips(topic: DigestTopic, index: number): DigestTopic["recordings"] {
    const list = topic.recordings ?? [];
    return allChips.includes(index) ? list : list.slice(0, TOPIC_CHIPS);
  }

  function windowKeys(event: KeyboardEvent): void {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = WINDOWS[(WINDOWS.indexOf(ai.window) + step + WINDOWS.length) % WINDOWS.length];
    ai.selectWindow(next);
    queueMicrotask(() => document.getElementById(`ai-window-${next}`)?.focus());
  }

  function followFreq(event: MouseEvent, freq: string): void {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    ai.follow(frequencyHref(freq));
  }
</script>

{#if digest || !off}
  <div class="ai-toolbar dg-bar" class:is-sweeping={slot.generating}>
    <div class="dg-win" role="radiogroup" aria-label="Digest window" tabindex="-1" onkeydown={windowKeys}>
      {#each WINDOWS as w (w)}
        <button
          id="ai-window-{w}"
          class="chip dg-chip"
          data-chip="filter"
          type="button"
          role="radio"
          aria-checked={ai.window === w}
          tabindex={ai.window === w ? 0 : -1}
          onclick={() => ai.selectWindow(w)}>{w}H</button
        >
      {/each}
    </div>
    {#if digest}<span class="dg-span">{span(digest.since, digest.until)}</span>{/if}
    <span
      class="dg-age"
      class:is-stale={stale && !slot.generating}
      title={digest ? `GENERATED ${clockHMS(digest.generated_at)} · ${digest.model}` : undefined}
    >
      {#if slot.generating}GENERATING <Ticker />
      {:else if slot.upToDate}<b class="dg-ok">UP TO DATE</b>
      {:else if age !== null}{agoText(age)}{#if stale}<span class="dg-stale">STALE</span>{/if}
      {/if}
    </span>
    {#if !off}
      <Button sm disabled={slot.generating || (!slot.checked && !digest)} onclick={() => void ai.refreshDigest()}>REFRESH</Button>
    {/if}
  </div>
{/if}

<div class="ai-body" role="tabpanel" aria-labelledby="ai-tab-digest" id="ai-tabpanel-digest">
  {#if !digest}
    {#if !slot.checked}
      <div class="t-micro dg-reading" role="status"><Ticker /> <span>READING DIGEST</span></div>
    {:else if slot.failed}
      <Block fault title="DIGEST UNAVAILABLE" sentence="The AI service did not answer. Try REFRESH in a minute." />
    {:else if off}
      <Block title={offTitle} sentence={ai.digestOffShort} />
    {:else}
      <Block title="GENERATING DIGEST" sentence="Reading the last {windowWord} of transcripts. This can take up to a minute." />
    {/if}
  {:else}
    {#if slot.failed}
      <Band notice={{ tone: "fault", text: `Could not refresh the digest. Showing the one from ${clockHM(digest.generated_at)}.` }} />
    {:else if off}
      <Band notice={{ tone: "calm", text: `${off} Showing the last digest, from ${clockHM(digest.generated_at)}.` }} />
    {/if}

    <div class="dg" class:is-build={buildOn}>
        <h2 class="dg-head" class:is-quiet={digest.state === "quiet"}>{digest.headline}</h2>
        <p class="dg-stats">
          <span><Count value={digest.stats.transmissions} /> <i>TX</i></span>
          <span><Count value={digest.stats.used} /> <i>USED</i></span>
          <span><Count value={digest.stats.noise} /> <i>NOISE DROPPED</i></span>
          <span><Count value={digest.stats.omitted} /> <i title="Oldest transmissions left out to fit the model's input">OMITTED</i></span>
          {#if digest.stats.pending > 0}<span><Count value={digest.stats.pending} /> <i>PENDING</i></span>{/if}
        </p>
        {#if digest.quality_note}<p class="dg-note">{digest.quality_note}</p>{/if}

        <SpanRuler since={digest.since} until={digest.until} windowHours={digest.window_hours} topics={digest.topics} active={activeTopic} />

        {#if digest.state === "quiet"}
          <p class="dg-quiet">Fewer than 3 usable transmissions in this window, so there is nothing to summarise.</p>
        {/if}

        {#if digest.topics.length}
          {#key digest.id}
          <ol class="dg-topics">
            {#each digest.topics as topic, i (i)}
              <li
                class="dg-topic"
                style="--i: {Math.min(i, 5)}"
                onmouseenter={() => (activeTopic = i)}
                onmouseleave={() => (activeTopic = null)}
                onfocusin={() => (activeTopic = i)}
                onfocusout={() => (activeTopic = null)}
              >
                <span class="dg-ix">{String(i + 1).padStart(2, "0")}</span>
                <div class="dg-main">
                  <h3 class="dg-title">{topic.title}</h3>
                  <div class="dg-meta">
                    <span class="dg-freqs">
                      {#each topic.frequency_ids as freq, n (freq)}{#if n > 0}<span class="dg-dot">&middot;</span>{/if}<a
                          class="dg-freq"
                          href={frequencyHref(freq)}
                          onclick={(e) => followFreq(e, freq)}>{labelOf(freq)}</a
                        >{/each}
                    </span>
                    <span class="dg-time">{span(topic.first_at, topic.last_at)}</span>
                    <span class="dg-conf" role="img" aria-label="Confidence {topic.confidence}">
                      {#each [1, 2, 3] as level (level)}<i class:is-on={level <= confidenceLevel[topic.confidence]}></i>{/each}
                      <b>{confidenceWord[topic.confidence]}</b>
                    </span>
                  </div>
                  <div class="dg-summary">
                    <AnswerText text={topic.summary} citations={(topic.recordings ?? []).map((r) => ({ ...r, verified: true }))} unknown="plain" />
                  </div>
                  {#if topic.recordings?.length}
                    <div class="dg-chips">
                      {#each chips(topic, i) as rec (rec.id)}
                        <RecordingChip id={rec.id} item={rec} size="row" />
                      {/each}
                      {#if topic.recordings.length > TOPIC_CHIPS && !allChips.includes(i)}
                        <button class="dg-more" type="button" onclick={() => (allChips = [...allChips, i])}>+{topic.recordings.length - TOPIC_CHIPS} MORE</button>
                      {/if}
                    </div>
                  {/if}
                </div>
              </li>
            {/each}
          </ol>
          {/key}
        {/if}

        {#if traffic.length}
          <div class="t-micro dg-traffic-head">TRAFFIC &middot; LAST {digest.window_hours} H</div>
          <ul class="dg-traffic">
            {#each shownTraffic as row (row.freq)}
              <li>
                <a class="dg-tl" href={frequencyHref(row.freq)} onclick={(e) => followFreq(e, row.freq)}>{row.label}</a>
                <span class="dg-meter"><i style="width: max(2px, {(row.airtime_s / maxAirtime) * 100}%)"></i></span>
                <span class="dg-tr">{count(row.tx)} TX &middot; {airtime(row.airtime_s)}</span>
              </li>
            {/each}
          </ul>
          {#if traffic.length > TRAFFIC_ROWS && !allTraffic}
            <button class="dg-more" type="button" onclick={() => (allTraffic = true)}>+{traffic.length - TRAFFIC_ROWS} MORE</button>
          {/if}
        {/if}

        <p class="t-micro dg-foot">GENERATED {clockHM(digest.generated_at)} &middot; <span class="dg-model">{digest.model}</span></p>
      </div>
  {/if}
</div>

<style>
  /* the toolbar (shared look with the ASK toolbar, set by the panel) */
  .dg-bar { position: relative; }
  .dg-win { display: flex; gap: 4px; }
  .dg-chip { height: 28px; }
  .dg-chip[aria-checked="true"] { color: var(--ink); }
  .dg-chip[aria-checked="true"]::before { --c: var(--line); }
  .dg-span { font: 400 var(--fs-11)/1 var(--font-data); color: var(--ink-3); white-space: nowrap; }
  .dg-age { margin-left: auto; display: inline-flex; align-items: center; gap: 6px; font: 400 var(--fs-11)/1 var(--font-data); color: var(--ink-2); text-transform: uppercase; white-space: nowrap; }
  .dg-age.is-stale { color: var(--state-stale); }
  .dg-stale { font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); color: var(--state-stale); }
  .dg-ok { font-weight: 400; color: var(--ink); }
  .dg-bar.is-sweeping::after {
    content: ""; position: absolute; left: 0; bottom: -1px; width: 25%; height: 1px; background: var(--line); opacity: 0.6;
    animation: dg-sweep var(--t-ping) linear infinite;
  }
  @keyframes dg-sweep { from { transform: translateX(-100%); } to { transform: translateX(400%); } }
  @media (prefers-reduced-motion: reduce) {
    .dg-bar.is-sweeping::after { animation: none; width: 100%; opacity: 1; background: none; border-top: 1px dashed var(--line-faint); }
  }
  @media (max-width: 899px) {
    .dg-chip { height: 44px; }
    .dg-span { display: none; }
  }

  .dg-reading { display: flex; align-items: center; gap: 8px; color: var(--ink-2); padding-top: 8px; }

  .dg-head { margin: 0 0 8px; font: 500 var(--fs-15)/1.35 var(--font-read); color: var(--ink); }
  .dg-head.is-quiet { color: var(--ink-2); }
  .dg-stats { margin: 0; display: flex; flex-wrap: wrap; gap: 0 8px; font: 400 var(--fs-11)/1.6 var(--font-data); color: var(--ink-2); }
  .dg-stats span + span::before { content: "\00b7"; margin-right: 8px; color: var(--ink-3); }
  .dg-stats i { font: 500 var(--fs-11)/1 var(--font-label); font-style: normal; letter-spacing: var(--track-label); color: var(--ink-3); }
  .dg-note { margin: 6px 0 0; font: 400 var(--fs-12)/1.4 var(--font-read); color: var(--ink-3); }
  .dg-quiet { margin: 0 0 16px; font: 400 var(--fs-12)/1.5 var(--font-read); color: var(--ink-3); }

  .dg-topics { margin: 0; padding: 0; list-style: none; }
  .dg-topic { display: grid; grid-template-columns: 32px minmax(0, 1fr); padding: 16px 0; border-top: 1px solid var(--grid); }
  .dg-topic:last-child { border-bottom: 1px solid var(--grid); }
  .dg-ix { font: 400 var(--fs-11)/1.3 var(--font-data); color: var(--ink-3); padding-top: 2px; }
  .dg-main { min-width: 0; }
  .dg-title { margin: 0; font: 600 var(--fs-13)/1.3 var(--font-read); color: var(--ink); }
  .dg-meta { margin-top: 6px; display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; }
  .dg-freqs { font: 500 var(--fs-11)/1.4 var(--font-label); letter-spacing: var(--track-label); text-transform: uppercase; color: var(--ink-3); }
  .dg-freq, .dg-tl { color: var(--ink-2); text-decoration: underline; text-decoration-color: var(--line-faint); text-underline-offset: 3px; }
  .dg-freq:hover, .dg-tl:hover { color: var(--ink); }
  .dg-dot { margin: 0 6px; }
  .dg-time { font: 400 var(--fs-11)/1.4 var(--font-data); color: var(--ink-2); }
  .dg-conf { display: inline-flex; align-items: center; gap: 2px; }
  .dg-conf i { width: 6px; height: 6px; box-shadow: inset 0 0 0 1px var(--line-faint); }
  .dg-conf i.is-on { background: var(--ink-2); box-shadow: none; }
  .dg-conf b { margin-left: 4px; font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); color: var(--ink-3); }
  .dg-summary { margin-top: 8px; }
  .dg-summary :global(.an) { font: 400 var(--fs-12)/1.5 var(--font-read); }
  .dg-summary :global(.an__p) { margin-bottom: 6px; }
  .dg-chips { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .dg-more { padding: 0; border: 0; background: none; cursor: pointer; font: 500 var(--fs-11)/24px var(--font-label); letter-spacing: var(--track-label); color: var(--ink-2); }
  .dg-more:hover { color: var(--ink); }

  .dg-traffic-head { margin-top: 24px; }
  .dg-traffic { margin: 8px 0 0; padding: 0; list-style: none; }
  .dg-traffic li { display: grid; grid-template-columns: 120px minmax(0, 1fr) 128px; gap: 12px; align-items: center; height: 24px; }
  .dg-tl { font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); text-transform: uppercase; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-decoration: none; }
  .dg-meter { display: block; height: 8px; box-shadow: inset 0 0 0 1px var(--line-faint); }
  .dg-meter i { display: block; height: 100%; background: rgb(156 201 214 / 0.08); }
  .dg-tr { font: 400 var(--fs-11)/1 var(--font-data); color: var(--ink-3); text-align: right; white-space: nowrap; }
  .dg-foot { margin: 20px 0 0; }
  .dg-model { font-family: var(--font-data); text-transform: none; letter-spacing: 0; }

  @media (max-width: 899px) {
    .dg-traffic li { grid-template-columns: 96px minmax(0, 1fr) 116px; gap: 8px; }
  }

  /* a new digest builds on (8.4); the first one and reduced motion are instant */
  .dg.is-build .dg-topic { animation: dg-rise var(--t-commit) var(--ease-instrument) both; animation-delay: calc(var(--i) * 60ms); }
  @keyframes dg-rise { from { opacity: 0; transform: translateY(4px); } }
  @media (prefers-reduced-motion: reduce) { .dg.is-build .dg-topic { animation: none; } }
</style>

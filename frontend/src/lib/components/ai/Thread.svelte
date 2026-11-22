<script lang="ts">
  /** The conversation as a log: one line per turn, no bubbles and no avatars (direction 4.2). */
  import { session } from "$lib/stores/session.svelte";
  import { ai, type Message } from "$lib/stores/ai.svelte";
  import AnswerText from "./AnswerText.svelte";
  import Band from "./Band.svelte";
  import { clockHM, money } from "./format";
  import Ticker from "./Ticker.svelte";

  const foot = (m: Message): string[] => {
    const parts: string[] = [];
    const sources = (m.citations ?? []).filter((c) => c.verified).length;
    if (sources) parts.push(`${sources} SOURCES`);
    if (session.isAdmin && m.costUsd !== null) parts.push(money(m.costUsd));
    return parts;
  };
</script>

<ol class="th" aria-label="Conversation">
  {#each ai.messages as m (m.key)}
    {#if m.role === "user"}
      {#if m.restarted}
        <li class="th-restart"><Band notice={{ tone: "calm", text: "Started a new conversation: the AI model or its instructions changed since the last one." }} /></li>
      {/if}
      <li class="th-turn">
        <div class="th-head t-micro">
          <span>YOU</span><span class="th-time">{clockHM(m.time)}</span>{#if m.notSaved}<span class="th-tag">NOT SAVED</span>{/if}
        </div>
        <p class="th-user">{m.text}</p>
      </li>
    {:else}
      <li class="th-turn" aria-busy={m.phase === "streaming"}>
        {#if m.text || m.phase === "streaming" || m.phase === "done"}
          <div class="th-head t-micro"><span>AI</span><span class="th-time">{clockHM(m.time)}</span></div>
        {/if}
        <div class="th-answer" class:is-dim={m.phase === "failed" || m.phase === "stopped"}>
          <AnswerText text={m.text} streaming={m.phase === "streaming"} caret={m.label === null} citations={m.citations} />
        </div>
        {#if m.phase === "streaming" && m.label}
          {#key m.label}<div class="th-status"><Ticker /><span>{m.label}</span></div>{/key}
        {/if}
        {#if m.phase === "done"}
          {@const parts = foot(m)}
          {#if parts.length || m.stopReason === "max_steps" || m.stopReason === "max_cost"}
            <div class="t-micro th-foot">
              {parts.join(" · ")}
              {#if m.stopReason === "max_steps"}<span class="th-stop">STOPPED AT THE 8-STEP LIMIT: THE ANSWER MAY BE INCOMPLETE</span>{/if}
              {#if m.stopReason === "max_cost"}<span class="th-stop">STOPPED AT THE $0.50 LIMIT FOR ONE QUESTION</span>{/if}
            </div>
          {/if}
        {:else if m.phase === "stopped"}
          <div class="t-micro th-foot">STOPPED &middot; NOT SAVED</div>
        {:else if m.phase === "failed" && m.notice}
          <div class="th-notice"><Band notice={m.notice} /></div>
        {/if}
      </li>
    {/if}
  {/each}
</ol>

<style>
  .th { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 20px; }
  .th-head { display: flex; gap: 8px; align-items: center; height: 20px; }
  .th-time { font: 400 var(--fs-11)/1 var(--font-data); letter-spacing: 0; color: var(--ink-3); }
  .th-tag { font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); color: var(--ink-3); }
  .th-user { margin: 4px 0 0; padding-left: 12px; box-shadow: inset 1px 0 0 var(--line-faint); font: 400 var(--fs-13)/1.5 var(--font-read); color: var(--ink-2); white-space: pre-wrap; overflow-wrap: anywhere; }
  .th-answer { margin-top: 4px; }
  .th-answer.is-dim :global(.an) { color: var(--ink-3); }
  .th-status { margin-top: 8px; height: 20px; display: flex; align-items: center; gap: 8px; font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); color: var(--ink-2); animation: th-in var(--t-micro) var(--ease-instrument); }
  @keyframes th-in { from { opacity: 0; } }
  .th-foot { margin-top: 8px; display: flex; flex-wrap: wrap; gap: 4px 8px; }
  .th-stop { color: var(--ink-2); }
  .th-notice { margin-top: 8px; }
  .th-restart :global(.bd) { margin-bottom: 0; }
  @media (prefers-reduced-motion: reduce) { .th-status { animation: none; } }
</style>

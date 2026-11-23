<script lang="ts">
  /** A state that replaces a tab's body: a title, one sentence and an optional action row (direction 3.7). Never red. */
  import type { Snippet } from "svelte";

  interface Props {
    title: string;
    sentence?: string;
    /** a failure: announced as an alert, still never red */
    fault?: boolean;
    children?: Snippet;
  }
  let { title, sentence, fault = false, children }: Props = $props();
</script>

<div class="ab" role={fault ? "alert" : "status"}>
  <div class="ab__title t-panel">{title}</div>
  {#if sentence}<p class="ab__text">{sentence}</p>{/if}
  {#if children}<div class="ab__actions">{@render children()}</div>{/if}
</div>

<style>
  .ab { padding-top: 24px; }
  .ab__title { color: var(--ink-2); }
  .ab__text { margin: 8px 0 0; max-width: 40ch; font: 400 var(--fs-12)/1.5 var(--font-read); color: var(--ink-3); }
  .ab__actions { margin-top: 16px; display: flex; gap: 8px; flex-wrap: wrap; }
</style>

<script lang="ts">
  /** A sentence over content, with a rule down its left edge: calm (`line-faint`) or a fault you can retry (direction 3.7). */
  import type { Snippet } from "svelte";
  import type { Notice } from "./sentences";

  interface Props {
    notice: Pick<Notice, "tone" | "text">;
    children?: Snippet;
  }
  let { notice, children }: Props = $props();
</script>

<div class="bd" class:is-fault={notice.tone === "fault"} role={notice.tone === "fault" ? "alert" : "status"}>
  <p class="bd__text">{notice.text}</p>
  {#if children}<div class="bd__actions">{@render children()}</div>{/if}
</div>

<style>
  .bd { margin-bottom: 16px; padding: 8px 0 8px 12px; box-shadow: inset 2px 0 0 var(--line-faint); }
  .bd.is-fault { box-shadow: inset 2px 0 0 var(--state-fault); }
  .bd__text { margin: 0; font: 400 var(--fs-12)/1.45 var(--font-read); color: var(--ink-2); }
  .bd.is-fault .bd__text { color: var(--ink); }
  .bd__actions { margin-top: 8px; display: flex; gap: 8px; }
</style>

<script lang="ts">
  /** A number that counts from its old value to a new one in twelve steps, so a new digest does not jump (direction 8.4). */
  import { untrack } from "svelte";
  import { count } from "./format";

  let { value }: { value: number } = $props();

  const STEPS = 12;
  const TOTAL_MS = 600;
  let shown = $state(untrack(() => value));

  $effect(() => {
    const target = value;
    const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
    const from = untrack(() => shown);
    if (reduced || from === target) {
      shown = target;
      return;
    }
    let step = 0;
    const timer = setInterval(() => {
      step += 1;
      shown = step >= STEPS ? target : Math.round(from + ((target - from) * step) / STEPS);
      if (step >= STEPS) clearInterval(timer);
    }, TOTAL_MS / STEPS);
    return () => clearInterval(timer);
  });
</script>

<span class="n">{count(shown)}</span>

<style>
  .n { font-variant-numeric: tabular-nums; }
</style>

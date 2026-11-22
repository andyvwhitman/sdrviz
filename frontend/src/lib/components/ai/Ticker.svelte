<script lang="ts">
  /** Work in progress: three small squares, one lit, stepping left to right (direction 8.2). Never idle motion. */
</script>

<span class="tk" aria-hidden="true"><i></i><i></i><i></i></span>

<style>
  .tk { display: inline-flex; gap: 2px; flex: none; }
  .tk i { width: 3px; height: 3px; background: var(--line-faint); animation: tk-step calc(var(--t-tick) * 3) steps(1, end) infinite; }
  .tk i:nth-child(2) { animation-delay: var(--t-tick); }
  .tk i:nth-child(3) { animation-delay: calc(var(--t-tick) * 2); }
  @keyframes tk-step {
    0% { background: var(--ink); }
    33.34%, 100% { background: var(--line-faint); }
  }
  @media (prefers-reduced-motion: reduce) {
    .tk i { animation: none; background: var(--ink-2); }
  }
</style>

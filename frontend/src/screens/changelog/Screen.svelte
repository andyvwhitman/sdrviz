<script lang="ts">
  /**
   * /changelog: every update from docs/CHANGELOG.md, newest first, in one column at the Docs reading width
   * (docs/sprint-8/additions.md, A13). The newest entry builds on; the rest are still.
   */
  import source from "../../../../docs/CHANGELOG.md?raw";
  import { parseChangelog } from "./changelog";
  import "./changelog.css";

  const entries = parseChangelog(source);
</script>

<div class="cl">
  <h1 class="cl__title">CHANGELOG</h1>
  {#each entries as entry, i (entry.title)}
    <article class="cl__entry" class:is-new={i === 0} aria-labelledby={`cl-${i}`}>
      <header class="cl__head" style="--n: 0">
        <h2 id={`cl-${i}`}>{entry.title}</h2>
        <time datetime={entry.date}>{entry.date}</time>
      </header>
      <p class="cl__summary" style="--n: 1">{entry.summary}</p>
      <ul class="cl__bullets" style="--n: 2">
        {#each entry.bullets as bullet (bullet)}<li>{bullet}</li>{/each}
      </ul>
    </article>
  {/each}
</div>

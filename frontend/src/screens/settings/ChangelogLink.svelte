<script lang="ts">
  /** The foot of the Settings right column (sprint 8, A14): the latest update, and the way to every update. */
  import Glyph from "$lib/components/Glyph.svelte";
  import { followLink } from "$lib/router.svelte";
  import source from "../../../../docs/CHANGELOG.md?raw";
  import { parseChangelog } from "../changelog/changelog";

  const latest = parseChangelog(source)[0];
</script>

<a class="st-changelog" href="/changelog" onclick={followLink}>
  <span class="st-changelog__k">CHANGELOG</span>
  {#if latest}<span class="st-changelog__v">{latest.title.toUpperCase()} · {latest.date}</span>{/if}
  <span class="grow"></span>
  <Glyph name="chevron-right" size={12} />
</a>

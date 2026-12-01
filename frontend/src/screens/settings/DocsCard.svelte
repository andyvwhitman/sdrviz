<script lang="ts">
  /** A card that opens the API documentation (Sprint 6 direction G.6): one row, API on the left, the link on the right. */
  import Glyph from "$lib/components/Glyph.svelte";
  import { followLink } from "$lib/router.svelte";
</script>

<section class="st-card br" aria-label="API">
  <header class="st-card__head">
    <span class="t-panel">API</span>
    <span class="grow"></span>
    <a class="btn btn--sm" href="/docs" onclick={followLink}>API DOCS<Glyph name="chevron-right" size={12} /></a>
  </header>
</section>

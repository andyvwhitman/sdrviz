<script lang="ts">
  /** Title block, in the footer: the SIM tag when simulation is on and the OSM credit on the map. Nothing otherwise. */
  import SimTag from "./SimTag.svelte";

  interface Props {
    sim?: boolean;
    osm?: boolean;
  }
  let { sim = false, osm = false }: Props = $props();
</script>

{#if sim || osm}
  <div class="title-block">
    {#if sim}<div><SimTag /></div>{/if}
    {#if osm}<div><a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a></div>{/if}
  </div>
{/if}

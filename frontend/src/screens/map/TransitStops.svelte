<svelte:options namespace="svg" />
<script lang="ts">
  /**
   * Stops from the transit API (GET /transit/stops), as laid out by `layoutStops`: a diamond for an intercity station,
   * a circle for a commuter stop, both larger the further out the map is. The mark and the name open the stop's board.
   */
  import { bracketOffset, hitRadius, markHalf, type PlacedStop } from "./lib/marks";
  import SelectBracket from "./SelectBracket.svelte";

  interface Props {
    placed: PlacedStop[];
    /** map zoom */
    k: number;
    phone: boolean;
    selectedId: string | null;
    onselect: (stopId: string) => void;
  }
  let { placed, k, phone, selectedId, onselect }: Props = $props();

  const f1 = (v: number): string => v.toFixed(1);
  const kindOf = (kind: string): "intercity" | "stop" => (kind === "intercity" ? "intercity" : "stop");
</script>

<g class="mp-tx-stops">
  {#each placed as { s, at, name } (s.id)}
    {@const kind = kindOf(s.kind)}
    <g class="mp-hit" role="button" tabindex="-1" aria-label={s.name} onclick={(e) => (e.stopPropagation(), onselect(s.id))} onkeydown={(e) => e.key === "Enter" && onselect(s.id)}>
      <circle class="mp-stop-hit" cx={f1(at[0])} cy={f1(at[1])} r={hitRadius(kind, k, phone)} />
      <g transform="translate({f1(at[0])} {f1(at[1])})">
        {#if kind === "intercity"}
          <path class="mp-mark" style:transform="scale({markHalf(kind, k)})" d="M0 -1L1 0L0 1L-1 0Z" />
        {:else}
          <circle class="mp-mark" style:transform="scale({markHalf(kind, k)})" r="1" />
        {/if}
      </g>
      {#if s.id === selectedId}<SelectBracket x={at[0]} y={at[1]} o={bracketOffset(kind, k)} a={10} />{/if}
      {#if name}
        <rect class="mp-stop-hit" x={f1(name.box.x0 - 2)} y={f1(name.box.y0 - 2)} width={f1(name.box.x1 - name.box.x0 + 4)} height={f1(name.box.y1 - name.box.y0 + 4)} />
        <text class="mp-stn" x={f1(name.x)} y={f1(name.y)}>{name.text}</text>
      {/if}
    </g>
  {/each}
</g>

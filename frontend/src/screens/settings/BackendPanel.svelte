<script lang="ts">
  /** Backend statistics: version, process, disk and the radio receiver (only when a local receiver is in use). */
  import Chip from "$lib/components/Chip.svelte";
  import KeyValue from "$lib/components/KeyValue.svelte";
  import * as fmt from "$lib/hud/fmt";
  import type { ChipKind } from "$lib/hud/chips";
  import { bytes, uptime } from "./format";
  import type { BackendStats, RadioStatus } from "./types";

  interface Props {
    stats: BackendStats | null;
    radio: RadioStatus | null;
    /** the stats request failed */
    failed: boolean;
  }
  let { stats, radio, failed }: Props = $props();

  const RADIO_CHIP: Record<string, ChipKind> = { connected: "nominal", streaming: "nominal", starting: "armed", reconnecting: "degraded", disabled: "offline", off: "offline" };

  const openChannels = $derived(Object.values(radio?.channels ?? {}).filter((c) => c.open).length);
  const channelCount = $derived(Object.keys(radio?.channels ?? {}).length);
  const diskUsed = $derived(stats ? 1 - stats.disk.free_bytes / stats.disk.total_bytes : 0);
</script>

<section class="st-backend br" aria-label="Backend">
  <header class="st-card__head"><span class="t-panel">BACKEND</span></header>
  {#if failed && !stats}<p class="st-card__error" role="alert">Backend statistics unavailable.</p>{/if}

  {#if stats}
    <h4 class="st-h">BUILD</h4>
    <div class="st-kv">
      <KeyValue label="VERSION" value={`${stats.build.version}${stats.build.commit ? ` · ${stats.build.commit}` : ""}`} />
      <KeyValue label="UPTIME" value={uptime(stats.uptime_s)} />
      {#if stats.sim.enabled}<KeyValue label="SIMULATION" value={`ON · ${stats.sim.speed}X`} />{/if}
    </div>

    <h4 class="st-h">PROCESS</h4>
    <div class="st-kv">
      <KeyValue label="CPU" value={`${stats.cpu.process_pct.toFixed(1)}%`} />
      <KeyValue label="MEMORY" value={bytes(stats.memory.rss_bytes)} />
      <KeyValue label="LIVE CLIENTS" value={String(stats.websocket.clients)} />
    </div>

    <h4 class="st-h">DISK <span class="t-micro">{bytes(stats.disk.free_bytes)} FREE OF {bytes(stats.disk.total_bytes)} · {Math.round(diskUsed * 100)}% USED</span></h4>
    <div class="st-kv">
      <KeyValue label="DATA DIRECTORY" value={bytes(stats.disk.data_bytes)} />
      <KeyValue label="AUDIO" value={bytes(stats.disk.audio_bytes)} />
      <KeyValue label="DATABASE" value={bytes(stats.disk.db_bytes)} />
    </div>
  {/if}

  {#if radio && radio.state !== "off"}
    <h4 class="st-h">RADIO RECEIVER</h4>
    <div class="st-kv">
      <KeyValue label="STATE"><Chip text={(radio.state ?? "unknown").toUpperCase()} kind={RADIO_CHIP[radio.state ?? ""] ?? "degraded"} /></KeyValue>
      <KeyValue label="HOST" value={radio.host?.startsWith(":") ? fmt.BLANK : (radio.host ?? fmt.BLANK)} />
      <KeyValue label="THROUGHPUT" value={radio.throughput == null ? fmt.BLANK : `${Math.round(radio.throughput * 100)}%`} />
      <KeyValue label="CHANNELS OPEN" value={channelCount ? `${openChannels} / ${channelCount}` : fmt.BLANK} />
    </div>
    {#if radio.error}<p class="st-card__error">{radio.error}</p>{/if}
  {/if}
</section>

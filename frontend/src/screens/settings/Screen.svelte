<script lang="ts">
  /**
   * /settings: global settings. Left, the nodes. Right, the backend's own statistics.
   */
  import { onMount } from "svelte";
  import { api } from "$lib/api/client";
  import AiAccessCard from "./AiAccessCard.svelte";
  import BackendPanel from "./BackendPanel.svelte";
  import ChangelogLink from "./ChangelogLink.svelte";
  import DocsCard from "./DocsCard.svelte";
  import NodesSection from "./NodesSection.svelte";
  import type { BackendStats, RadioStatus } from "./types";
  import "./settings.css";

  const POLL_MS = 5000;

  let stats = $state.raw<BackendStats | null>(null);
  let statsFailed = $state(false);
  let radio = $state.raw<RadioStatus | null>(null);

  async function load(): Promise<void> {
    const [backend, receiver] = await Promise.allSettled([api.backend(), api.radio.status()]);
    statsFailed = backend.status === "rejected";
    if (backend.status === "fulfilled") stats = backend.value;
    if (receiver.status === "fulfilled") radio = receiver.value as RadioStatus;
  }

  onMount(() => {
    load();
    const poll = setInterval(load, POLL_MS);
    return () => clearInterval(poll);
  });

</script>

<div class="st">
  <section class="st-col st-col--nodes" aria-label="Nodes">
    <div class="st-list">
      <NodesSection />
    </div>
  </section>

  <section class="st-col st-col--backend">
    <DocsCard />
    <AiAccessCard />
    <BackendPanel {stats} {radio} failed={statsFailed} />
    <ChangelogLink />
  </section>
</div>

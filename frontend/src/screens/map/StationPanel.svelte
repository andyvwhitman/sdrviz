<script lang="ts">
  import { viewport } from "$lib/stores/viewport.svelte";
  /**
   * A station in the side panel: what left in the last hour and what leaves or arrives in the next four
   * (GET /transit/stations/{id}), scheduled against realtime. A station group is one board merged across agencies,
   * with a chip per agency to filter it. Maximized, it has room for both the scheduled and the expected time.
   */
  import { untrack } from "svelte";
  import { cleanName } from "$lib/displayName";
  import { api } from "$lib/api/client";
  import Chip from "$lib/components/Chip.svelte";
  import Glyph from "$lib/components/Glyph.svelte";
  import { BLANK } from "$lib/hud/fmt";
  import type { BoardRow, Direction, PassRow, Stop, StationBoard } from "$lib/types/transit";
  import Panel, { type PanelControls } from "./Panel.svelte";
  import Delay from "./Delay.svelte";
  import { type BoardTab, directionsOf, endpoint, headsWay, PASS_LABEL, passTime, rowsFor, stateWord, timeCell, trackCell } from "./lib/boardView";
  import { hhmm, timeTag, trainTag } from "./lib/transitView";

  interface Props extends PanelControls {
    stopId: string;
    /** the stop's name while the board loads */
    name?: string;
    /** a train row was clicked (its trip id) */
    ontrip: (tripId: string) => void;
    /** a route chip was clicked */
    onroute: (routeId: string) => void;
    /** the board arrived for a stop id: where the station is, to keep it in view */
    onlocate?: (stop: Stop) => void;
    /** the board named the id to address the station by (`canonical_id`), for the id that was asked for */
    oncanonical?: (asked: string, canonical: string) => void;
  }
  let { stopId, name = "", ontrip, onroute, onlocate, oncanonical, ...controls }: Props = $props();

  const REFRESH_MS = 30_000;
  const BACK_MIN = 60;
  const AHEAD_MIN = 240;

  let board = $state.raw<StationBoard | null>(null);
  let failed = $state(false);
  let tab = $state<BoardTab>("departures");
  let agency = $state<string | null>(null);
  let direction = $state<Direction | null>(null);
  /** the routes are a disclosure, closed until asked for: the board is what a station is opened for */
  let routesOpen = $state(false);

  $effect(() => {
    const id = stopId;
    // the URL was just rewritten to this board's canonical id: keep the board on screen and refresh it quietly
    const same = untrack(() => board?.canonical_id === id);
    if (!same) [board, failed, agency, direction, routesOpen] = [null, false, null, null, false];
    let alive = true;
    let located = same;
    const load = async (): Promise<void> => {
      try {
        const next = await api.transit.station(id, { back: BACK_MIN, ahead: AHEAD_MIN, passing: 1 });
        if (!alive) return;
        [board, failed] = [next, false];
        if (next.canonical_id) oncanonical?.(id, next.canonical_id);
        if (!located) [located] = [true, onlocate?.(next.stop)];
      } catch {
        if (alive) failed = true;
      }
    };
    void load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  });

  const agencies = $derived(board ? [...new Set([...board.departures, ...board.arrivals, ...(board.passing ?? [])].map((r) => r.agency))].sort() : []);
  /** every name on the board, so a " STATION" is only dropped where the rest stay distinct */
  const names = $derived(rowsFor(board, tab).map((r) => endpoint(r, tab)));
  const directions = $derived(directionsOf(board));
  const rows = $derived(rowsFor(board, tab).filter((r) => (!agency || r.agency === agency) && headsWay(r, direction)));
  const passed = $derived(rows.filter((r) => r.state === "passed"));
  const ahead = $derived(rows.filter((r) => r.state !== "passed"));
  const timeTitle = (r: BoardRow | PassRow): string =>
    [r.route_name, `${tab === "passing" ? "APPROX. " : ""}SCHEDULED ${hhmm(r.scheduled)}`, r.estimated ? `EXPECTED ${hhmm(r.estimated)}` : "NO REALTIME"].filter(Boolean).join(" · ");
  const isPass = (r: BoardRow | PassRow): r is PassRow => "approx" in r;
  const compass: Record<Direction, string> = { N: "north", E: "east", S: "south", W: "west" };

  /** scroll to the first upcoming row */
  let listEl = $state<HTMLElement>();
  $effect(() => {
    const el = listEl;
    void board;
    void tab;
    void agency;
    void direction;
    if (!el) return;
    const mark = el.querySelector<HTMLElement>(".sw-now");
    el.scrollTop = mark ? Math.max(0, mark.offsetTop - el.offsetTop - 72) : 0;
  });
</script>

{#snippet line(r: BoardRow | PassRow)}
  {@const word = stateWord(r, tab)}
  {#if isPass(r)}
    <button class="sw-row is-{r.state} is-pass" onclick={() => ontrip(r.trip_id)} title={timeTitle(r)}>
      <span class="sw-t">{passTime(r.scheduled, r.estimated)}</span>
      <span class="sw-v" title={r.direction ? `Heading ${compass[r.direction]}` : undefined}>{r.direction ?? ""}</span>
      <span class="sw-n">{trainTag(r)}</span>
      {#if controls.full}<span class="sw-d sw-r">{r.route_name ?? BLANK}</span>{/if}
      <span class="sw-d" title={endpoint(r, "departures")}>{cleanName(endpoint(r, "departures"), names)}</span>
      <span class="sw-k sw-pass">{PASS_LABEL}<span class="sw-pass-to">&nbsp;· {cleanName(endpoint(r, "departures"), names)}</span></span>
      <span class="sw-k sw-g">{word}</span>
    </button>
  {:else}
    {@const tag = timeTag(r.delay_s, r.estimated)}
    {@const t = timeCell(r.scheduled, r.estimated)}
    <button class="sw-row is-{r.state}" onclick={() => ontrip(r.trip_id)} title={timeTitle(r)}>
      <span class="sw-t">{#if t.scheduled}<s>{t.scheduled}</s> {/if}{t.time}</span>
      <span class="sw-v" title={r.direction ? `Heading ${compass[r.direction]}` : undefined}>{r.direction ?? ""}</span>
      <span class="sw-n">{trainTag(r)}</span>
      {#if controls.full}<span class="sw-d sw-r">{r.route_name ?? BLANK}</span>{/if}
      <span class="sw-d" title={endpoint(r, tab)}>{cleanName(endpoint(r, tab), names)}</span>
      <span class="sw-k sw-trk">{#if trackCell(r, rows)}TRK {trackCell(r, rows)}{/if}</span>
      <span class="sw-k sw-g">{#if r.state === "cancelled"}CANCELLED{:else}<Delay {...tag} suspect={r.delay_suspect} />{/if}</span>
      <span class="sw-k sw-s">{word}</span>
    </button>
  {/if}
{/snippet}

{#snippet routesDisclosure(routes: StationBoard["routes"])}
  <div class="sw-routes">
    <button class="sw-routes__toggle" type="button" aria-expanded={routesOpen} onclick={() => (routesOpen = !routesOpen)}>
      <Glyph name={routesOpen ? "chevron-down" : "chevron-right"} size={12} />ROUTES · {routes.length}
    </button>
    {#if routesOpen}
      <div class="sw-chips">
        {#each routes as r (r.id)}<Chip text={r.name} kind="filter" button title="{r.agency} · {r.name}: timetable" onclick={() => onroute(r.id)} />{/each}
      </div>
    {/if}
  </div>
{/snippet}

<Panel title={board?.stop.name ?? name ?? stopId} kind="STATION · {board?.stop.kind ?? 'STOP'}" label="Station {board?.stop.name ?? name}" {...controls}>
  {#if board?.routes.length && !viewport.phone}{@render routesDisclosure(board.routes)}{/if}
  <div class="sw-chips">
    <Chip text="DEPARTURES" kind="filter" button pressed={tab === "departures"} onclick={() => (tab = "departures")} />
    <Chip text="ARRIVALS" kind="filter" button pressed={tab === "arrivals"} onclick={() => (tab = "arrivals")} />
    <Chip text="PASSING" kind="filter" button pressed={tab === "passing"} onclick={() => (tab = "passing")} title="Trains that run through without stopping" />
  </div>
  {#if directions.length > 1}
    <div class="sw-chips" role="group" aria-label="Direction">
      <Chip text="ALL" kind="filter" button pressed={direction === null} onclick={() => (direction = null)} />
      {#each directions as d (d)}<Chip text={d} kind="filter" button pressed={direction === d} title="Heading {compass[d]}" onclick={() => (direction = direction === d ? null : d)} />{/each}
    </div>
  {/if}
  {#if agencies.length > 1}
    <div class="sw-chips" aria-label="Agency">
      <Chip text="ALL" kind="filter" button pressed={agency === null} onclick={() => (agency = null)} />
      {#each agencies as a (a)}<Chip text={a.toUpperCase()} kind="filter" button pressed={agency === a} onclick={() => (agency = a)} />{/each}
    </div>
  {/if}
  <section class="inspector__sec sw-board" class:is-wide={controls.full}>
    <h4>LAST {BACK_MIN} MIN · NEXT {AHEAD_MIN / 60} H{tab === "passing" ? " · TIMES APPROX." : ""}</h4>
    {#if board}
      <div class="sw-row sw-head" aria-hidden="true">
        <span class="sw-t">TIME</span><span class="sw-v">DIR</span><span class="sw-n">TRAIN</span>{#if controls.full}<span class="sw-r">SERVICE</span>{/if}<span class="sw-d">{tab === "arrivals" ? "FROM" : "TO"}</span><span class="sw-trk">{tab === "passing" ? "" : "TRACK"}</span><span class="sw-g">{tab === "passing" ? "" : "STATUS"}</span>
      </div>
      <div class="sw-list" bind:this={listEl}>
        {#each passed as r (`${r.trip_id}-${r.scheduled}`)}{@render line(r)}{/each}
        <div class="sw-now" role="separator"><span>NOW</span></div>
        {#each ahead as r (`${r.trip_id}-${r.scheduled}`)}{@render line(r)}{:else}<div class="sw-none">NOTHING DUE</div>{/each}
      </div>
    {:else}
      <div class="sw-none">{failed ? "BOARD UNAVAILABLE" : "LOADING BOARD"}</div>
    {/if}
  </section>
  <!-- on a phone the board is the hero: the routes come after it and wrap -->
  {#if board?.routes.length && viewport.phone}{@render routesDisclosure(board.routes)}{/if}
</Panel>

<style>
  .sw-chips { display: flex; flex-wrap: wrap; gap: 6px; }
  /* the routes: a disclosure, closed by default */
  .sw-routes { display: grid; gap: 8px; flex: none; }
  .sw-routes__toggle {
    display: inline-flex; align-items: center; gap: 6px; justify-self: start; min-height: 28px; padding: 0; border: 0; background: none; cursor: pointer;
    font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: 0.08em; color: var(--ink-3);
  }
  .sw-routes__toggle:hover, .sw-routes__toggle[aria-expanded="true"] { color: var(--ink-2); }
  .sw-board { flex: 1; min-height: 160px; display: flex; flex-direction: column; }
  .sw-list { flex: 1; min-height: 0; overflow-y: auto; margin-right: -8px; padding-right: 8px; }
  /* docked: two lines, the train and its time over the far end, the track and the state word */
  .sw-row {
    display: grid; grid-template-columns: 92px 16px 1fr auto; grid-template-areas: "t v n g" "k v d s"; column-gap: 8px; row-gap: 2px; align-items: baseline;
    width: 100%; padding: 5px 4px; border: 0; border-bottom: 1px solid var(--grid); background: none; text-align: left; cursor: pointer;
    font: var(--type-name); letter-spacing: var(--track-name); color: var(--ink); text-transform: uppercase;
  }
  .sw-t { grid-area: t; } .sw-v { grid-area: v; color: var(--ink-2); font: var(--type-num); } .sw-n { grid-area: n; } .sw-d { grid-area: d; } .sw-trk { grid-area: k; } .sw-g { grid-area: g; text-align: right; } .sw-s { grid-area: s; text-align: right; }
  .sw-r { grid-area: r; }
  .sw-board.is-wide .sw-row { grid-template-columns: 130px 32px 130px 1fr 1fr 64px 120px 110px; grid-template-areas: "t v n r d k g s"; }
  .sw-head { cursor: default; padding-top: 0; }
  /* every head cell is a label: the time and train cells would otherwise take the row's .sw-t / .sw-n type */
  .sw-head > span { font: 500 var(--fs-11)/1.2 var(--font-label); letter-spacing: 0.08em; color: var(--ink-3); }
  .sw-head { grid-template-areas: "t v n g"; }
  .sw-board.is-wide .sw-head { grid-template-areas: "t v n r d k g s"; }
  .sw-board:not(.is-wide) .sw-head .sw-d, .sw-board:not(.is-wide) .sw-head .sw-trk { display: none; }
  .sw-board:not(.is-wide) .sw-head .sw-v { visibility: hidden; }
  .sw-t s { font-size: var(--fs-11); color: var(--ink-3); margin-right: 6px; }
  .sw-trk { color: var(--ink-2); }
  /* a pass is not a stop: dashed rule, dim time and a label that is always on screen */
  .is-pass { border-bottom-style: dashed; color: var(--ink-2); }
  .is-pass .sw-n { color: var(--ink-2); }
  .sw-pass { grid-area: 2 / 1 / 3 / 5; color: var(--ink-2); letter-spacing: 0.1em; overflow: hidden; text-overflow: ellipsis; }
  .is-pass .sw-d { display: none; }
  .sw-board.is-wide .is-pass .sw-d { display: block; }
  .sw-board.is-wide .sw-pass { grid-area: 1 / 6 / 2 / 8; }
  .sw-board.is-wide .sw-pass-to { display: none; }
  .sw-row:hover:not(.sw-head) { background: var(--bg-panel); }
  .sw-t { font: var(--type-num); font-variant-numeric: tabular-nums; }
  .sw-n { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .sw-d { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ink-2); }
  .sw-k { font: 500 var(--fs-11)/1.2 var(--font-label); letter-spacing: 0.08em; color: var(--ink-3); white-space: nowrap; }
  .is-passed { color: var(--ink-3); }
  .is-passed .sw-d { color: var(--ink-3); }
  .is-cancelled .sw-n, .is-cancelled .sw-k { color: var(--state-fault); text-decoration: line-through; }
  .sw-now { display: flex; align-items: center; gap: 8px; margin: 4px 0; font: 600 var(--fs-11)/1 var(--font-label); letter-spacing: 0.14em; color: var(--state-idle); }
  .sw-now::before, .sw-now::after { content: ""; flex: 1; height: 1px; background: var(--state-idle); opacity: 0.5; }
  .sw-none { padding: 8px 0; font: 500 var(--fs-11)/1.2 var(--font-label); letter-spacing: 0.08em; color: var(--ink-3); }
</style>

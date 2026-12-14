<script lang="ts">
  /**
   * The 24-hour key-up strip in the editor on the Frequencies page: the frequency page's day strip in its pane form,
   * stepping back over the recorded days. A click on a bar opens the frequency page on that day.
   */
  import { untrack } from "svelte";
  import { router } from "$lib/router.svelte";
  import { live } from "$lib/stores/live.svelte";
  import { simClock } from "$lib/stores/simClock.svelte";
  import { ui } from "$lib/stores/ui.svelte";
  import { keyAge } from "$lib/time";
  import { ActivityStore } from "../../../screens/frequency/activityStore.svelte";
  import DayStrip from "../../../screens/frequency/DayStrip.svelte";
  import { dayHeading, dayKey, DEFAULT_TZ } from "../../../screens/frequency/frequency";
  import { useDayClock } from "../../../screens/frequency/refresh.svelte";

  interface Props {
    frequencyId: string;
    /** the column is phone-narrow: the compact strip */
    narrow?: boolean;
  }
  let { frequencyId, narrow = false }: Props = $props();

  const tz = $derived(ui.utc ? "UTC" : (live.state?.tz.iana ?? DEFAULT_TZ));
  /** the day shown; undefined is today */
  let viewDate = $state<string | undefined>(undefined);
  let activity = $state.raw<ActivityStore | null>(null);

  const clock = useDayClock(
    () => todayKey,
    () => {
      if (!viewDate) void activity?.loadDay(undefined);
    },
  );
  const nowMs = $derived(clock.nowMs);
  const todayKey = $derived(dayKey(nowMs, tz));
  const isToday = $derived(!viewDate);

  $effect(() => {
    const store = new ActivityStore(frequencyId);
    untrack(() => (viewDate = undefined));
    activity = store;
    void store.loadDay(undefined);
    const stopFresh = store.keepFresh(() => untrack(() => viewDate));
    return () => {
      stopFresh();
      store.destroy();
    };
  });

  const shiftDay = (key: string, days: number): string => {
    const [y, m, d] = key.split("-").map(Number);
    return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
  };

  /** the earliest day worth stepping back to: the day recording began, or a week back when that is unknown */
  const earliest = $derived.by(() => {
    const since = activity?.day?.recording_since;
    return since ? dayKey(since, tz) : shiftDay(todayKey, -7);
  });

  function step(direction: -1 | 1): void {
    const next = shiftDay(viewDate ?? todayKey, direction);
    viewDate = next >= todayKey ? undefined : next;
    void activity?.loadDay(viewDate);
  }

  const open = (): void => router.go(`/frequency/${encodeURIComponent(frequencyId)}${viewDate ? `?date=${viewDate}` : ""}`);

  const activeTx = $derived(live.state?.active_transmissions.find((row) => row.frequency_id === frequencyId && row.live));
  const keyedElapsed = $derived(isToday && activeTx ? keyAge(simClock.now, activeTx.t_offset_s) : null);
  const day = $derived(activity?.day ?? null);
</script>

<div class="fe-act">
  <DayStrip
    pane
    {narrow}
    {day}
    failed={activity?.failed ?? false}
    {tz}
    heading={dayHeading(day?.date ?? viewDate ?? todayKey, todayKey)}
    {isToday}
    {nowMs}
    {keyedElapsed}
    jumped={null}
    canBack={(viewDate ?? todayKey) > earliest}
    canForward={!isToday}
    onstep={step}
    onjump={open}
  />
</div>

<style>
  .fe-act { margin: 4px 0 0; min-width: 0; }
  /* the editor has its own gutter: the strip's inset would cost the bars a pixel of pitch (24 h in 96 whole-pixel steps) */
  .fe-act :global(.ds--pane) { padding-inline: 0; }
</style>

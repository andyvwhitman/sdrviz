<script lang="ts">
  /**
   * The editor as a full-screen layer on a phone (the Live Ops pane-layer pattern): it pushes a history entry so the
   * system Back closes it, and the bar says `‹ BACK`. Unsaved details turn Back into the discard prompt.
   * The opener marks what lies beneath `inert` and keeps it mounted.
   */
  import { onMount } from "svelte";
  import FrequencyEditor from "./FrequencyEditor.svelte";
  import type { Outcome } from "./editorForm";

  interface Props {
    /** null adds a frequency */
    frequencyId: string | null;
    onclose: () => void;
    ondone: (outcome: Outcome, id: string) => void;
    onopen?: (id: string) => void;
    openPage?: boolean;
    listenedFeedId?: string;
    /** the 24-hour key-up strip under the identity line */
    activity?: boolean;
  }
  let { frequencyId, onclose, ondone, onopen, openPage = true, listenedFeedId, activity = false }: Props = $props();

  let editor = $state<ReturnType<typeof FrequencyEditor>>();
  const MARK = { frequencyEditor: true };
  /** the history entry this layer pushed is the one the browser is on */
  const onOwnEntry = (): boolean => (history.state as typeof MARK | null)?.frequencyEditor === true;

  /**
   * Leave the layer. Its own entry comes off the stack first, and the opener hears only once the browser has
   * landed on the entry below: closing earlier would strip `?edit=` from the entry being left, and the Back would
   * land on one that still has it, reopening the layer.
   */
  function leave(): void {
    removeEventListener("popstate", popped);
    if (onOwnEntry()) {
      addEventListener("popstate", () => onclose(), { once: true });
      history.back();
    } else {
      onclose();
    }
  }

  /** The system Back: leave, unless there are unsaved details, in which case the layer stays and asks. */
  function popped(): void {
    if (editor?.isDirtyNow()) history.pushState(MARK, "");
    editor?.requestClose(leave);
  }

  onMount(() => {
    // the page underneath does not scroll while the layer is up (iOS would carry a swipe through to it)
    document.documentElement.classList.add("fl-locked");
    history.pushState(MARK, "");
    addEventListener("popstate", popped);
    return () => {
      document.documentElement.classList.remove("fl-locked");
      removeEventListener("popstate", popped);
      // closed from outside (a delete) while still on its own entry: do not leave the entry behind. After a
      // navigation (the menu) the browser is on a new entry, and going back would undo it.
      if (onOwnEntry()) history.back();
    };
  });
</script>

<div class="fl" role="dialog" aria-modal="true" aria-label="Edit frequency">
  <FrequencyEditor bind:this={editor} {frequencyId} variant="layer" onclose={leave} ondone={(outcome, id) => ondone(outcome, id)} {onopen} {openPage} {listenedFeedId} {activity} />
</div>

<style>
  /* under the header and above the status line, which would otherwise sit over SAVE, CANCEL and DELETE */
  .fl { position: fixed; top: var(--header-h); bottom: var(--status-h); left: 0; right: 0; z-index: 12; background: var(--bg-void); }
  /* only the root locks: with the body locked too it becomes its own scroller and the sticky status line stops sticking */
  :global(:root.fl-locked[data-layout]) { overflow: hidden; }
</style>

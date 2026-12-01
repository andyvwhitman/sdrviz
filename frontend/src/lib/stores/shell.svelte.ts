/**
 * What a screen tells the shell: the status line's nominal readout. The shell resets
 * it on every route change.
 */

class ShellStore {
  /** @deprecated nothing renders it any more; delete with the last screen that still assigns it */
  scope = $state<[string, string] | null>(null);
  /** status line text when no event is open (Stats and History show the RECORDING readout) */
  statusFallback = $state<string | undefined>(undefined);

  /** print only the newest status entry (Feeds) */
  newestStatusOnly = $state(false);

  reset(): void {
    this.newestStatusOnly = false;
    this.scope = null;
    this.statusFallback = undefined;
  }
}

export const shell = new ShellStore();

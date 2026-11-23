<script lang="ts">
  /**
   * A new MCP token in two steps: the form, then the secret, shown once. The secret is a local of this dialog only:
   * never a store, the URL or localStorage, and gone when the dialog closes. Closing without a copy asks first.
   */
  import { aiAdmin, type ExpiresDays } from "$lib/api/aiAdmin";
  import { ApiError } from "$lib/api/client";
  import Button from "$lib/components/Button.svelte";
  import Field from "$lib/components/Field.svelte";
  import Glyph from "$lib/components/Glyph.svelte";
  import Modal from "$lib/components/Modal.svelte";
  import { copyText } from "$lib/clipboard";
  import { followLink } from "$lib/router.svelte";
  import { claudeCodeCommand } from "./aiAccessView";

  interface Props {
    /** the MCP URL, for the ready-made command */
    mcpUrl: string;
    onclose: () => void;
  }
  let { mcpUrl, onclose }: Props = $props();

  const EXPIRY: { text: string; days: ExpiresDays }[] = [
    { text: "30 DAYS", days: 30 },
    { text: "90 DAYS", days: 90 },
    { text: "365 DAYS", days: 365 },
    { text: "NEVER", days: null },
  ];
  const MAX_NAME = 60;

  let name = $state("");
  let expiresIndex = $state(1);
  let busy = $state(false);
  let error = $state<{ text: string; fault: boolean } | null>(null);
  /** the answer of the server: set only after a create, step 2 */
  let made = $state<{ name: string; token: string; expiresAt: string | null } | null>(null);

  let tokenField = $state<HTMLInputElement>();
  let used = $state(false);
  let confirming = $state(false);
  let notice = $state("");

  const command = $derived(made ? claudeCodeCommand(mcpUrl, made.token) : "");
  const cleanName = $derived(name.trim());

  async function create(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (!cleanName || busy) return;
    busy = true;
    error = null;
    try {
      const answer = await aiAdmin.tokens.create(cleanName, EXPIRY[expiresIndex].days);
      made = { name: answer.name, token: answer.token, expiresAt: answer.expires_at };
    } catch (e) {
      error = e instanceof ApiError && e.status === 422 ? { text: "A name is 1 to 60 characters.", fault: false } : { text: "Could not make the token. Try again.", fault: true };
    } finally {
      busy = false;
    }
  }

  function selectAndCopy(): boolean {
    tokenField?.focus();
    tokenField?.select();
    return document.execCommand("copy");
  }

  async function copyToken(): Promise<void> {
    if (!made) return;
    const ok = await copyText(made.token, selectAndCopy);
    used ||= ok;
    notice = ok ? "COPIED" : "COULD NOT COPY: THE TOKEN IS SELECTED, COPY IT BY HAND";
    if (!ok) tokenField?.select();
  }

  async function copyCommand(): Promise<void> {
    const ok = await copyText(command, () => false);
    used ||= ok;
    notice = ok ? "COPIED COMMAND" : "COULD NOT COPY: SELECT THE COMMAND AND COPY IT BY HAND";
  }

  /** Modal owns the dialog element, so point its aria-describedby at the typed name from here. */
  function describeDialog(node: HTMLElement): void {
    node.closest('[role="dialog"]')?.setAttribute("aria-describedby", node.id);
  }

  function requestClose(): void {
    if (!made || used) onclose();
    else confirming = true;
  }

  /** Arrow keys move the radiogroup's choice and its focus. */
  function arrow(event: KeyboardEvent): void {
    const step = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : event.key === "ArrowLeft" || event.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    expiresIndex = (expiresIndex + step + EXPIRY.length) % EXPIRY.length;
    queueMicrotask(() => (event.currentTarget as HTMLElement).querySelectorAll<HTMLElement>('[role="radio"]')[expiresIndex]?.focus());
  }
</script>

<Modal title={made ? "MCP TOKEN" : "NEW MCP TOKEN"} onclose={requestClose}>
  {#if !made}
    <form class="mt-form" onsubmit={create}>
      <div class="mt-name">
        <Field label="NAME" text autofocus placeholder="Claude Code on laptop" bind:value={name} />
        {#if name.length >= 50}<span class="mt-count mono">{name.length} / {MAX_NAME}</span>{/if}
      </div>
      <div class="mt-exp">
        <span class="field__label" id="mt-exp-label">EXPIRES</span>
        <!-- svelte-ignore a11y_interactive_supports_focus -->
        <div class="mt-chips" role="radiogroup" aria-labelledby="mt-exp-label" onkeydown={arrow}>
          {#each EXPIRY as choice, i (choice.text)}
            <button class="chip mt-chip" data-chip="filter" type="button" role="radio" aria-checked={expiresIndex === i} tabindex={expiresIndex === i ? 0 : -1} onclick={() => (expiresIndex = i)}>{choice.text}</button>
          {/each}
        </div>
      </div>
      <p class="mt-scope">A token can read everything a viewer can: transcripts, traffic, frequencies, nodes and trains. It cannot change anything or open the rest of the API.</p>
      {#if error}<p class="mt-error" class:is-fault={error.fault} role="alert">{error.text}</p>{/if}
      <div class="mt-actions">
        <span class="grow"></span>
        <Button onclick={onclose}>CANCEL</Button>
        <Button primary type="submit" disabled={!cleanName || name.length > MAX_NAME || busy}>{busy ? "CREATING" : "CREATE"}</Button>
      </div>
    </form>
  {:else}
    <p class="mk-name" id="mk-name" use:describeDialog>{made.name}</p>
    <p class="nk-warn" role="alert">THIS TOKEN IS SHOWN ONCE. IT CANNOT BE SHOWN AGAIN; LOSE IT AND YOU MAKE A NEW ONE.</p>

    <label class="nk-line">
      <span class="field__label">TOKEN</span>
      <input class="nk-key mono" readonly value={made.token} bind:this={tokenField} onfocus={(e) => e.currentTarget.select()} />
    </label>
    <div class="nk-actions">
      <Button primary onclick={copyToken}>COPY</Button>
      <span class="t-micro" aria-live="polite">{notice}</span>
    </div>

    <p class="t-micro">{made.expiresAt ? `EXPIRES ${made.expiresAt.slice(0, 10)}` : "NEVER EXPIRES"}</p>
    <div class="nk-how">
      <span class="field__label">CLAUDE CODE</span>
      <code class="nk-cmd mono">{command}</code>
      <div class="nk-actions">
        <Button sm onclick={copyCommand}>COPY</Button>
        <a class="mt-link t-micro" href="/docs/mcp" onclick={followLink}>OTHER CLIENTS: MCP SETUP GUIDE<Glyph name="chevron-right" size={12} /></a>
      </div>
    </div>

    <div class="nk-actions">
      {#if confirming}
        <span class="t-micro">NOT COPIED. CLOSE ANYWAY?</span>
        <Button sm onclick={onclose}>CLOSE, I DO NOT NEED IT</Button>
        <Button sm primary onclick={() => (confirming = false)}>BACK</Button>
      {:else}
        <span class="grow"></span>
        <Button onclick={requestClose}>DONE</Button>
      {/if}
    </div>
  {/if}
</Modal>

<style>
  .mt-form { display: flex; flex-direction: column; gap: 14px; }
  .mt-name { position: relative; }
  .mt-name :global(.field) { width: 100%; }
  .mt-count { position: absolute; right: 0; top: 0; font-size: var(--fs-11); color: var(--ink-2); }
  .mt-exp { display: grid; gap: 8px; }
  .mt-chips { display: flex; gap: 8px; flex-wrap: wrap; }
  .mt-chip[aria-checked="true"] { color: var(--ink); }
  .mt-chip[aria-checked="true"]::before { --c: var(--line); }
  .mt-scope { margin: 0; font: 400 var(--fs-12)/1.4 var(--font-read); color: var(--ink-2); }
  .mt-error { margin: 0; font: 400 var(--fs-12)/1.4 var(--font-read); color: var(--ink-2); }
  .mt-error.is-fault { color: var(--state-fault); }
  .mt-actions { display: flex; align-items: center; gap: 10px; }
  .mt-link { display: inline-flex; align-items: center; gap: 4px; color: var(--ink-2); text-decoration: none; }
  .mt-link:hover { color: var(--ink); }
  .grow { flex: 1; }
  .mk-name { margin: 0 0 8px; font: 500 var(--fs-15)/1.35 var(--font-read); color: var(--ink); text-transform: none; overflow-wrap: anywhere; }
  .nk-warn { margin: 0; font: var(--type-name); letter-spacing: var(--track-name); color: var(--ink); }
  .nk-line { display: grid; gap: 6px; }
  .nk-key { width: 100%; box-sizing: border-box; padding: 8px 10px; font-size: var(--fs-12); color: var(--ink); background: var(--bg-panel); border: 1px solid var(--line-faint); user-select: all; }
  .nk-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
  .nk-how { display: grid; gap: 6px; }
  .nk-cmd { display: block; padding: 8px 10px; font-size: var(--fs-12); color: var(--ink-2); background: var(--bg-panel); overflow-wrap: anywhere; user-select: all; }
</style>

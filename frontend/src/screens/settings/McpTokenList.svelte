<script lang="ts">
  /** The MCP tokens: a head with the count and NEW TOKEN, then rows that revoke with an inline confirm. */
  import { aiAdmin, type McpToken } from "$lib/api/aiAdmin";
  import Button from "$lib/components/Button.svelte";
  import { isExpired, tokenFacts } from "./aiAccessView";

  interface Props {
    /** null until the first read has answered */
    tokens: McpToken[] | null;
    /** the last read failed */
    failed: boolean;
    now: number;
    onnew: () => void;
    /** a token was revoked; the owner drops it from its list */
    onrevoked: (id: number) => void;
  }
  let { tokens, failed, now, onnew, onrevoked }: Props = $props();

  /** the row asking "revoke?", the row whose revoke failed, and the rows collapsing away */
  let confirming = $state<number | null>(null);
  let failedId = $state<number | null>(null);
  let leaving = $state<number[]>([]);

  const COMMIT_MS = 250;

  /** Focus KEEP as soon as it appears. */
  function focusKeep(node: HTMLElement): void {
    node.querySelector("button")?.focus();
  }

  function ask(id: number): void {
    failedId = null;
    confirming = id;
  }

  async function revoke(id: number): Promise<void> {
    try {
      await aiAdmin.tokens.revoke(id);
    } catch {
      confirming = null;
      failedId = id;
      return;
    }
    confirming = null;
    leaving = [...leaving, id];
    setTimeout(() => {
      leaving = leaving.filter((x) => x !== id);
      onrevoked(id);
    }, COMMIT_MS);
  }
</script>

<div class="tk-head">
  <span class="tk-label">TOKENS</span>
  {#if tokens}<span class="tk-count mono">{tokens.length}</span>{/if}
  <span class="grow"></span>
  <Button sm onclick={onnew}>+ NEW TOKEN</Button>
</div>

{#if tokens === null}
  <p class="t-micro tk-note" class:is-failed={failed}>{failed ? "TOKENS UNAVAILABLE · RETRYING EVERY 30 S" : "READING TOKENS"}</p>
{:else}
  {#if failed}<p class="t-micro tk-note">TOKENS UNAVAILABLE · RETRYING EVERY 30 S</p>{/if}
  {#if tokens.length === 0}
    <p class="tk-empty">No tokens. Make one to connect Claude Code or another MCP client.</p>
  {:else}
    <ul class="tk-list" aria-label="MCP tokens">
      {#each tokens as token (token.id)}
        {@const info = tokenFacts(token, now)}
        <li class="tk-row" title="Made {token.created_at.slice(0, 10)}" class:is-expired={isExpired(token, now)} class:is-leaving={leaving.includes(token.id)}>
          {#if confirming === token.id}
            <!-- svelte-ignore a11y_no_static_element_interactions -->
            <div class="tk-line" onkeydown={(e) => e.key === "Escape" && (e.stopPropagation(), (confirming = null))}>
              <span class="tk-ask">REVOKE <span class="tk-name">"{token.name}"</span>? CLIENTS USING IT STOP AT ONCE.</span>
              <span class="grow"></span>
              <Button sm onclick={() => revoke(token.id)}>REVOKE</Button>
              <span use:focusKeep class="tk-keep"><Button sm primary onclick={() => (confirming = null)}>KEEP</Button></span>
            </div>
          {:else}
            <div class="tk-line">
              <span class="tk-name tk-title">{token.name}</span>
              <span class="grow"></span>
              <Button sm onclick={() => ask(token.id)}>REVOKE</Button>
            </div>
          {/if}
          <div class="tk-facts mono">
            {#if failedId === token.id}
              <span class="tk-fail">Could not revoke. Try again.</span>
            {:else}
              {#each info.facts as fact, i (fact)}<span class="tk-fact">{fact}{i < info.facts.length - 1 || info.expired ? " · " : ""}</span> {/each}{#if info.expired}<span class="tk-fact tk-expired">{info.expired}</span>{/if}
            {/if}
          </div>
        </li>
      {/each}
    </ul>
  {/if}
{/if}

<style>
  .tk-head { display: flex; align-items: center; gap: 8px; margin-top: 14px; min-height: 28px; }
  .tk-label { font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); text-transform: uppercase; color: var(--ink-3); }
  .tk-count { font-size: var(--fs-12); color: var(--ink-2); }
  .grow { flex: 1; }
  .tk-note { margin: 8px 0 0; }
  .tk-empty { margin: 8px 0 0; font: 400 var(--fs-13)/1.4 var(--font-read); color: var(--ink-2); }
  .tk-list { list-style: none; margin: 4px 0 0; padding: 0; max-height: 216px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: var(--line-faint) transparent; }
  .tk-row {
    box-sizing: border-box; min-height: 48px; max-height: 96px; padding: 2px 0 0; border-bottom: 1px solid var(--grid); overflow: hidden;
    transition: max-height var(--t-commit) var(--ease-instrument), opacity var(--t-commit) var(--ease-instrument), padding var(--t-commit) var(--ease-instrument);
  }
  .tk-row.is-leaving { min-height: 0; max-height: 0; padding-top: 0; padding-bottom: 0; opacity: 0; border-bottom-color: transparent; }
  .tk-line { display: flex; align-items: center; gap: 8px; height: 28px; min-width: 0; }
  .tk-line > :global(.btn) { flex: none; }
  .tk-title { font: 500 var(--fs-13)/1 var(--font-read); color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
  .tk-ask { font: 500 var(--fs-11)/1.2 var(--font-label); letter-spacing: var(--track-label); text-transform: uppercase; color: var(--ink); min-width: 0; }
  .tk-name { font-family: var(--font-read); text-transform: none; letter-spacing: 0; }
  .tk-keep { display: inline-flex; }
  .tk-facts { margin-top: 5px; font-size: var(--fs-11); line-height: 1.2; color: var(--ink-3); }
  .tk-fact { white-space: nowrap; }
  .tk-row.is-expired .tk-title { color: var(--ink-3); }
  .tk-expired { color: var(--state-stale); }
  .tk-fail { font: 400 var(--fs-12)/1.2 var(--font-read); color: var(--state-fault); }
</style>

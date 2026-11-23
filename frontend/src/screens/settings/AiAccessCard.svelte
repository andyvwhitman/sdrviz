<script lang="ts">
  /**
   * Settings, AI ACCESS: whether Ask and the digest are on, today's spend against its caps, the MCP address, and the
   * MCP tokens. Reads the AI status and the token list on mount and every 30 s.
   */
  import { onMount } from "svelte";
  import { aiAdmin, type AiStatus, type McpToken } from "$lib/api/aiAdmin";
  import Button from "$lib/components/Button.svelte";
  import Glyph from "$lib/components/Glyph.svelte";
  import { copyText } from "$lib/clipboard";
  import { followLink } from "$lib/router.svelte";
  import { markOf, offOf, spendRows, untilText, clockOf, type Mark } from "./aiAccessView";
  import McpTokenList from "./McpTokenList.svelte";
  import McpTokenModal from "./McpTokenModal.svelte";

  const POLL_MS = 30_000;
  const COPIED_MS = 1200;

  let status = $state.raw<AiStatus | null>(null);
  let statusFailed = $state(false);
  let tokens = $state.raw<McpToken[] | null>(null);
  let tokensFailed = $state(false);
  let now = $state(Date.now());
  let making = $state(false);
  let urlCopied = $state(false);
  let urlField = $state<HTMLInputElement>();

  const off = $derived(status ? offOf(status) : null);
  const spend = $derived(status?.spend ? spendRows(status.spend) : null);
  const mcpMark = $derived<Mark>(status?.mcp.enabled ? "on" : "off");

  async function loadStatus(): Promise<void> {
    try {
      status = await aiAdmin.status();
      statusFailed = false;
    } catch {
      statusFailed = true;
    }
  }

  async function loadTokens(): Promise<void> {
    try {
      tokens = await aiAdmin.tokens.list();
      tokensFailed = false;
    } catch {
      tokensFailed = true;
    }
  }

  function load(): void {
    now = Date.now();
    void loadStatus();
    void loadTokens();
  }

  onMount(() => {
    load();
    const poll = setInterval(load, POLL_MS);
    return () => clearInterval(poll);
  });

  /** The modal is gone, with whatever secret it held; read the list again for the new row's prefix. */
  function closeModal(): void {
    making = false;
    void loadTokens();
  }

  function dropToken(id: number): void {
    tokens = tokens?.filter((t) => t.id !== id) ?? null;
    void loadTokens();
  }

  async function copyUrl(): Promise<void> {
    if (!status) return;
    const ok = await copyText(status.mcp.url, () => {
      urlField?.select();
      return document.execCommand("copy");
    });
    if (!ok) return;
    urlCopied = true;
    setTimeout(() => (urlCopied = false), COPIED_MS);
  }
</script>

{#snippet mark(state: Mark)}
  <span class="ai-mark" data-mark={state}><i></i>{state === "on" ? "ON" : state === "off" ? "OFF" : "LIMIT"}</span>
{/snippet}

<section class="st-card br ai" aria-label="AI access">
  <header class="st-card__head"><span class="t-panel">AI ACCESS</span><span class="grow"></span><span class="t-micro">CHAT, DIGEST AND MCP</span></header>

  {#if !status}
    <p class="t-micro ai-note">{statusFailed ? "AI STATUS UNAVAILABLE · RETRYING EVERY 30 S" : "READING AI STATUS"}</p>
  {:else}
    <dl class="st-card__meta ai-meta">
      <div><dt>STATUS</dt><dd>{@render mark(status.enabled ? "on" : "off")}</dd></div>
      <div><dt>CHAT</dt><dd>{@render mark(markOf(status.chat, status.chat_reason))}</dd></div>
      <div><dt>DIGEST</dt><dd>{@render mark(markOf(status.digest, status.digest_reason))}</dd></div>
      <div class="ai-chatmodel"><dt>CHAT MODEL</dt><dd class="ai-model mono">{status.model}</dd></div>
      <div><dt>DIGEST MODEL</dt><dd class="ai-model mono">{status.digest_model}</dd></div>
    </dl>
    {#if off}
      <p class="ai-off" class:is-fault={off.fault}>{off.text}</p>
      {#if off.fix}
        <p class="ai-fix">{#each off.fix.split(/(ANTHROPIC_API_KEY|\.env)/) as part, i (i)}{#if part === "ANTHROPIC_API_KEY" || part === ".env"}<span class="mono">{part}</span>{:else}{part}{/if}{/each}</p>
      {/if}
    {/if}

    {#if status.spend && spend}
      <div class="st-h ai-spend">
        <span>SPEND TODAY</span><span class="grow"></span>
        <span class="ai-reset">RESETS <span class="mono">{clockOf(status.spend.resets_at)}</span> · <span class="mono">{untilText(status.spend.resets_at, now)}</span></span>
      </div>
      {#each spend as row (row.name)}
        <div class="ai-row">
          <span class="ai-name">{row.name}</span>
          <span class="ai-amt mono"><span class="ai-used">{row.used}</span><span class="ai-cap">{row.limit}</span></span>
          <span class="ai-meter" class:is-none={row.fill === null} aria-hidden="true">
            {#if row.fill !== null}<i class:is-full={row.tag === "USED UP"} style:width="{row.fill * 100}%"></i>{/if}
          </span>
          <span class="ai-tag" class:is-used={row.tag === "USED UP"}>{row.tag}</span>
        </div>
      {/each}
    {/if}

    <div class="ai-mcp">
      <div class="ai-mcp__head"><span class="ai-name">MCP</span>{@render mark(mcpMark)}</div>
      <div class="ai-url" class:is-off={!status.mcp.enabled}>
        <input class="ai-urlfield mono" readonly aria-label="MCP URL" value={status.mcp.url} bind:this={urlField} />
        {#if status.mcp.enabled}<Button sm onclick={copyUrl}>{urlCopied ? "COPIED" : "COPY"}</Button>{/if}
      </div>
      {#if !status.mcp.enabled}
        <p class="ai-line">MCP is off on this server (SDRVIZ_MCP_ENABLED=false). Tokens can still be made for when it is on.</p>
      {/if}
    </div>
  {/if}

  <McpTokenList {tokens} failed={tokensFailed} {now} onnew={() => (making = true)} onrevoked={dropToken} />

  <div class="st-card__actions">
    <a class="btn btn--sm" href="/docs/mcp" onclick={followLink}>MCP SETUP GUIDE<Glyph name="chevron-right" size={12} /></a>
    <a class="btn btn--sm" href="/docs/ai" onclick={followLink}>AI API DOCS<Glyph name="chevron-right" size={12} /></a>
  </div>
</section>

{#if making}
  <McpTokenModal mcpUrl={status?.mcp.url ?? ""} onclose={closeModal} />
{/if}

<style>
  .ai-note { margin: 10px 0 0; }
  .ai-mark { display: inline-flex; align-items: center; gap: 6px; font: 500 var(--fs-12)/1 var(--font-label); letter-spacing: var(--track-label); color: var(--ink); }
  .ai-mark i { width: 8px; height: 8px; flex: none; box-shadow: inset 0 0 0 1px var(--line-faint); }
  .ai-mark[data-mark="on"] i { background: var(--state-idle); box-shadow: none; }
  .ai-mark[data-mark="off"] { color: var(--ink-2); }
  .ai-mark[data-mark="limit"] { color: var(--state-stale); }
  .ai-mark[data-mark="limit"] i { box-shadow: inset 0 0 0 1px var(--state-stale); }
  .ai-meta { grid-template-columns: 72px repeat(2, minmax(0, 1fr)); gap: 10px 12px; }
  .ai-chatmodel { grid-column: 2; }
  .ai-model { font-size: var(--fs-12); font-weight: 400; }

  .ai-off { margin: 10px 0 0; font: 400 var(--fs-13)/1.4 var(--font-read); color: var(--ink-2); }
  .ai-off.is-fault { color: var(--state-fault); }
  .ai-fix { margin: 2px 0 0; font: 400 var(--fs-13)/1.4 var(--font-read); color: var(--ink-2); }
  .ai-fix .mono { font-family: var(--font-data); }

  .ai-spend { margin-top: 16px; }
  .ai-reset { font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); color: var(--ink-3); }
  .ai-reset .mono { color: var(--ink-2); font-family: var(--font-data); }
  .ai-row { display: grid; grid-template-columns: 72px 128px minmax(0, 1fr) auto; gap: 12px; align-items: center; height: 24px; }
  .ai-name { font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); text-transform: uppercase; color: var(--ink-3); }
  .ai-amt { font-size: var(--fs-12); white-space: nowrap; }
  .ai-used { color: var(--ink); }
  .ai-cap { color: var(--ink-3); }
  .ai-meter { position: relative; height: 2px; background: linear-gradient(var(--line-faint), var(--line-faint)) center / 100% 1px no-repeat; }
  .ai-meter i { position: absolute; left: 0; top: 0; height: 2px; background: var(--ink-2); }
  .ai-meter i.is-full { background: var(--state-stale); }
  .ai-meter.is-none { background: none; }
  .ai-tag { min-width: 72px; text-align: right; font: 500 var(--fs-11)/1 var(--font-label); letter-spacing: var(--track-label); text-transform: uppercase; color: var(--ink-3); white-space: nowrap; }
  .ai-tag.is-used { color: var(--state-stale); }

  .ai-mcp { margin-top: 16px; display: grid; gap: 8px; }
  .ai-mcp__head { display: flex; align-items: center; gap: 12px; }
  .ai-url { display: flex; align-items: center; gap: 8px; }
  .ai-urlfield {
    flex: 1; min-width: 0; box-sizing: border-box; padding: 8px 10px; font-size: var(--fs-12); color: var(--ink); background: var(--bg-void);
    border: 0; box-shadow: inset 0 0 0 1px var(--line-faint); text-overflow: ellipsis; user-select: all;
  }
  .ai-url.is-off .ai-urlfield { color: var(--ink-3); }
  .ai-line { margin: 0; font: 400 var(--fs-13)/1.4 var(--font-read); color: var(--ink-2); }
</style>

# SPRINT 7 REVIEW (lane G): the AI panel (DIGEST, ASK) and Settings, AI ACCESS

**From:** gmunk-director, a creative director persona inspired by GMUNK's published work. It is not the person.
**Date:** 2026-11-22. **Against:** `docs/sprint-7/direction.md`, decisions 80 to 100, the brief.
**Evidence:** production at main `41e3eaa` (https://dispatch.andyvwhitman.com, signed in as admin, AI off because no key
is set yet) at 1920 × 1080, 1280 × 800 and 390 × 844, plus my own read-only Playwright pass on production at 1920, 1100
and 390. I also used the U1 dev-server shots with scripted responses (`docs/sprint-7/shots-u1/`, 72 PNGs), the U2 card
shots (ready, off, limit, revoke-confirm, modal-form, modal-secret at 1920 and 1280), my own 3× crops, and the code. The
AI, settings and store vitest suites are green (10 files, 111 tests). I changed nothing on production.

What I measured on production:
- Desktop panel: top 36, bottom 1048 at 1920 (footer clear), 480 wide, z 24, `aria-modal="false"`; 420 wide at 1100.
  `--ai-inset` is 480 px / 420 px while open and 0 when closed.
- Phone sheet at 390: inset 0, z 40, `aria-modal="true"`, `.pg` is inert, Back closes it and focus returns to the
  narrow AI button.
- **A** opens it and focus lands on the DIGEST tab. Esc closes it, the Live Ops pane under it stays open, and focus
  returns to the bar chip. `?ai=ask` opens on ASK on /map at all three widths.
- The chip's label is `AI panel (A): AI is off: no API key on the server.` The DIGEST and ASK off states are as
  specified, including the `AI ACCESS` link for an admin.
- No sideways scroll anywhere. Opening the panel calls `GET status`, `GET digest?window=1` and `GET status` again,
  and never makes a `POST` while AI is off. The only console line is the browser's log of that digest 404.

## Verdict: REVISE

The panel is right, and it is the calmest thing in the app. It reads as an instrument docked to the edge of the
window, not a chat app bolted onto a radio console. There is one hairline, two registration marks, two voices that
never mix, and a monochrome ticker as the only motion while work runs. The answer renderer does what decision 84 needs:
`<script>` and a Markdown link come out as plain text, and the unverified chips are struck through, dotted and inert.
The recording chip with two targets works in both the digest and the thread, and decision 99 lets it carry a time and
a channel. The digest has a real hierarchy: headline, stats, span ruler, numbered topics, traffic. The phone sheet is
properly modal. Nothing in the panel or the card is orange, nothing pulses, the caret is static, and the caption is on
screen in every state I saw. All seven "rejects without debate" checks pass.

REVISE is for four small things. None of them needs new design:

- The **digest toolbar wears a box**. Two elements share the class `.dg-bar`, so the traffic meter's 1 px frame is
  also drawn around the toolbar, at every width (MUST 1).
- **On the Map, the docked panel collides with the map's controls** at 1280 and at 1100. The mode row prints over
  `TRAINS TRACKED` and `STATIONS · 13 DETECTORS`, and `ZOOM 1.0X` runs under the panel's edge. That is decision 100
  failing at a spec breakpoint (MUST 2).
- **Token rows wrap, and use a second age grammar.** The facts line breaks mid-fact (`EXPIRES` / `2027-02-20`). With 6
  tokens, the list box shows 3 and gives no sign that the rest exist. `USED 2H 0M AGO` comes from the Feeds helper, not
  the panel's `agoText` (MUST 3).
- **The token modal shouts the token name.** `MCP TOKEN · CLAUDE CODE ON LAPTOP` breaks D5: a name the person typed
  is shown as typed (MUST 4).

### Known deviations, ruled

| # | Deviation | Ruling |
|---|---|---|
| a | Open does `GET`, then a `POST` only when the digest is stale, not "GET then always POST" | **Accepted, and the direction is amended.** Decision 87 rules here, and the server would answer a `POST` on a fresh digest with the same digest anyway. Skipping it saves a round trip and keeps the sweep off screen when there is nothing to do, which is calmer. Rule 1 of §3.5 now reads: `GET`, then `POST` only if there is no digest, `fresh` is false, or the last finished `POST` (or the digest's generation) is older than `fresh_min`. Rules 2 to 6 stand, and the store already follows them. |
| b | With AI off, the panel still `GET`s the digest, and the browser logs a 404 `no_digest` | **Partly upheld.** The first `GET` must stay. Decision 88 keeps the last digest readable after AI goes off (a used-up budget, or a removed or refused key), and the panel cannot know a digest exists without asking. What is wasteful is asking again: while digest is off nothing can create a digest, so a repeat `GET` after a 404 on the same page load can only return 404 again. That is SHOULD 1. The browser's network log of an expected 404 is not an app error, but it is noise. LATER 2 asks the PM for a status code the browser does not log. |
| c | Token rows grow past 48 px when the facts line wraps | **Not accepted as shipped; see MUST 3.** Growing is better than clipping, but the cause is a line that is too long. Remove `MADE` from line 2 (it goes into the row's `title`) and use the right age helper, and every state fits on one line in the 528 px column. Rows go back to 48, four fit, and a fifth peeks to show that the list scrolls. |
| d | Settings meta grid `72px 1fr 1fr` | **Accepted, and it beats my anatomy.** Each model id now sits under its own feature (CHAT MODEL under CHAT). The 72 px first column matches the spend rows' 72 px name column, so `CHAT` / `DIGEST` and `$0.42` / `$1.00` share one left edge down the card. The direction is amended to this. |
| e | `HeaderChips` gained a `children` snippet so the AI chip sits before the clock | **Accepted.** It is the right seam. The chip is part of the right group, the 1 × 16 `line-faint` rule is drawn, and the snippet is optional, so other callers render unchanged. |

### Scorecard against the direction

| Lane | Area | Result |
|---|---|---|
| U1 | Bar chip (§1) | Pass. States, the ticker while answering, labels, A, Esc and focus return all pass. The unread square is in code but in no shot (SHOULD 7). |
| U1 | Panel frame, phone sheet (§2) | Pass. Box, marks, caption, motion, inert, Back. The toolbar frame fails (MUST 1). |
| U1 | DIGEST (§3) | Pass on layout, stats, ruler, topics, chips, traffic and foot. The refresh rule passes as amended (a). The toolbar fails (MUST 1). Orphan punctuation after an inline chip at 390 (SHOULD 3). |
| U1 | ASK (§4) | Pass. Picker, menu, thread, status line, caret, pending, verified and unverified chips, foot, STOP, off block. Example rows are cut off at 390 (SHOULD 4). |
| U1 | Renderer (§6) | Pass. No `{@html}` or `innerHTML` in `lib/components/ai/`, and the injection text renders inert. |
| U1 | Map under the panel (decision 100) | Fails at 1280 and 1100 (MUST 2). Passes at 1920. |
| U2 | AI ACCESS card (§11.2) | Pass on placement, marks, off sentence, models, spend meters (cap 0 and 100%), MCP field, empty list, revoke confirm and actions. Token rows fail (MUST 3). |
| U2 | New token modal (§11.3) | Pass on the form, the shown-once step, the command and the close guard. The title fails (MUST 4). |

---

## MUST (fix before the sprint closes)

### 1. DIGEST toolbar: one class per thing, no box around the toolbar

`frontend/src/lib/components/ai/DigestTab.svelte`. The toolbar is `<div class="ai-toolbar dg-bar">`, and the traffic
meter is `<span class="dg-bar">`. The meter's rule `.dg-bar { display: block; height: 8px; box-shadow: inset 0 0 0 1px
var(--line-faint); }` also hits the toolbar. The panel's `.ai-toolbar` rule wins on `display` and `height`, but nothing
overrides the `box-shadow`. So the toolbar gets a full 1 px frame: its top edge doubles the head's rule, and its side
edges draw at x 0 and x 389 on the phone and along the window edge on the desktop. I confirmed it on production with
`elementsFromPoint` at 390.

- Rename the traffic meter: `<span class="dg-meter"><i …></i></span>`, with the CSS `.dg-meter { … }` and
  `.dg-meter i { … }` (the two rules at lines 265 to 266).
- Leave `.dg-bar` for the toolbar only (position and the sweep).

**Done when:** at 1920, 1280 and 390 the DIGEST toolbar has only its 1 px `grid` bottom rule, like the ASK toolbar, and
the traffic meters look unchanged.

### 2. Map: the docked panel never covers or crowds the map's controls (decision 100)

Files: `frontend/src/screens/map/Screen.svelte`, `screens/map/map.css`, `screens/map/lib/overlays.ts`, `overlays.test.ts`.
This goes beyond the single `map.css` rule that decision 100 gave U1, so send it through the orchestrator. No other
lane touches the map this sprint.

Two faults:
- **Wrong units.** The map's overlays live inside a scaled stage (`stage.scale` is about 0.73 at 1280 and 0.62 at 1100),
  but `--ai-inset` is in window pixels. The controls therefore move by `480 × scale`, which is short of the panel's edge.
- **No room rule.** The map already shrinks its hero to the count and hides ZOOM when its own 440 px panel leaves too
  little room (`countOnly`). The AI panel is not fed into that rule, and the two panel insets are added together,
  although the AI panel covers the map's panel rather than sitting beside it.

Fix:
- `Screen.svelte`: import `ai` from `$lib/stores/ai.svelte` and add
  `const aiDock = $derived(!phone && ai.open && !ai.sheet ? (stage.windowWidth >= 1280 ? 480 : 420) / stage.scale : 0);`.
  On `.mp-canvas`, set `style:--ai-dock={aiDock ? \`${aiDock}px\` : null}` next to `--pn-w`. Then
  `overlayView = { stageWidth, panelWidth: Math.max(current && !phone ? PANEL_W : 0, aiDock), aiWidth: aiDock, mode }`.
- `map.css`: in `.mp-ctl`, `.mp-terms` and `.mp-cursor`, replace `var(--pn-w, 0px) + var(--ai-inset, 0px)` with
  `max(var(--pn-w, 0px), var(--ai-dock, 0px))`. Make the readout
  `max-width: calc(100% - 520px - max(var(--pn-w, 0px), var(--ai-dock, 0px)))`. `--ai-inset` stays on `:root` for
  anything outside the stage.
- `overlays.ts`: add `aiWidth: number` to `OverlayView` and make `countOnly` return
  `stageWidth - panelWidth < (aiWidth > 0 ? COUNT_ONLY_DOCKED_AI_PX : COUNT_ONLY_BELOW_PX)`, with
  `COUNT_ONLY_DOCKED_AI_PX = 1100`. The map's own panel keeps 900.
- `overlays.test.ts`: keep the existing cases with `aiWidth: 0`. Add: a 1670 stage with a 659 AI dock (1280) is count
  only; a 1670 stage with a 677 dock (1100) is count only; a 1805 stage with a 467 dock (1920) is not; and with the map
  panel open as well (`panelWidth` 659 from `max`), the result is the same as with the AI dock alone.

**Done when:** on /map with the panel open, at 1100, 1280 and 1920, no control overlaps the readout, every control
(GEO through ZOOM, the terminal list, the cursor readout) ends at least 16 px left of the panel's hairline, and closing
the panel restores the full hero. Opening the map's own panel with the AI panel open moves nothing. vitest is green.

### 3. Token rows: one line of facts, one age grammar (rules on c)

Files: `frontend/src/screens/settings/aiAccessView.ts`, `McpTokenList.svelte`, `lib/components/ai/format.ts` and their
tests.
- **One helper** (direction §0.5). `tokenFacts` imports `agoText` from `../feeds/sourceView`, which writes
  `2H 0M AGO`. Import `agoText` from `$lib/components/ai/format` and call it with seconds:
  `agoText((nowMs - Date.parse(token.last_used_at)) / 1000)`.
- **No zero minutes.** In `format.ts`'s `agoText`, under 24 h, return `` `${hours} H AGO` `` when `minutes % 60 === 0`,
  else `` `${hours} H ${minutes % 60} MIN AGO` ``. This matches my own example `USED 2 H AGO`, and the panel's age reads
  better for it too. Update `format.test.ts`.
- **Line 2 becomes** `prefix · USED … · EXPIRES …` (or `NEVER USED`, `NEVER EXPIRES`, `EXPIRED …` in `state-stale`).
  `MADE 2026-11-22` leaves the line. Put `title="Made 2026-11-22"` on the `<li>`. The longest case,
  `sdrviz_mcp_457 · USED 1 H 12 MIN AGO · EXPIRES 2027-02-20`, fits the 528 px column at both stage scales.
- **Wrap whole facts if it ever wraps.** Render each fact in `<span class="tk-fact">` (`white-space: nowrap`), with the
  ` · ` separator inside the fact span that it follows, and remove `overflow-wrap: anywhere` from `.tk-facts`.
- **The box shows that it scrolls.** `.tk-list { max-height: 216px; }`, which is 4.5 rows of 48, so a fifth row peeks
  under the fourth. Keep `.tk-row`'s `min-height: 48px`.
- Tests: `tokenFacts` returns no `MADE` fact and `USED 2 H AGO` for a token used 2 h ago.

**Done when:** in the ready and limit shots at 1920 and 1280, every token row is 48 px with its facts on one line, the
limit state (6 tokens) shows 4 whole rows and the top of a fifth, and no age in the app reads `H 0 MIN` or `2H 0M`.

### 4. New token modal: the name as typed (D5)

`frontend/src/screens/settings/McpTokenModal.svelte` line 96. `Modal` uppercases its title, so
`MCP TOKEN · ${made.name}` shouts the person's own words. Do not change `Modal.svelte`.
- Step 2 title: `MCP TOKEN`.
- First line of step 2's body, above the shown-once alert: `<p class="mk-name">{made.name}</p>`, styled
  `font: 500 var(--fs-15)/1.35 var(--font-read); color: var(--ink); margin: 0 0 8px; text-transform: none;
  overflow-wrap: anywhere`.
- `aria-label` on the dialog then reads `MCP TOKEN`. Set `aria-describedby` to the name's id so a screen reader hears
  both.

**Done when:** the modal-secret shot reads `MCP TOKEN`, then `Claude Code on laptop` in read type, then the alert, at
1920 and 1280.

---

## SHOULD (next sprint, or in this lane if time allows)

1. **Do not ask again for a digest that cannot exist** (rules on b). In `lib/stores/ai.svelte.ts` `enterDigest()`,
   skip `loadDigest(window)` when `this.digestOffSentence` is set and `this.digests[window].none` is already true from
   this page load. Clear `none` whenever the status changes from off to on. One 404 per window per page load, at most.
2. **One status read per open.** Opening the panel calls `GET /api/ai/status` twice: once from the open path, once
   from `enterDigest()`'s `Promise.all`. Keep the open path's read and have `enterDigest()` await that same promise
   (store it as `this.statusRead`) instead of starting another.
3. **A chip keeps its punctuation.** At 390, `…acknowledged it [▶ 13:24:07 │ K TOWER]` wraps and leaves `.` alone on
   the next line. In `AnswerText.svelte`'s `segments` snippet, when a chip segment is followed by a text segment that
   starts with `[.,;:!?)]`, render the chip and that leading punctuation together inside
   `<span class="an__nb">` (`white-space: nowrap`), then the rest of the text as usual.
4. **Example questions are readable on the phone.** `AskTab.svelte`: at `max-width: 899px`, give `.as-example`
   `height: auto; min-height: 48px; padding: 12px 0; align-items: flex-start` and its `span` `white-space: normal;
   overflow: visible`. Today `Were any slow orders or speed restrictions given t…` is cut off, and a question you cannot
   read is not an example.
5. **A failure block is an alert.** `Block.svelte` always has `role="status"`. Add a prop `fault = false` and use
   `role={fault ? "alert" : "status"}`. Pass `fault` for `DIGEST UNAVAILABLE` (§8.5: §3.6 failed rows). It stays
   `ink-2` and is never red; only the role changes.
6. **Docs link text is a title, not a file name.** `docs/api/ai.md` (lines 7, 16, 148) and `docs/api/mcp.md` (lines
   5, 73) use `auth.md`, `mcp.md`, `rest.md` and `ai.md` as link text. That is sprint 6 SHOULD 7 coming back in new
   pages. Use the page titles (`Authentication and roles`, `MCP: connect your own Claude`, `REST API`, `AI: Ask and
   Digest`) as the link text.
7. **Shots for the states nobody has seen.** Before the AI-on verification, add these to the U1 shot script at 1920 and
   390: generating with the sweep (nothing to show, and over a digest), failed over a digest (fault band), quiet, the
   AI-off band over a digest, a stopped turn, a fault notice in the thread, a playing chip with its progress line, a
   loading chip, the unread square on the closed chip, and `NEW TEXT`. The tests say these render; I want to see them
   before the owner pays for the first real answer.
8. **The fix line in the card.** In `AiAccessCard.svelte`, put the fix (`Add ANTHROPIC_API_KEY to the server .env and
   restart the api.`) on its own line under the off sentence, with `ANTHROPIC_API_KEY` and `.env` in
   `--font-data`. Today `.env` starts a wrapped line on its own, and the variable name reads as prose.

## LATER

1. **Span ruler polish.** The middle label marks the window's midpoint, not a clock tick, so it floats. Keep the
   midpoint and draw a 4 px `line-faint` tick under it. Also add the §8.4 build-on, which was not built: on a new `id`,
   the bars draw left to right over `--t-commit` (`scaleX` 0 to 1, `transform-origin: left`), and are instant with
   reduced motion.
2. **PM request: "no digest yet" without a 404.** Ask the PM whether `GET /api/ai/digest` may answer `204 No Content`
   when there is no digest for the window, which the browser does not log as an error. The client would then treat 204
   exactly as it treats 404 `no_digest` today. It is a contract change, so it is the PM's call.
3. **`?ai=` does not move focus on load.** It opens the panel and leaves focus on the page. For a wall display that is
   right, and it does not steal focus from a page that is still loading. Amend §1.4: focus moves in only when the panel
   is opened by the chip or by A.
4. **Phone window chips.** At 390, `1H` and `3H` are 44 tall inside a 44 px toolbar, so their bracket arms touch both
   rules. Draw them 36 tall and keep the 44 px coarse hit area that `controls.css` already gives chips.
5. **Direction text.** Fold rulings a, d and e into `docs/sprint-7/direction.md`. Also record that the head tabs use the
   app's boxed `.tabs` look, the same as the bar's nav, rather than the underline I described. It matches the nav, and
   that is the better rule.

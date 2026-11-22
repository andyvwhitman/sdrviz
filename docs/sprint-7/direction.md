# SPRINT 7: THE AI PANEL (DIGEST, ASK) AND SETTINGS, AI ACCESS (lane D)

**From:** gmunk-director, a creative director persona inspired by GMUNK's published work. It is not the person.
**To:** the frontend engineers of lanes U1 (AI panel) and U2 (Settings card); lane G (my review) checks against it.
**Date:** 2026-11-22. The PM referred the look to me (decision 91). Nothing below is open; where the contract leaves a
gap, this file closes it or names the one request to the PM (§10).
**Read with:** `docs/sprint-7/sprint-7.md` (Lane D, U1, U2 and Interface 6: every endpoint, event and code used here is
from there, spelled as there), decisions 80 to 98, `docs/sprint-6/direction.md` (shell, glyphs, global rules, all still in
force), brief §3 (tokens), §4 (type), §7 (motion), §8.3 (the inspector: docked right, overlays, never pushes).

Breakpoints are real CSS pixels of the window: **1920, 1280** (desktop) and **390** (phone). The shell switch at **900**
applies: 900 and wider is the desktop panel, under 900 the phone sheet. Phone floors hold: data 13 px, row primaries
15 px, touch targets 44 px. No sideways page scroll at any of the three widths.

Mockups: the ASCII anatomies in this file are the normative mockups. They give every size; no separate SVG is needed
to build.

---

## Design decisions (this sprint)

| # | Decision | In one line |
|---|---|---|
| D1 | One control in the bar: `AI` | A 24 px bracketed chip in the bar's right group, between the system chips and the clock. Under 900 it is a 44 × 44 button left of the short clock. The hotkey is **A**. |
| D2 | Desktop: docked right, overlays, never reflows | 480 px wide (420 px from 900 to 1279), from under the bar to above the footer. The page under it keeps running and stays clickable. The footer key-up strip is never covered. This is the inspector rule of brief §8.3. |
| D3 | Phone: a full-screen modal sheet | It covers the bar and footer and has its own 44 px head. Back, the close button and Esc all close it. |
| D4 | The panel lives in a store, not a page | It stays open across navigation. An answer keeps streaming while the panel is closed. A reload starts it closed, except with `?ai=digest` or `?ai=ask`. |
| D5 | Two voices | The instrument speaks in UPPERCASE label type. Words from the model or from the air are shown in **sentence case read type, never uppercased, never as HTML**. |
| D6 | No orange in the panel | Orange still means a live key-up and nothing else, and the footer strip shows those. "Working" is a monochrome ticker (chat) or sweep (digest). Cyan appears only as the 6 px "armed" square. |
| D7 | Citation chip: one bracket, two targets | The time half plays the clip inline; the channel half links to `/frequency/<id>?at=<utc>`. A chip is pending (dashed) while streaming, and struck through and inert when unverified. |
| D8 | A plain-text renderer of our own | Paragraphs and one-level lists. Other markup characters are stripped. URLs are never clickable. No Markdown library, no `{@html}`. |
| D9 | Digest refresh | Open on DIGEST: `GET` (instant), then `POST`. Then a `POST` every `fresh_min` while open and visible. REFRESH is a `POST`. A closed panel or hidden tab makes no call. |
| D10 | Red means "failed, retry" | Network and upstream failures get a 2 px `state-fault` rule. Limits, refusals and AI off are calm `ink-2` sentences with a `line-faint` rule. |
| D11 | Panel times are Eastern, always | Times ignore the bar's UTC toggle, because the answer text says local times and the chips must agree with it. |
| D12 | Settings: AI ACCESS between API and BACKEND | Right column. A token is shown once in a modal built on the NodeKeyModal pattern. |
| D13 | No new glyphs, no new colours | One new size token, `--ai-w`, declared by the panel itself. |
| D14 | STOP | While an answer streams, SEND becomes STOP, which aborts the request. The partial answer stays, marked `STOPPED · NOT SAVED`. |
| D15 | One contract request | Digest topics should carry citation items for their recordings (§10). Until then there is a defined fallback. |

---

## 0. Global rules

1. **Tokens only.** Colours, type and durations come from `tokens.css`. The single addition is `--ai-w`, declared in
   `AiPanel.svelte` as `:global(:root) { --ai-w: 480px }` with `@media (max-width: 1279px) { :global(:root) { --ai-w: 420px } }`
   (U1 does not own `tokens.css`).
2. **Colour meanings unchanged** (sprint 6 §0.1). In this panel: `ink` / `ink-2` / `ink-3` for text, `line-faint` and
   `grid` for structure, `line` for hover and open, `state-select` for focus and the unread mark, `state-idle` only for the
   6 px armed square, `state-stale` for stale digests and used-up budgets, `state-fault` only per D10. **Never `state-tx`.**
3. **The two voices (D5).** Chrome labels: label font, uppercase, `--track-label`. Model text, transcript text,
   conversation titles and token names: `--font-read`, as written. Numbers, times and ids: `--font-data`, `tabular-nums`.
4. **Times.** Format every time in `America/New_York` with `Intl.DateTimeFormat("en-GB", { timeZone: "America/New_York",
   hour: "2-digit", minute: "2-digit", hourCycle: "h23" })`, adding `second: "2-digit"` for chip times. Chips show
   `14:03:12`; turn heads, spans and ruler labels show `14:03`; a span joins two times with an en dash, `14:03–14:41`.
   Counts use `en-US` grouping (`1,890`). Money is always 2 decimals (`$0.42`).
5. **Relative age**, one helper `agoText(seconds)`: under 60 s `JUST NOW`; under 60 min `4 MIN AGO`; under 24 h
   `1 H 12 MIN AGO`; else `2 D AGO`. Re-render it every 30 s.
6. **Glyphs** come from `Glyph.svelte` only (§9). The `noGlyphs` test must keep passing. `·`, `–`, `$`, `/` stay as typography.
7. **Reduced motion** (`prefers-reduced-motion: reduce`) makes every animation here an instant change. Each
   section gives its static replacement.
8. **Per device** (decision 73), all in `localStorage` inside try/catch, with the default on failure:
   `sdrviz.ai.tab` (`digest` | `ask`, default `digest`), `sdrviz.ai.window` (`1` | `3`, default `1`),
   `sdrviz.ai.conversation` (the open conversation id, or absent). The open/closed state is **not** remembered (opening
   the panel can spend money; it is a deliberate act), except through `?ai=`.

---

## 1. The bar control (U1: `ShellBar.svelte`, `lib/components/ai/AiChip.svelte`)

### 1.1 Desktop (≥ 900)
In `.hud-header__right`, after the system chips (and RECONNECTING / SOLO), insert: a 1 × 16 px `line-faint` rule with
8 px on each side, then the AI chip, then the clock and fullscreen as today.

The chip is a `<button class="chip ai-chip">`: height 24, padding `0 10px`, `--arm: 3px`, gap 6, min-width 44. Its text
is 600 12px/1 `--font-label`, tracking 0.12em, uppercase (it reads as a control, like the nav tabs, not as a readout).
It gets `aria-haspopup="dialog"`, `aria-expanded`, `aria-controls="ai-panel"`, `aria-keyshortcuts="A"`, and `title` = its
`aria-label`. It is unaffected by `compactChips` at ≤ 1440.

### 1.2 States (the first matching row wins)

| Condition | Lead mark (before the text) | Text | Chip kind | `aria-label` |
|---|---|---|---|---|
| Status not loaded yet | none | `AI` in `ink-3` | `nominal` | `AI panel (A): checking` |
| `GET /api/ai/status` failed | 6 px hollow square, 1 px `ink-3` | `AI` | `offline` | `AI panel (A): status unavailable` |
| An answer is streaming | the ticker (§8.2) | `AI` | `active` | `AI panel (A): answering` |
| `enabled: false`, `reason: "budget_exhausted"` | 6 px hollow square, 1 px `state-stale` | `AI LIMIT` | `degraded` | `AI panel (A): ` + the off sentence (§7) |
| `enabled: false`, any other reason | 6 px hollow square, 1 px `ink-3` | `AI OFF` | `offline` | `AI panel (A): ` + the off sentence |
| `enabled: true` | 6 px **filled** square, `state-idle` | `AI` | `nominal`, or `active` while the panel is open | `AI panel (A)` |

**Unread:** when an answer finishes (`done`) while the ASK thread is not on screen (panel closed, or open on DIGEST),
append a 5 × 5 px filled `state-select` square 6 px after the text, and add `, new answer` to the label. It clears when
the ASK thread becomes visible. It is a mark, not motion: it does not pulse.

Partial outages (only chat, or only digest, off or used up) leave the chip at `AI`; the tab concerned says so (§7).

### 1.3 Narrow bar (< 900)
In `.hud-header__phone`, **before** the short clock: a 44 × 44 `<button>` (same ARIA) drawing a 24 px chip of the same
kind, text 600 13px label font. The `AI LIMIT` / `AI OFF` words shorten to `AI` with the hollow square (the title keeps
the sentence). The unread square works as above. At 390 the row is mark, screen name, spacer, AI, clock, menu: it fits
(the screen name ellipsises first; give `.hud-screen-name` `min-width: 0; overflow: hidden; text-overflow: ellipsis`).

### 1.4 Opening and closing
- **Click / Enter / Space** on the chip toggles the panel.
- **A** toggles it from anywhere, under the HeaderNav guard (no Ctrl / Meta / Alt, not `defaultPrevented`, not while the
  target is in `input, textarea, select, [contenteditable]`). `A` is free: the nav uses Q to Y, Live Ops digits, `e`,
  `[` and `]`, the frequency page j, k, c and t, and fullscreen F.
- **Esc** closes the panel when it is open and no `[aria-modal="true"]` other than the phone sheet is open. If the
  conversation menu is open, Esc closes the menu first. The panel listens on `window` in the **capture** phase and,
  when it handles Esc, calls `preventDefault()` and `stopPropagation()`, so the page under it (Live Ops pane layer, map
  panel) does not also close.
- **`?ai=digest` / `?ai=ask`** on load opens the panel on that tab, for a wall display. It is not carried between routes;
  the panel simply stays open.
- **Focus.** On open, focus goes to the composer if the tab is ASK and chat is allowed, else to the selected tab button.
  On close, focus returns to the AI control that matches the current shell (chip or narrow button). When a chip link
  navigates on the phone (§5.5), focus goes to the new page's `main`.

---

## 2. The panel (U1: `lib/components/ai/AiPanel.svelte`, mounted once in `AppShell` and once in `PageShell`)

Only one shell renders at a time, so there is one panel. All state is in `lib/stores/ai.svelte.ts`; the component may
unmount when closed. **The panel's root is moved to `document.body`** by a small `portal` action in
`lib/components/ai/portal.ts`, so that it is never inside a transformed ancestor (`position: fixed` must be relative to the
window) and so that the phone sheet can make the shell `inert` without making itself inert.

### 2.1 Desktop anatomy (≥ 900)

```
 page keeps running underneath, clickable                     │◤ (bracket arms: top-left, bottom-left, 8 px, line)
┌ bar 36 ──────────────────────────────────────── [▪ AI] 14:12:07 ┐
│                                                  │ HEAD 40  [DIGEST][ASK]                     [x] │
│                                                  ├────────────────────────────────────────────────┤ 1 px grid
│  Live Ops tiles stay fully visible               │ TOOLBAR 40 (per tab)                           │
│  at 1920 and 1280                                ├────────────────────────────────────────────────┤ 1 px grid
│                                                  │ BODY  scrolls; padding 16 20 24                │
│                                                  │                                                │
│                                                  │                                                │
│                                                  ├────────────────────────────────────────────────┤
│                                                  │ CAPTION 28  AI summary of radio transcripts…   │
│                                                  ├────────────────────────────────────────────────┤
│                                                  │ COMPOSER (ASK only) 12 20                      │
└ footer 32: key-up strip never covered ─────────────┴────────────────────────────────────────────────┘
                                                     ◣                       --ai-w (480 / 420)
```

- Box: `position: fixed; top: var(--header-h); bottom: var(--status-h); right: 0; width: var(--ai-w); z-index: 24;`
  `display: flex; flex-direction: column; background: var(--bg-panel);`
  `box-shadow: inset 1px 0 0 var(--line-faint), -16px 0 32px rgb(0 0 0 / 0.45);`. z 24 is above the bar (20), the inspector
  (20), the footer (14) and the Live Ops layers (12), and below menus opened from the page (25) and `Modal` (50).
- Registration marks: two L brackets, 8 px arms, 1 px `line`, at the panel's top-left and bottom-left corners only
  (the panel is docked; its right edge is the window).
- `role="dialog"`, `aria-modal="false"`, `aria-label="AI"`, `id="ai-panel"`. No focus trap on desktop.
- **What it covers.** At 1920, Live Ops' bank (872) and half the pane stay visible; at 1280 the bank (672) stays fully
  visible and the pane is covered. On the Map it covers the map's own side panel; closing the AI panel shows it again.
  No page reflows. (A SHOULD for a later fix pass, through the orchestrator because U1 does not own `map.css`: shift
  `.mp-ctl`, `.mp-terms` and `.mp-cursor` by `var(--ai-inset, 0px)`, which the panel sets on `:root` to `--ai-w` while open.)

**Head (40):** padding `0 4px 0 20px`, a 1 px `grid` bottom rule, flex, `align-items: flex-end`.
- Tabs: the `.tabs` / `.tab` look with `--tabs-h: 32px`, `--chamfer: 6px`, tab padding `0 18px 0 14px`, text 600
  `--fs-12`, tracking 0.12em. `DIGEST`, `ASK`. The 2 px `ink` underline of the selected tab sits on the head's bottom rule.
  `role="tablist"` with `aria-label="AI"`; Left and Right move between tabs and select them; each body is `role="tabpanel"`.
- Right, vertically centred: the close button, 32 × 32, `Glyph close` 16, `ink-2`, hover `ink`, focus 1 px
  `state-select` inset; `aria-label="Close AI panel (Esc)"`.

**Toolbar (40):** padding `0 20px`, flex, `align-items: center`, gap 12, a 1 px `grid` bottom rule. Content per tab (§3.1, §4.1).

**Body:** `flex: 1; min-height: 0; overflow-y: auto; padding: 16px 20px 24px; scrollbar-width: thin;`
`scrollbar-color: var(--line-faint) transparent; scrollbar-gutter: stable`.

**Caption (28):** the standing label, exact text: `AI summary of radio transcripts: may be wrong. Listen to the cited audio.`
400 `--fs-11`/28px `--font-read`, sentence case, `ink-3`, padding `0 20px`, a 1 px `grid` top rule, one line with an
ellipsis (`title` holds the full text). On DIGEST it is the panel's last row. On ASK it sits between the thread and the
composer. It is never hidden, in any state.

### 2.2 Phone anatomy (< 900)

```
┌ HEAD 44 ─────────────────────────────────────┐   position: fixed; inset: 0; z-index: 40
│ [DIGEST][ASK]                          [ x ] │   tabs 44 tall; close 44 x 44
├ TOOLBAR 44 (sticky) ─────────────────────────┤
│ BODY scrolls, padding 16                     │
│                                              │
├ CAPTION 28 ──────────────────────────────────┤
│ COMPOSER (ASK) 8 16 (8 + safe area)          │   pinned to the visual viewport's bottom
└──────────────────────────────────────────────┘
```

- `position: fixed; inset: 0 0 auto 0; height: var(--ai-vh, 100dvh); z-index: 40; background: var(--bg-void)`, flex column.
  It covers the bar and the footer. The store sets `--ai-vh` from `window.visualViewport.height` on its `resize` event
  while the sheet is open, so the composer rides above the on-screen keyboard.
- Head 44: tabs with `--tabs-h: 44px`, padding-left 16; close 44 × 44 with `Glyph close` 16.
- `role="dialog"`, `aria-modal="true"`. Everything else in the app (`.pg`, `.hud-stage`) gets `inert` while it is open.
  Focus is trapped in the sheet.
- Opening pushes one history entry (`history.pushState({ aiSheet: true }, "")`). Back pops it and closes the sheet;
  closing by button or Esc calls `history.back()` once if the entry is still on top.
- Sizes on the phone: toolbar 44, controls 44 tall, chips 32 tall when in rows and 24 inline (with the coarse 44 px hit
  area already in `controls.css`), body text as desktop (`--fs-13` = 16 px, above the floor).

### 2.3 Motion
- **Open, desktop:** the panel goes from `opacity: 0; transform: translateX(16px)` to rest over `--t-commit` (250 ms)
  `--ease-instrument`. The left hairline draws top to bottom in the same 250 ms (a `::before` 1 px line, `scaleY` 0 to 1,
  `transform-origin: top`). The head, toolbar and body fade in over `--t-flash` with an 80 ms delay.
- **Open, phone:** from `opacity: 0; transform: translateY(24px)` over 250 ms `--ease-instrument`.
- **Close:** opacity to 0 and 8 px of travel over `--t-flash` (120 ms) `--ease-in-out`, then hidden.
- **Tab switch:** the body cross-fades over `--t-micro`. Nothing slides.
- Reduced motion: open and close are instant.

---

## 3. DIGEST tab (U1: `lib/components/ai/DigestTab.svelte`, `SpanRuler.svelte`)

### 3.1 Toolbar
```
[1H][3H]  13:12–14:12                       4 MIN AGO   [REFRESH]
```
- **Window switch:** two `.chip[data-chip="filter"]` buttons, 28 tall (44 on the phone), text `1H`, `3H`, in
  `role="radiogroup" aria-label="Digest window"`, each `role="radio"` with `aria-checked`. Left and Right move and
  choose. The choice is remembered (`sdrviz.ai.window`). Switching shows that window's cached digest at once (the store
  keeps one per window), then runs the refresh rule (§3.5).
- **Span:** `since–until` of the shown digest, 400 `--fs-11` mono `ink-3`; `—` before any digest.
- **Age** (right-aligned, `margin-left: auto`): `agoText(age_s + seconds since the response arrived)`, 400 `--fs-11` mono,
  uppercase. `ink-2` when `fresh: true`. When `fresh: false`: `state-stale`, followed by a `STALE` tag (500 `--fs-11` label,
  `state-stale`, 6 px gap). While a `POST` runs: the word `GENERATING` in `ink-2` plus the ticker (§8.2) replaces the age.
  `title`: `GENERATED 14:08:12 · claude-opus-5-5` (the model id stays lowercase, mono).
- **REFRESH:** `Button sm`. It is disabled while a `POST` for this window runs, and when digest is off or used up (§7).
  When a `POST` returns the digest already shown (same `id`), the age reads `UP TO DATE` in `ink` for 1.2 s.

### 3.2 Body anatomy (state `done`)

```
 Slow order near CP Landover; two MARC holds at Union Station          headline
 1,890 TX · 1,210 USED · 41 NOISE DROPPED · 0 OMITTED · 3 PENDING      stats
 About 1 in 10 transmissions too garbled to use.                       quality note

 ├──────┬──────┬──────┬──────┤   13:12      13:42      14:12           span ruler
   ━━━━━━━        ━━                                                   topic 01, 02 lanes
             ━━━━━━━━━━━━━━━━━

 01  Slow order near CP Landover
     K TOWER · CETC 9      13:24–13:41      ▪▪▫ MED
     Dispatcher issued a 30 mph slow order between ... (summary)
     [▶ 13:24:07 | K TOWER] [▶ 13:31:55 | K TOWER] [+3 MORE]
 ─────────────────────────────────────────────────────────────
 02  ...

 TRAFFIC · LAST 1 H
 K TOWER        [██████████████          ]   600 TX · 55 MIN
 CETC 9         [██████                  ]   210 TX · 18 MIN

 GENERATED 14:08 · claude-opus-5-5
```

| Element | Spec |
|---|---|
| Headline | 500 `--fs-15`/1.35 read, `ink`, sentence case, as written. Margin-bottom 8. |
| Stats | One line, wraps on `·`. Numbers 400 `--fs-11` mono `ink-2`, words 500 `--fs-11` label `ink-3`: `{transmissions} TX · {used} USED · {noise} NOISE DROPPED · {omitted} OMITTED`, then ` · {pending} PENDING` only when `pending > 0`. `title` on `OMITTED`: `Oldest transmissions left out to fit the model's input`. |
| Quality note | 400 `--fs-12`/1.4 read `ink-3`, margin-top 6. Omitted when empty. |
| Span ruler | §3.3. Margin 16 above and below. |
| Topics | An `<ol>`, no markers. Each `<li>` is a grid `32px minmax(0,1fr)`, padding 16 0, a 1 px `grid` rule between topics. |
| Index | `01`, `02`: 400 `--fs-11` mono `ink-3`, aligned to the title's first baseline. |
| Title | 600 `--fs-13`/1.3 read, `ink`, sentence case. |
| Meta row | Margin-top 6, flex-wrap, column gap 16. (a) Frequencies: each label as a link to `/frequency/<id>` (500 `--fs-11` label, uppercase, `ink-2`, 1 px `line-faint` underline with a 3 px offset, hover `ink`), joined by ` · `. Labels come from `stats.by_frequency[].label` by `freq`, else the id uppercased. (b) Span `first_at–last_at`, 400 `--fs-11` mono `ink-2`. (c) Confidence (§3.4). |
| Summary | 400 `--fs-12`/1.5 read `ink`, margin-top 8, through the plain-text renderer (§6). |
| Recording chips | Margin-top 10, flex-wrap, gap 6. At most 6 chips, then a `+N MORE` text button (500 `--fs-11` label `ink-2`) that shows the rest. Chips per §5, in the 24 px row size (32 on the phone). |
| Traffic | Head `TRAFFIC · LAST 1 H` (or `3 H`) as `.t-micro`, margin-top 24, then up to 8 rows from `stats.by_frequency` in the given order and `+N MORE`. Row 24 tall, grid `120px minmax(0,1fr) 128px`, gap 12: label (500 `--fs-11` label `ink-2`, ellipsis, links to `/frequency/<id>`); bar (height 8, 1 px inset `line-faint`, fill `rgb(156 201 214 / 0.08)` from the left, width `airtime_s / max airtime_s`, minimum 2 px; brief §9.3 "top talkers"); readout `600 TX · 55 MIN` (400 `--fs-11` mono `ink-3`, right-aligned; airtime rounded to whole minutes, `<1 MIN` under 60 s). |
| Foot | `.t-micro` `GENERATED 14:08 · ` + the model id in mono lowercase, margin-top 20. |

### 3.3 Span ruler (`SpanRuler.svelte`, inline SVG, `width: 100%`)
It shows *when* each topic was discussed inside the window. It is honest about what it knows: topic spans only. It
does not label gaps "quiet", because a gap between topics is not proof of silence.
- Height `16 + 5 × lanes` px; lanes = number of topics, at most 8 (topics past 8 are not drawn).
- Axis: a 1 px `line-faint` baseline at y = 0.5. Ticks 4 px down, `line-faint`, every 15 min (1 H) or 30 min (3 H),
  aligned to clock quarters or halves. Labels 400 `--fs-11` mono `ink-3` under the axis at `since`, the middle tick and `until`
  (start-, middle- and end-anchored), `14:12` format.
- Lane i (0-based) at y = 20 + 5i: a 2 px tall `ink-2` bar from `first_at` to `last_at`, clamped to the window, minimum 2 px wide.
- Hover or focus on topic i (its `<li>`): its bar is `state-select`, the others `ink-3`, over `--t-micro`.
- `role="img"`, `aria-label="When topics were discussed: 01 13:24 to 13:41, 02 …"`.
- With no topics (quiet), only the axis and its labels draw. Empty is a valid measurement (brief §8.7).

### 3.4 Confidence mark
Three 6 × 6 squares with a 2 px gap: filled `ink-2` for the level (low 1, medium 2, high 3), the rest as 1 px inset
`line-faint` outlines. Then 6 px and `LOW` / `MED` / `HIGH` (500 `--fs-11` label `ink-3`). `role="img"`,
`aria-label="Confidence medium"`. The squares are CSS boxes, not characters.

### 3.5 Refresh behaviour (store; this is decision 87 and architecture §7, made exact)
1. Opening the panel on DIGEST, switching to DIGEST, or switching window: `GET /api/ai/digest?window=N` (it never calls
   Claude), showing the result at once, then `POST /api/ai/digest {window: N}` unless digest is off or used up (§7).
2. While the panel is open on DIGEST **and** `document.visibilityState === "visible"`, a `POST` every
   `status.fresh_min` minutes (default 15), timed from the last `POST` that finished.
3. On `visibilitychange` to visible with the panel open on DIGEST: a `POST` if the last finished `POST` is older than `fresh_min`.
4. REFRESH: a `POST` now.
5. Never more than one `POST` in flight per window from this browser. Closing the panel or hiding the tab cancels
   the timer. An in-flight `POST` is left to finish (the server is single-flight; aborting saves nothing) and its result is cached.
6. A `POST` can take up to about 60 s: use a 90 s client timeout, then treat it as a failure (§3.6).

### 3.6 States

| State | When | Body | Toolbar |
|---|---|---|---|
| **Loading** | First `GET` pending, nothing cached | One `.t-micro` line `READING DIGEST`, `ink-2`, with the ticker; nothing else | Span `—`, age `—`, REFRESH disabled |
| **Generating, nothing to show** | `GET` gave 404 `no_digest`; `POST` running | Block (§3.7): `GENERATING DIGEST` / `Reading the last hour of transcripts. This can take up to a minute.` (`3 hours` for 3H). The sweep (§8.3) runs under the toolbar. | Age `GENERATING` + ticker |
| **Generating, over a digest** | `POST` running, a digest shown | The shown digest unchanged, with the sweep under the toolbar | Age `GENERATING` + ticker |
| **Done** | `state: "done"` | §3.2 | Age, REFRESH |
| **Quiet** | `state: "quiet"` | The headline (as sent, `Quiet: N usable transmissions`) in `ink-2`; stats; the span ruler with its axis only; then `Fewer than 3 usable transmissions in this window, so there is nothing to summarise.` (400 `--fs-12` read `ink-3`); the traffic section if `by_frequency` has rows | Age, REFRESH |
| **Failed, over a digest** | `POST` failed (network, 5xx, timeout, or `state: "failed"`) and a digest is shown | Notice band (§3.7) with a `state-fault` rule: `Could not refresh the digest. Showing the one from 13:52.` Then the digest, its age in `state-stale` + `STALE` | REFRESH enabled |
| **Failed, nothing to show** | Same, no digest | Block: `DIGEST UNAVAILABLE` / `The AI service did not answer. Try REFRESH in a minute.` | REFRESH enabled |
| **No digest yet, AI off** | 404 `no_digest` and digest off or used up | Block: `NO DIGEST YET` / the digest off sentence (§7) | REFRESH disabled |
| **AI off or used up, over a digest** | `GET` returned one; digest off or used up (status, or a 503 from `POST`) | Notice band with a `line-faint` rule: the digest off sentence + ` Showing the last digest, from 13:52.` Then the digest (stale marking as its `fresh` says) | REFRESH disabled, `title` = the sentence |
| **Status unknown** | `GET /api/ai/status` failed | Run rule 1 anyway (`GET` works without AI); a `POST` that fails falls into the Failed rows | as the row reached |

A new digest (a new `id`) arriving while visible: topics build on (§8.4) and a polite announcement (§8.5).

### 3.7 Blocks and notice bands (shared with ASK)
- **Block** (a state that replaces the body): left-aligned, padding-top 24. Title `.t-panel` (`ink-2`), then 8 px, then
  the sentence in 400 `--fs-12`/1.5 read `ink-3`, max 40ch, then an optional action row 16 px below. No bracket box (the
  panel is already the frame). Never red.
- **Notice band** (a sentence over content): margin-bottom 16, padding `8px 0 8px 12px`, a 2 px left rule
  (`line-faint` for calm, `state-fault` per D10), text 400 `--fs-12`/1.45 read, `ink` (fault) or `ink-2` (calm), plus an
  optional `Button sm` 8 px below.

---

## 4. ASK tab (U1: `AskTab.svelte`, `Thread.svelte`, `Composer.svelte`, `ConversationMenu.svelte`)

### 4.1 Toolbar and the conversation list
```
[ Slow orders near Landover today          v ]                       [NEW]
```
- **Picker** (`flex: 1; min-width: 0`): a `<button aria-haspopup="listbox" aria-expanded>` showing the open
  conversation's title (500 `--fs-12` read, `ink`, ellipsis) and `Glyph chevron-down` 12 `ink-2`. With no open
  conversation: `NEW CONVERSATION` (500 `--fs-11` label `ink-2`).
- **NEW:** `Button sm`, text `NEW`, `title="New conversation"`. It clears the thread (`conversation_id = null`), forgets
  `sdrviz.ai.conversation`, keeps any draft, and focuses the composer. It is disabled while an answer streams.
- **Menu** (`GET /api/ai/conversations` each time it opens): absolute under the toolbar, `left: 12px; right: 12px`,
  `bg-raised`, `.br br--line` brackets, z 2 within the panel, max height 8 rows, then it scrolls. `role="listbox"`.
  - Head row 28: `CONVERSATIONS` (`.t-micro`) and on the right `KEPT 30 DAYS · THIS BROWSER` (`.t-micro`).
  - Rows 44 (48 on the phone), padding `0 4px 0 12px`, `role="option"`, `aria-selected` on the open one, which also gets
    `ink` text and a 2 px `state-select` inset bar on the left. Columns: title (500 `--fs-12` read `ink-2`, ellipsis,
    flex), meta `12 TURNS · 2 H AGO` (400 `--fs-11` mono `ink-3`, from `turns` and `updated_at`), then a 32 × 32
    delete button (`Glyph close` 12, `ink-3`, hover `ink`, `aria-label="Delete conversation"`).
  - Delete asks inline: the row becomes `DELETE THIS CONVERSATION?` (500 `--fs-11` label `ink`) + `Button sm DELETE` +
    `Button sm KEEP` (focus on KEEP). DELETE calls `DELETE /api/ai/conversations/{id}`; the row collapses (height to 0
    over `--t-commit`). If it was the open one, the thread clears as NEW.
  - Empty list: one row `NO CONVERSATIONS YET`, `ink-3`. A failed list: `CONVERSATIONS UNAVAILABLE`, `ink-2`.
  - Keys: Up and Down (wrap), Home, End, Enter opens, Delete or Backspace starts the delete confirm, Esc closes the
    menu, Tab closes it. Focus returns to the picker. A click outside closes it.
  - Opening a row: `GET /api/ai/conversations/{id}`, render the messages with their stored `citations`, remember the id,
    scroll to the bottom. A 404: `That conversation is gone (they are kept 30 days).` as a calm notice band, then the NEW state.
- If chat is not allowed or is off (§7), the picker and NEW are hidden and the toolbar shows nothing.

### 4.2 The thread
An `<ol class="ai-thread" aria-label="Conversation">`, one `<li>` per turn, 20 px between turns, left-aligned and full
width. There are no bubbles and no avatars: it is a log, as the transcripts are.

| Part | Spec |
|---|---|
| Turn head | 20 tall: `YOU` or `AI` (500 `--fs-11` label `ink-3`, `--track-label`), 8 px, the time `14:03` (400 `--fs-11` mono `ink-3`) |
| User text | 400 `--fs-13`/1.5 read `ink-2`, `white-space: pre-wrap`, `overflow-wrap: anywhere`, padding-left 12, a 1 px `line-faint` left rule. Never rendered through §6: it is shown exactly as typed. |
| Answer text | §6, 400 `--fs-13`, line-height 26 px, `ink`. |
| Caret | While text streams: a 2 × 14 px `line` bar inline after the last character, `vertical-align: -2px`. Static, never blinking. Removed on `done` or `error`. |
| Status line | §4.3 |
| Turn foot | After `done`, margin-top 8, `.t-micro` `ink-3`, joined by ` · `: `3 SOURCES` (the count of verified citation items; omitted at 0); `$0.11` (`cost_usd`, mono, **admins only**); a stop note when `stop_reason` is `max_steps` (`STOPPED AT THE 8-STEP LIMIT: THE ANSWER MAY BE INCOMPLETE`) or `max_cost` (`STOPPED AT THE $0.50 LIMIT FOR ONE QUESTION`), shown in `ink-2`. |
| Failed turn | The user text keeps its place with a `NOT SAVED` tag (500 `--fs-11` label `ink-3`) after the time. Any partial answer text stays in `ink-3`. The error (§4.5) follows as a notice band. The failed text is put back into the composer if the composer is empty. |
| Stopped turn | As a failed turn, with the foot `STOPPED · NOT SAVED` and no notice band. |
| Restarted | When `start.restarted` is `true`: a notice band before the user's turn, `line-faint`: `Started a new conversation: the AI model or its instructions changed since the last one.` |

**Scrolling.** While streaming, the thread follows the bottom only if the user was within 48 px of it when the delta
arrived. Otherwise a `NEW TEXT` chip (a `chip` 24 tall, `Glyph arrow-down` 12 + `NEW TEXT`, centred 12 px above the
caption, `bg-raised`) appears and scrolls to the bottom when clicked. Opening the panel or a conversation scrolls to the bottom.

**Empty thread** (no conversation open): a block, `ASK ABOUT THE RADIO` / `Answers come from the transcripts, traffic
counts, the channel map and live trains, and cite the recordings they used.`, then four example rows. Each row is a
`<button>` 40 tall (48 on the phone), full width, left-aligned, a 1 px `grid` bottom rule, `Glyph arrow-right` 12
`ink-3`, 10 px, the text in 400 `--fs-12` read `ink-2` (hover `ink`):
1. `What was said on K TOWER in the last hour?`
2. `Were any slow orders or speed restrictions given today?`
3. `Which frequency was busiest this morning?`
4. `Where is Amtrak 2216 right now?`
A click puts the text in the composer and focuses it. **It does not send** (a question spends money; the user sends it).

### 4.3 The status line (tool progress)
One line at the bottom of the streaming answer, margin-top 8, height 20: the ticker (§8.2), 8 px, the label in 500
`--fs-11` label `ink-2`, `--track-label`.
- From the moment SEND is pressed until the first event: `WORKING`.
- On `status`: the server's `label` as sent (`SEARCHING TRANSCRIPTS`, `COUNTING TRAFFIC` …). The old label fades out
  and the new one fades in over `--t-micro`. There is only ever one line.
- On a `text` delta: the line hides (the caret shows instead). A later `status` shows it again.
- On `citations`, `done` or `error`: removed.

### 4.4 The composer
```
┌──────────────────────────────────────────────────┐ [SEND]
│ Ask about what was said on the radio             │
└──────────────────────────────────────────────────┘
ENTER SENDS · SHIFT+ENTER NEW LINE                  1,834 / 2,000
```
- Padding `12px 20px` (phone `8px 16px calc(8px + env(safe-area-inset-bottom))`), a 1 px `grid` top rule. A grid
  `minmax(0,1fr) auto`, gap 8, `align-items: end`.
- `<textarea>`: `aria-label="Question for the AI"`, placeholder as drawn, `maxlength="2000"`, 1 row growing to 6
  (min 40, max 6 lines, then it scrolls), 400 `--fs-13`/1.45 read `ink`, padding `8px 10px`, `bg-void`, a 1 px inset
  `line-faint` frame, `line` on focus, no radius. The draft is kept in the store while the panel is closed or the route changes.
- **SEND:** `Button sm primary`, 32 tall (44 on the phone). Disabled when the trimmed text is empty.
- **Keys:** with a fine pointer, Enter sends and Shift+Enter is a new line. With `(pointer: coarse)`, Enter is a new
  line and only SEND sends. IME composition (`event.isComposing`) never sends.
- **While streaming:** the textarea is `readonly` with `aria-disabled="true"` (not `disabled`, so focus stays) and text
  `ink-3`; SEND becomes `STOP` (`Button sm`, not primary). STOP aborts the `fetch` (an `AbortController`); the turn
  becomes a stopped turn (§4.2).
- **Hint row:** margin-top 6. Left: `ENTER SENDS · SHIFT+ENTER NEW LINE` (`.t-micro`), hidden on coarse pointers. Right:
  the counter, only from 1,800 characters: `1,834 / 2,000`, 400 `--fs-11` mono, `ink-2`, `ink` at 2,000.
- Replaced by a block when chat is not allowed or is off (§7), and by the full notice (§4.5) when the conversation is full.

### 4.5 Error and limit sentences (exact; D10 decides the rule colour)
Pre-stream codes come as JSON `{detail, code}` with the HTTP status; in-stream codes come in the `error` event.

| Code | Rule | Sentence | Action |
|---|---|---|---|
| 503 `ai_off` | calm | the chat off sentence (§7), after re-reading `/api/ai/status` | the composer becomes the off block |
| 503 `budget_exhausted` | calm | `Today's chat budget is used up, back at 00:00.` (time from `spend.resets_at` when present, else `00:00`) | composer becomes the off block until the status changes |
| 403 `chat_not_allowed` | calm | `Chat is for admins on this server.` | composer becomes the off block |
| 429 `rate_limited` | calm | `That is 20 questions this hour from this browser. Try again in 12 min.` (minutes = `ceil(Retry-After / 60)`) | none; Enter resends later |
| 409 `busy` | calm | `One question at a time: an answer is still running for this browser.` | none |
| 409 `conversation_full` | calm | `This conversation has reached 30 questions. Start a new one to keep asking.` | `Button sm primary NEW CONVERSATION`: NEW, keeping the draft |
| 404 `not_found` | calm | `That conversation is gone (they are kept 30 days).` | as NEW, keeping the draft |
| 422 | calm | `A question is 1 to 2,000 characters.` | none |
| `refused` | calm | `The AI declined to answer that. Nothing was saved. Try asking another way.` | none |
| `bad_api_key` | calm | `AI is off: the server's API key was refused.` | re-read status; the composer becomes the off block |
| `upstream_busy` | fault | `The AI service is busy. Nothing was saved. Try again in a minute.` | none (the text is back in the composer) |
| `upstream_error` | fault | `The AI service failed partway through. Nothing was saved. Try again.` | none |
| `truncated` | fault | `The answer was cut off before it finished. Nothing was saved. Try again.` | none |
| network, 5xx, a stream that ends with neither `done` nor `error` | fault | `Could not reach the AI service. Nothing was saved. Try again.` | none |

A conversation the store already knows has 30 turns shows the `conversation_full` notice in place of the composer
before anything is sent.

### 4.6 SSE to screen (the store's job)

| Event | Screen |
|---|---|
| (request sent) | the user turn appears; an AI turn starts with status `WORKING`; the chip goes to answering |
| `start` | adopt `conversation_id`, remember it; the picker shows `title`; `restarted` adds the notice (§4.2) |
| `status` | the status line takes `label` |
| `text` | append `delta`; re-render the answer at most once per animation frame (§6.3) |
| `citations` | fill the chips (§5.2); a chip whose id is not in `items` is unverified |
| `done` | caret and status go; the turn foot appears; the chip leaves answering (the unread rule, §1.2); the conversation list is stale (re-read on next open) |
| `error` | the turn becomes a failed turn with the §4.5 sentence |
| `: ping` | nothing |

---

## 5. The recording chip (U1: `lib/components/ai/RecordingChip.svelte`)

One component for chat citations and digest recordings.

### 5.1 Anatomy
```
 ┌──────────────────────────────┐
 [ ▶ 14:03:12 │ K TOWER ]         one bracket (.chip::before, --arm 3px)
   └ play ──┘   └ link ┘
```
- `display: inline-flex; align-items: baseline; vertical-align: baseline; height: 22px; line-height: 22px;`
  `padding: 0 8px; margin: 0 2px; --arm: 3px`. In digest rows (not inline) it is 24 tall, 32 on the phone.
- **Play** (`<button>`): `Glyph play` 10, 6 px, the time `14:03:12` (400 `--fs-11` mono `ink`).
  `aria-label="Play 14:03:12 on K TOWER"`.
- A 1 × 12 px `line-faint` separator, 6 px on each side.
- **Link** (`<a href="/frequency/<freq>?at=<utc ISO>">`, through `followLink`): the label (500 `--fs-11` label,
  uppercase, tracking 0.06em, `ink-2`, `max-width: 112px`, ellipsis). Hover: `ink` and the bracket goes to `line`.
  `aria-label="Open K TOWER at 14:03:12"`. `utc ISO` is `new Date(time).toISOString()`; the frequency page's `?at=`
  selects the row within 2 s.
- Never orange (playback is ink, as on the frequency page).

### 5.2 States

| State | When | Look | Interactive |
|---|---|---|---|
| Pending | inside a streaming answer, before `citations` | `REC 41207` (mono `ink-3`), the bracket replaced by a 1 px **dashed** `line-faint` outline (the "provisional" geometry from sprint 6 E.2) | no (`<span>`) |
| Verified | `verified: true` | as §5.1. Filling from pending: the text fades in over `--t-micro` | play and link |
| Unverified | `verified: false`, or an id missing from `items` | the time and label if the item has them, else `REC 999999`; `ink-3`, `text-decoration: line-through 1px var(--ink-3)`; the bracket as a 1 px dotted `state-stale` outline; no play glyph | no. A `<span tabindex="0">` with `title` and `aria-label` `Unverified citation: recording 999999 was not among what the AI read. It may be wrong.` |
| Playing | the shared player is on this id | play becomes `Glyph pause` 10; the bracket is `line`; a 1 px `ink` progress line along the chip's inner bottom edge, width = position / duration | play pauses, link as before |
| Loading | player status `loading` | the play glyph is drawn as a dashed outline (the LogRow look), `line` | yes |
| Audio unavailable | the player failed this id, or the browser cannot play Ogg Opus | a dashed `state-stale` play glyph; `title="Audio unavailable (audio is kept 90 days)"`, or `This browser cannot play Ogg Opus` | play retries; link works |

### 5.3 Playing
Use the existing singleton `player` from `screens/frequency/player.svelte.ts` (import it; do not change it). One clip
plays at a time across the whole app, the corner mute applies and live audio ducks, all as on the frequency page.
`player.toggle(clip, label)`, where `clip` is a `Recording` built by `citationClip(item)` in
`lib/components/ai/clip.ts`: `{ id, frequency_id: item.freq, audio_url: api.recordings.audioUrl(id), duration_s: 0,
started_at: item.time, audio_state: "ok" }`, with the other fields at neutral defaults. The duration arrives with the file's
metadata. Playback does not stop when the panel closes; it stops on the next clip, or as the player already does.

### 5.4 In the thread
Markers `[rec:41207]` become chips where they stand in the text (§6). A bracket with several ids (`[rec:41207, rec:41213]`
or `[rec:41207, 41213]`) becomes one chip per id, side by side.

### 5.5 Navigation from a link half
Desktop: the panel stays open and the page changes under it. Phone: the sheet closes (by `history.back()` first, then
`router.go`), because the user must see the page they asked for.

---

## 6. Answer text rendering (U1: `lib/components/ai/answer.ts` + `AnswerText.svelte`; `citations.test.ts`)

Model text and digest summaries are untrusted (decision 84: they can carry words from the air). They are rendered as
**Svelte text nodes only**. `{@html}`, `innerHTML` and Markdown libraries are forbidden in `lib/components/ai/` (the
test greps for `{@html` and `innerHTML`).

### 6.1 What is allowed
`parseAnswer(text): Block[]`, a pure function:
1. Normalise line ends to `\n`. Split into blocks on one or more blank lines.
2. A block whose lines all start with `- `, `* ` or `+ ` (after up to 3 spaces) is an **unordered list**, one item per
   line. Lines starting with `1. ` / `1) ` (any number) make an **ordered list**. One level: deeper indents join the
   item above as text.
3. Any other block is a **paragraph**. Single newlines inside it stay as line breaks (`white-space: pre-wrap`).
4. Inside text, a **citation marker** is `/\[rec:\s*(\d+)((?:\s*,\s*(?:rec:)?\s*\d+)*)\]/g`. It becomes chip segments.
   Everything else is a text segment.

### 6.2 What is stripped (shown as plain text without the markup)
- `**x**`, `__x__`, `*x*`, `_x_` become `x`. There is **no bold and no italic**: emphasis in this app is position and
  ink, and the model cannot shout.
- Leading `#` to `######` and the space after them are removed, and the line becomes a paragraph.
- Backticks are removed. A fenced block's fence lines are dropped and its lines are kept as a paragraph.
- `[text](url)` becomes `text (url)`. A bare URL stays text. **No link from model text is ever clickable**: an injected
  transmission must not be able to put a link in front of the user.
- Table pipes and `>` quote markers stay as typed (they are rare and harmless as text).

### 6.3 Look
- Paragraph: 400 `--fs-13` read, line-height 26 px, `ink`, 10 px between blocks.
- Lists: `padding-left: 20px`, 4 px between items. An unordered marker is a 6 × 1 px `ink-3` dash drawn by `::before`
  at the x-height (no bullet characters). An ordered marker is `1.` in 400 `--fs-11` mono `ink-3`, right-aligned in the
  20 px.
- Monochrome: no colour on numbers, times, train ids or quotes. The chips are the only interactive things in an answer.
- Streaming: a marker cut off at the end of the buffer (`[`, `[rec`, `[rec:412`) is held back from display until it
  closes or the text reaches 40 characters past the `[`, so no half-marker flashes as text.

### 6.4 Tests (`citations.test.ts`, MUST)
Paragraphs and both list kinds; `**` stripped; a heading line; a Markdown link shown as text with no `<a>`; `<script>`
and `<img onerror>` in model text render as visible text; a single marker, a double marker in both forms, a marker
next to punctuation; an unverified id; a marker split across two deltas renders no half-marker; text with no markers is
unchanged.

---

## 7. AI off, partially off, and the sentences

The store reads `GET /api/ai/status` on app start (after the session), on every panel open, after any `ai_off`,
`budget_exhausted` or `bad_api_key`, every 60 s while the panel is open, every 5 min while it is closed, and on
`visibilitychange` to visible. A failed read keeps the last good status and sets the chip's "unavailable" row.

| Reason | Off sentence (exact) |
|---|---|
| `no_api_key` | `AI is off: no API key on the server.` |
| `bad_api_key` | `AI is off: the server's API key was refused.` |
| `budget_zero` | `AI is off: its daily budget is set to $0.` |
| `budget_exhausted` (top level) | `Today's AI budget is used up, back at 00:00.` |
| `chat_reason: budget_exhausted` | `Today's chat budget is used up, back at 00:00.` |
| `digest_reason: budget_exhausted` | `Today's digest budget is used up, back at 00:00.` |
| `chat_reason: viewers_off` | `Chat is for admins on this server.` |
| `chat_reason` / `digest_reason` `budget_zero` | `Chat is off on this server.` / `Digest is off on this server.` |

The time is `resets_at` formatted `HH:MM` when `spend` is present (admins), else `00:00`.

- **ASK, chat not available** (`chat: false`): the toolbar is empty; the body is a block with title `AI OFF`, or `ADMIN
  ONLY` for `viewers_off`, or `LIMIT REACHED` for a used-up budget, and the sentence; no composer. An open thread
  stays readable above the block if one was loaded. For admins with `no_api_key`, `bad_api_key` or `budget_zero`, the
  action row has `AI ACCESS` + `Glyph chevron-right` 12 as a link to `/settings`.
- **DIGEST, digest not available** (`digest: false`): §3.6, the "AI off" rows. The last digest stays readable (decision 88).
- Never red. AI being off is a setting, not a fault.

---

## 8. Motion and accessibility

### 8.1 Motion budget
The panel is still when idle. Continuous motion exists only while work is in progress: the ticker (chat) and the sweep
(digest). Nothing pulses, blinks or glows. There is no typing effect: the stream itself is the motion.

### 8.2 The ticker (`Ticker.svelte`)
Three 3 × 3 px squares, 2 px apart. One is lit `ink` and the others are `line-faint`. The lit one steps left to right
every `--t-tick` (240 ms), `steps(1)`. In the bar chip it replaces the armed square. `aria-hidden="true"`. Reduced
motion: all three `ink-2`, static.

### 8.3 The sweep (digest generating)
A 1 px line on the toolbar's bottom edge: a segment 25% wide, `line` at 60% opacity, crossing left to right in
`--t-ping` (1200 ms) linear, repeating while the `POST` runs. Reduced motion: a static 1 px dashed `line-faint` line
(`--dash-measure`).

### 8.4 Build-on of a new digest
Only when a new `id` arrives while the panel is visible. Topics fade in and rise 4 px over `--t-commit`, with 60 ms
stagger (at most 6 staggered; the rest come with the sixth). The span-ruler bars draw left to right over 250 ms. Stats
numbers count from the old values to the new over `--t-build` (600 ms) in `steps(12)`, `tabular-nums`, so nothing
jitters. Reduced motion: instant.

### 8.5 Live regions and ARIA (MUST)
| Where | How |
|---|---|
| Status line | A visually hidden `role="status"` (polite) node in the panel receives each **new** label once (`Searching transcripts`), sentence case. Not the deltas. |
| Streaming answer | The answer `<li>` has `aria-busy="true"` while streaming. It is not a live region: no screen reader reads a stream token by token. |
| Answer done | The same polite node: `Answer ready, 3 sources.` (or `Answer ready.`). Focus stays in the composer. |
| Fault errors (§4.5 fault rows, §3.6 failed rows) | `role="alert"` on the notice band |
| Calm notices and off blocks | `role="status"` |
| New digest | Polite: `Digest updated: ` + the headline. Only after a REFRESH press or a new `id` while visible, never on the first load. |
| Chip | `aria-expanded`, `aria-controls`, the state in `aria-label` (§1.2) |
| Tabs, radiogroup, listbox | Real roles with arrow keys (§2.1, §3.1, §4.1) |
| Focus ring | 1 px `state-select`, offset −3 px on chips and buttons, as the rest of the app |
| Contrast | No text below `ink-3` on `bg-panel` or `bg-void`; `ink-3` is never used inside a wash |

---

## 9. Glyphs

**No new glyphs.** The panel and the card use the existing set (sprint 6 B.6):

| Glyph | Size | Where |
|---|---|---|
| `close` | 16 | panel close; 12 for conversation delete |
| `play`, `pause` | 10 | recording chips |
| `chevron-down` | 12 | conversation picker |
| `chevron-right` | 12 | `AI ACCESS` link, `MCP SETUP GUIDE`, `AI API DOCS` |
| `arrow-right` | 12 | example question rows |
| `arrow-down` | 12 | the `NEW TEXT` chip |

The armed, hollow and unread squares, the ticker, the confidence squares and the list dash are CSS boxes, not
glyphs. They are not characters, so the `noGlyphs` test is unaffected.

---

## 10. Contract request to the PM (D15)

`GET`/`POST /api/ai/digest` topics carry `recording_ids` only. A chip needs a time and a label to be read, and a
time to link with `?at=`. **Request:** add `topics[].recordings: [{"id", "time", "freq", "label"}]` (the citation item
shape without `verified`), in `recording_ids` order. The server already holds these rows when it builds the input.

Until it exists, U1 builds the chip from `recording_ids` like this: `REC 41207` (mono `ink`) on the play half,
playable by id; the link half shows the topic's frequency label and links to `/frequency/<id>` (no `?at=`) only when
the topic has exactly one `frequency_ids` entry, and is left out otherwise. The component takes either shape, so
nothing changes when the field lands.

---

## 11. Settings, AI ACCESS (U2: `AiAccessCard.svelte`, `McpTokenList.svelte`, `McpTokenModal.svelte`, `aiAdmin.ts`)

### 11.1 Placement
Right column of Settings, **between** the API card (`DocsCard`) and BACKEND: API, AI ACCESS, BACKEND. It is an
`st-card br` like its neighbours (`bg-panel`, padding `12px 16px 14px`). Settings is a staged desktop route (design
width 1856, right column 560 design px) and a plate on the phone, so only 1920 and 1280 are specified. BACKEND keeps
the rest of the column and scrolls as it does now.

The card reads `GET /api/ai/status` on mount and every 30 s while Settings is mounted, and `GET /api/mcp/tokens` on
mount, after each create and revoke, and every 30 s.

### 11.2 Anatomy (560 design px)
```
AI ACCESS                                          CHAT, DIGEST AND MCP     head 24
─────────────────────────────────────────────────────────────────────────
STATUS              CHAT                DIGEST                              st-card__meta grid
▪ ON                ▪ ON                ▫ LIMIT
CHAT MODEL                              DIGEST MODEL
claude-opus-5-5                         claude-opus-5-5

SPEND TODAY                                         RESETS 00:00 · IN 6 H 48 MIN
CHAT     $0.42 / $2.00   ━━━━━━━──────────────────────────────
DIGEST   $1.00 / $1.00   ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━  USED UP

MCP  ▪ ON
[ https://dispatch.andyvwhitman.com/mcp                     ] [COPY]

TOKENS 3                                                     [+ NEW TOKEN]
Claude Code on laptop                                             [REVOKE]
sdrviz_mcp_ab12 · MADE 2026-11-22 · USED 2 H AGO · EXPIRES 2027-02-20
Desktop via mcp-remote                                            [REVOKE]
sdrviz_mcp_9f03 · MADE 2026-11-22 · NEVER USED · NEVER EXPIRES
─────────────────────────────────────────────────────────────────────────
[MCP SETUP GUIDE >]  [AI API DOCS >]                                       st-card__actions
```

| Part | Spec |
|---|---|
| Head | `AI ACCESS` (`.t-panel`), a grow, `CHAT, DIGEST AND MCP` (`.t-micro`) |
| State marks | The Frequencies ON-column language: an 8 px filled `state-idle` square + `ON` (500 `--fs-12` label `ink`) when on; an 8 px hollow 1 px `line-faint` square + `OFF` (`ink-2`) when off; an 8 px hollow `state-stale` square + `LIMIT` (`state-stale`) when used up. |
| STATUS / CHAT / DIGEST | `st-card__meta`, three `dt`/`dd` pairs. STATUS from `enabled`; CHAT from `chat` / `chat_reason`; DIGEST from `digest` / `digest_reason`. When the top-level `enabled` is false, one line under the grid: the off sentence (§7) in 400 `--fs-13`/1.4 read, `ink-2`, **except `bad_api_key`, which is a present fault you can fix: `state-fault`**, followed by `Check ANTHROPIC_API_KEY in the server .env and restart the api.` in `ink-2`. With `no_api_key`: `Add ANTHROPIC_API_KEY to the server .env and restart the api.` in `ink-2`. |
| Models | `dt` `CHAT MODEL` / `DIGEST MODEL`; `dd` the id in 400 `--fs-12` mono `ink`, lowercase, as sent |
| Spend | A `.st-h`-style row: `SPEND TODAY`, and right-aligned `RESETS 00:00 · IN 6 H 48 MIN` (mono values, label words). Then one row per feature, grid `72px 128px minmax(0,1fr) auto`, gap 12, row height 24: the name (500 `--fs-11` label `ink-3`); `$0.42` (mono `ink`) + ` / $2.00` (mono `ink-3`); the meter; the tag. **Meter:** a 1 px `line-faint` track, centred, with a 2 px `ink-2` fill from the left, width `min(1, usd / limit)`. At ≥ 100% the fill is `state-stale` and the tag is `USED UP` (500 `--fs-11` label `state-stale`). With a limit of 0: no meter; the tag is `OFF · CAP $0` in `ink-3`. Never orange, never red: spending is not a fault. |
| MCP | `MCP` (500 `--fs-11` label `ink-3`) + its state mark. Then the URL in a read-only field (400 `--fs-12` mono `ink`, `bg-void`, a 1 px inset `line-faint` frame, padding `8px 10px`, ellipsis, `user-select: all`) with a `Button sm COPY` beside it that reads `COPIED` for 1.2 s (`copyText`). MCP off: the mark says `OFF`, the URL is `ink-3`, there is no COPY, and a line in `ink-2`: `MCP is off on this server (SDRVIZ_MCP_ENABLED=false). Tokens can still be made for when it is on.` |
| Tokens head | `TOKENS` (500 `--fs-11` label `ink-3`) + the count (mono `ink-2`), a grow, `Button sm + NEW TOKEN` |
| Token row | 48 tall, a 1 px `grid` bottom rule. Line 1: the name (500 `--fs-13` read `ink`, sentence case as typed, ellipsis), a grow, `Button sm REVOKE`. Line 2: 400 `--fs-11` mono `ink-3`, joined by ` · `: the `prefix`; `MADE 2026-11-22`; `USED 2 H AGO` (`agoText`, under 7 days, else `USED 2026-11-02`) or `NEVER USED`; `EXPIRES 2027-02-20` or `NEVER EXPIRES`. An expired token: the whole row `ink-3`, and `EXPIRED 2026-11-01` in `state-stale`. |
| Token list box | Shows at most 4 rows (192 px), then scrolls inside (thin scrollbar), so BACKEND keeps its room. Newest first. |
| Revoke | Inline confirm: line 1 becomes `REVOKE "Claude Code on laptop"? CLIENTS USING IT STOP AT ONCE.` (500 `--fs-11` label `ink`, the name in read font) + `Button sm REVOKE` + `Button sm KEEP` (focus on KEEP; Esc is KEEP). On 204 the row collapses over `--t-commit`. A failure: `Could not revoke. Try again.` in `state-fault` on line 2 (a failed action you can retry). |
| Empty | One line, 400 `--fs-13` read `ink-2`: `No tokens. Make one to connect Claude Code or another MCP client.` |
| Loading / failed | `READING TOKENS` (`.t-micro`); on failure `TOKENS UNAVAILABLE · RETRYING EVERY 30 S` (`ink-2`) |
| Actions | `st-card__actions`: `MCP SETUP GUIDE` + `Glyph chevron-right` 12 → `/docs/mcp`, and `AI API DOCS` + `chevron-right` → `/docs/ai`. Both are the `btn btn--sm` look as links, as in DocsCard. |

### 11.3 New token (`McpTokenModal.svelte`, on `Modal`)
**Step 1, form.** Title `NEW MCP TOKEN`.
- `NAME`: a `Field` text input, 1 to 60 characters, placeholder `Claude Code on laptop`, a counter from 50
  (`52 / 60`, mono `ink-2`). Focused on open.
- `EXPIRES`: a `role="radiogroup"` of four filter chips, `30 DAYS`, `90 DAYS` (default), `365 DAYS`, `NEVER`, sending
  `expires_days` 30, 90, 365 or `null`.
- A line in 400 `--fs-12` read `ink-2`: `A token can read everything a viewer can: transcripts, traffic, frequencies, nodes and trains. It cannot change anything or open the rest of the API.`
- Actions: `CANCEL`, `Button primary CREATE` (disabled while the name is empty or a request is running; the text is
  `CREATING` while it runs). A 422 error: `A name is 1 to 60 characters.` in `ink-2`; anything else: `Could not make
  the token. Try again.` in `state-fault`.

**Step 2, shown once.** The same modal, retitled `MCP TOKEN · <name>`. This follows `NodeKeyModal` line for line:
- `THIS TOKEN IS SHOWN ONCE. IT CANNOT BE SHOWN AGAIN; LOSE IT AND YOU MAKE A NEW ONE.` (`role="alert"`, `--type-name`, `ink`).
- `TOKEN` field: read-only, mono `--fs-12`, `user-select: all`, selected on focus. Then `Button primary COPY` and a
  polite notice (`COPIED` / `COULD NOT COPY: THE TOKEN IS SELECTED, COPY IT BY HAND`).
- `EXPIRES 2027-02-20` or `NEVER EXPIRES` (`.t-micro`).
- `CLAUDE CODE` (field label) and the command in the `nk-cmd` look, with the token filled in and its own `Button sm COPY`:
  `claude mcp add --transport http sdrviz <mcp.url> --header "Authorization: Bearer <token>"`. Below it, a link:
  `OTHER CLIENTS: MCP SETUP GUIDE` + `chevron-right` → `/docs/mcp`.
- `DONE`. Closing (DONE, Esc, or a click outside) before either COPY was used asks first: `NOT COPIED. CLOSE ANYWAY?`
  `CLOSE, I DO NOT NEED IT` / `BACK`.
- **The plaintext exists only as a prop of this modal's step 2** (a local `$state` in the modal). It is never put into a
  store, `localStorage`, the URL or a log, and it is dropped when the modal closes (`aiAccess.test.ts` asserts this). The list
  refreshes after the modal closes, showing the new row's `prefix` only.

---

## 12. Done when (U1, U2; and what G will check)

**U1.** At 1920, 1280 and 390, against a dev backend with no key: the chip reads `AI OFF` with the sentence in its
title; the panel opens from the chip and from **A**, closes with Esc (without closing the Live Ops pane or the map panel
under it), and returns focus to the chip. DIGEST shows `NO DIGEST YET` (or the last digest with the off band); ASK shows
the `AI OFF` block, and the caption is visible. Desktop Live Ops tiles stay fully visible at 1280; the footer strip is
never covered; the phone sheet covers the bar and footer, and Back closes it. With mocked `fetch`: every row of §3.6,
§4.5 and §5.2 renders; a scripted SSE stream shows `WORKING`, then `SEARCHING TRANSCRIPTS`, then text with a static caret, pending chips
that fill on `citations`, a struck-out unverified chip, and the turn foot; STOP leaves `STOPPED · NOT SAVED`; the
digest refresh timer never fires while the panel is closed or the tab is hidden; no `{@html}`; no sideways scroll; no
console errors.

**U2.** At 1920 and 1280: the card sits between API and BACKEND with every §11.2 row; spend meters with a cap of 0 and
at 100% render as specified; a token is shown once, copied, and gone after close (test); revoke confirms inline and
removes the row; MCP off shows its line and hides COPY.

**G rejects without debate:** any orange in the panel or the card; model text in uppercase or rendered as HTML; a
clickable link from model text; a chip that plays an unverified citation; a panel that reflows the page; a blinking
caret or any idle motion; a token that survives its modal.

# SPRINT 8: DECLUTTER PASS (GMUNK direction)

Owner, 2026-11-30: "clean random little quirks, oddities and fluff in all the interface pages. anything unnecessary,
too verbose."

Audited on production (main at 2504a57) at 1920, 1280 and 390, logged in and out, with these states: map with a train
and a station open (docked and maximized), schematic, Live Ops with a tile selected, the tile edit window and node picker,
the frequency page and the Frequencies drawer, SDR and transit feed detail, both new-feed forms, the AI panel (DIGEST and
ASK, AI off), add node, new token, node health, and login.

## The rule for this pass

Say a thing once, in the place where you act on it. A number that is already on screen does not appear again in the
footer, the subtitle or a caption. A field that is always empty for the only driver in use is not shown. A word that
describes the screen you are on (its name, its mode, its node) is not repeated in chrome. Instrument marks that carry
scale or position stay.

## Overrules (my own earlier direction, now fluff)

- **Creative brief §6 M10 and sprint 6 B.4, the title block.** The clock already left it. `SCREEN <name>` repeats the
  selected tab, the scope (`MODE GEO`, `NODE SDR-01`, `FEED SDR-01`) repeats a control on the page, `WLT-1` is a sheet
  number for a drawing set that does not exist, and `BUILD 0.1.0` never changes (Settings shows the version). The block
  is reduced to the `SIM` tag (when sim is on) and the OSM credit (Map).
- **Creative brief §8.5 login.** The sub-line `WAYSIDE LISTENING TABLE · NEC DC–BAL` is stale (the app is national) and the
  field label `WLT-1 · AUTHORIZATION` hides the word that matters.
- **Sprint 6 B.4, status line.** The per-screen nominal readouts (`MAP · GEO · DEFAULT VIEW · ZOOM 1.0X`,
  `FREQUENCIES 38 · 12 ENABLED ON 1 NODE · …`, `SETTINGS · 1 NODE · CHANGES APPLY LIVE`) restate the page. The status
  line carries events, faults, link trouble and the few states that have no other home. Idle, it is empty.
- **Sprint 7 §7 and §11.2.** Under a block titled `AI OFF`, the sentence no longer opens with "AI is off:". The Settings
  card loses its head caption and stops repeating OFF three times.

## Lanes

No file is in two lanes. Shared components (`lib/components/**`, `lib/styles/**`, `lib/stores/shell.svelte.ts`) are lane 3
only. **Merge lane 3 last**: it deletes `shell.scope`, and lanes 1 and 2 delete their assignments to it.

| Lane | Owns |
|---|---|
| 1 | `screens/map/**`, `screens/spot/**` |
| 2 | `screens/live-ops/**`, `screens/frequencies/**`, `screens/frequency/**`, `screens/feeds/**` |
| 3 | `lib/components/**` (shell, AI panel, ChannelTile, NodePicker, WiderScreen, frequency-editor), `lib/stores/shell.svelte.ts`, `lib/styles/**`, `screens/settings/**`, `screens/docs/**`, `screens/system/**`, `screens/kit/**` |

A cross-lane rule used in several items, **one-node rule**: a node name (`VIA x`, `HEARD BY x`, a log row's node,
`PRIMARY`) is shown only when more than one node is involved. Live Ops listens to one node at a time (decision 68), so
there it never shows.

Done for every lane: `npm run check` and `npm test` pass (update the tests that pin removed copy:
`frequencies/table.test.ts`, `settings/aiAccess.test.ts`, `stores/ai.test.ts`, `ai/format.test.ts`, `shell.test.ts`), and
`prodwalk.mjs` against a local or staged build shows the change at 1920, 1280 and 390 with no horizontal scroll.

---

## Lane 1: Map and SPOT (21 items)

### Map

1. **`map/Screen.svelte` hero:** delete line 2 (`1 FEED · 37 STATIONS · 13 DETECTORS`). Static inventory; the feed count
   is in the bar chip.
2. **`map/Screen.svelte` hero line 1:** show ` · N LIVE` only when `counts.live < counts.trains`. Today it reads
   `90 TRAINS TRACKED · 90 LIVE`.
3. **`map/Screen.svelte` / `map.css`, overlap:** at 1280 × 800 with a trip or station panel open, the hero runs into the
   GEO chip. Done when the hero and `.mp-ctl` keep at least 16 px apart at 1280 with a panel open; if they cannot, the
   hero goes to its terse form (`91 TRAINS`) and then count-only, before they touch.
4. **`map/TrainList.svelte`:** delete the `NO TRAINS IN THIS VIEW` line (the head already says `TRAINS IN VIEW · 0`). With 0
   trains, no fold caret.
5. **`map/Screen.svelte` controls:** no chip when location is denied or unavailable. `LOCATE N/A` is a dead control.
   `LOCATING` and `LOCATE` stay.
6. **`map/Screen.svelte` `.mp-cursor`:** show the POINTER readout only while the pointer is over the canvas. No
   `POINTER — — —` at rest.
7. **`map/Screen.svelte` shell:** delete the `shell.statusFallback` assignment (`MAP · GEO · DEFAULT VIEW · ZOOM 1.0X`) and
   the `shell.scope` assignment (`MODE GEO`). GEO/SCHEMATIC and ZOOM are on the controls.
8. **`map/lib/inputs.ts` feed label line 2:** today `20 KM · — — —`. Healthy feed: `fmt.snr(snr_db)` when SNR is
   present, otherwise no line 2 (the range rings already label the radius). Fault and stale lines are unchanged.
9. **`map/TripPanel.svelte` STATUS:** delete the `OPERATOR` row (the title says `AMTRAK 66`) and the `SERVICE` row (the
   subtitle says `NORTHEAST REGIONAL`). The route timetable link moves to the `ROUTE` value: `ROANOKE → BOSTON SOUTH`
   becomes the button that opens the route.
10. **`map/TripPanel.svelte` freshness:** delete `DATA AS OF` and `LAST REFRESH` (desktop). `AGE` shows only when the train
    is `NO LONGER REPORTING`; otherwise the glance (`LIVE · 4 MIN AGO`, `· STALE`) says it. `POSITION` shows only when it is
    `ESTIMATED FROM SCHEDULE`.
11. **`map/TripPanel.svelte`:** delete the `STATUS` heading. It sits flush under the subtitle with no gap (worst on the
    phone), and the first section needs no title. `STOPS · 26` keeps its heading.
12. **`map/StationPanel.svelte` board heading:** `LEFT / LEAVING · LAST 60 MIN · NEXT 4 H` (the tab already says
    DEPARTURES) becomes `LAST 60 MIN · NEXT 4 H` on DEPARTURES and ARRIVALS, and `LAST 60 MIN · NEXT 4 H · TIMES APPROX.` on
    PASSING.
13. **`map/StationPanel.svelte` empty board:** `NOTHING IN THE NEXT 4 HOURS` becomes `NOTHING DUE` (the window is in the
    heading).
14. **`map/StationPanel.svelte` route chips (docked):** the row scrolls sideways but reads as clipped (`… FLORIDIAN C`).
    Add the 24 px edge fade the key-up strip uses, on the edge that has hidden chips, and only there.
15. **`map/StationPanel.svelte` board head:** `TIME` renders larger than `TRAIN`, `TO`, `TRACK` and `STATUS` (the `.sw-t`
    font wins over `.sw-head`). Every head cell uses 500 `--fs-11` label `ink-3`.
16. **`map/lib/schematicLayout.ts` coverage headline:** `NEC · RF&P POINTS INSIDE EACH FEED’S NOMINAL RADIUS` becomes
    `NEC · RF&P POINTS IN RANGE`.

### SPOT

17. **`spot/Screen.svelte` status line:** only `NO LINK · LAST TABLE` and `SCREEN AWAKE` (was `AWAKE`), joined by ` · `,
    or nothing. Delete `SPOT`, the spot name and the train count from it.
18. **`spot/SpotBar.svelte` / `spot/SpotPicker.svelte`, no spot:** delete the sub-line `PICK A STATION OR USE MY LOCATION`
    (title `NO SPOT` alone). The picker notes become `LOCATION BLOCKED` and `LOCATION UNAVAILABLE` (drop
    ` · PICK A STATION`: the field is right under them).
19. **`spot/Hero.svelte`:** with no spot, or no trains in the window, drop the `— — —` placeholder. Show the label and the
    sentence only (`NEXT AT SPOT  PICK WHERE YOU ARE STANDING`, `NEXT AT SPOT  NO TRAINS IN THE NEXT 1 H`).
20. **`spot/Screen.svelte`, no spot:** hide the timeline and the list row (`0 TRAINS · NEXT 1 H`) until a spot is picked.
    An empty timeline with window chips that do nothing is a dead control.
21. **`spot/Screen.svelte` / `spot/TrainRows.svelte`, zero trains:** delete the list's `NO TRAINS IN THE NEXT 1 H` line
    (the hero says it) and the `0 TRAINS · NEXT 1 H` count. The OPERATOR filter row stays, so a filter can be cleared.

---

## Lane 2: Live Ops, Frequencies, frequency page, Feeds (30 items)

### Live Ops

1. **`live-ops/HeroStrip.svelte` keyed:** `KEYED · VIA SDR-01` becomes `KEYED` (one-node rule). The timer uses
   `fmt.timer` (`0:04.8`), not `fmt.dur` (`00:04.8`), to match the tile. Same for the phone row in `LiveOps.svelte`
   (`.hs__timer`).
2. **`live-ops/LiveOps.svelte` shell:** delete the handset `statusFallback` (`NODE SDR-01 · 12 CH`: the picker row reads
   `SDR-01 · 12 ON`) and the `shell.scope` assignment.
3. **`live-ops/FrequencyPane.svelte`, not enabled anywhere:** delete the lid line
   `TODAY · NOT RECORDED · NOT ENABLED ON ANY NODE`. The block above already says `NOT DECODED · NOT ENABLED ON ANY NODE`.
4. **`live-ops/AudioMixer.svelte`:** show `OUTPUT GAIN n` only when it differs from the slider value. Today it repeats
   `100`.

### Frequency page and pane (`screens/frequency/**`)

5. **`frequency/MiniStrip.svelte`:** delete `.ms__text` (`FS 1M · 0 TX · LAST 36M`). The count is in
   `TRANSMISSIONS · 0 TODAY` right under it, and last-heard is the hero.
6. **`frequency/Identity.svelte` pane and phone:** delete the line-2 right readout `LAST HEARD ••• 23:26:52` (the hero
   shows `LAST HEARD 36M`); put the clock in the big age's `title`. Keyed: `VIA x` only by the one-node rule.
7. **`frequency/Identity.svelte`, all variants:** `HEARD BY …` only by the one-node rule. On the page it sits beside
   `NODES SDR-01 ON`, and again inside ABOUT THIS FREQUENCY.
8. **`frequency/DayStrip.svelte`:** delete the ` · LAST 36M AGO` suffix of the empty-day heading (it reads
   `NO TRANSMISSIONS TODAY`). The scale label `FS 1M` becomes `1 MIN` (SVG text and the phone span).
9. **`frequency/LogRow.svelte` / `Log.svelte`:** the node column (`SDR-01` on every row) shows only when the frequency is
   assigned to more than one node. The length uses `fmt.timer` (`0:07.0`), not `fmt.dur` (`00:07.0`).
10. **`frequency/Screen.svelte`:** delete the `statusFallback` (`FREQUENCY · CH54 · 0 TX TODAY`).
11. **`frequency/Screen.svelte` ABOUT:** the meta line `AMTRAK · ROAD/DISPATCHER · CONF HIGH` becomes `CONFIDENCE HIGH`
    (railroad and use are in the header line).
12. **`frequency/Identity.svelte` page hero, keyed:** `fmt.timer`, as item 1.

### Frequencies

13. **`frequencies/Screen.svelte`:** delete the `statusFallback`. Delete `statusLine()` in `table.ts` and its test. The
    footer repeated the hero word for word.
14. **`frequencies/FilterBar.svelte`:** show the NODE group only with 2 or more nodes (`ALL` / `SDR-01 12` filters
    nothing today). Show `N SHOWN` only while `isFiltered(filters)`.
15. **`frequencies/Hero.svelte` line 2:** with one node `ON SDR-01`, with several `ON 3 NODES`, with none unchanged. Drop
    the per-node counts (`SDR-01 12` repeats the big number).
16. **`frequencies/FrequencyTable.svelte`, `FrequencyList.svelte`:** the leading glyph shows only while the frequency is
    keyed (the orange glyph). The idle `•••` on every enabled row repeats the ON column.
17. **`frequencies/frequencies.css` columns:** at 1920, RAILROAD fits `NORFOLK SOUTHERN` and USE fits `ONBOARD/SERVICE` and
    `ROAD/DISPATCHER` without an ellipsis; LINE takes the rest. At 1280 an ellipsis is allowed.
18. **`frequencies/Screen.svelte` phone hero:** `ENABLED 12/38 · REC + ASR` becomes `ENABLED 12/38`.

### Feeds

19. **`feeds/FeedsHero.svelte` aside:** delete the receptions block (`1 RECEPTIONS / ON 1 FEED`, which is also mis-plural;
    the footer strip and the card's RX row carry it) and the frequencies link block (`12 ENABLED ON 1 NODE › OPEN THE
    FREQUENCIES LIST`; the card's `12 CH` links there). The transit block keeps `TRANSIT 18/18 FRESH ›`; its second line
    shows only when a feed is late (delete `ALL FEEDS CURRENT`).
20. **`feeds/Screen.svelte` shell:** the status line keeps the latest feed event; delete the
    `NO SYSTEM EVENTS SINCE 00:00 EST` fallback (no fallback). Delete the `shell.scope` assignment (`FEED SDR-01`).
21. **`feeds/FeedCard.svelte`:** delete the driver name in the head (`sdrviz-a…`, truncated; it is the DRIVER row in the
    detail). Delete the `LAST` cell (it repeats `LAST SAMPLE 0S`). Hide `RATE` and `SNR` cells whose value is not
    reported (`N/R`, `— — —`); the grid closes up. RX: `PRIMARY` only when that transmission has more than one reception.
22. **`feeds/FeedInspector.svelte` kind line:** delete `FEED · SDRVIZ-AGENT · REMOTE NODE · R 20 KM` (driver is in AS SET,
    radius in COVERAGE). The line shows only a non-OK state (`STALE · 3M`) and is absent otherwise.
23. **`feeds/FeedInspector.svelte`:** `SPECTRUM · SDR-01` becomes `SPECTRUM` (the head names the feed).
24. **`feeds/FeedInspector.svelte` not reported:** hide the `SAMPLE RATE · 15 MIN` block when not reported (an empty
    chart with a y axis); COVERAGE keeps its width. Hide the `RATE MEASURED`, `RATE DEFICIT` and null `SNR` rows. The
    heading `TELEMETRY · ALL DRIVERS` + `MEASURED BY SDRVIZ · OR AS SET` becomes `TELEMETRY` (the MEASURED / AS SET
    column heads stay).
25. **`feeds/FeedInspector.svelte` host block:** heading `DEVICE + REMOTE HOST` becomes `HOST`, with no caption (delete
    `SDRVIZ-AGENT · AGENT-ERA FIELDS`). Labels match the card: `HOST CPU`, `HOST TEMP`, `DROPS`. Hide `DEVICE TEMP` when
    not reported. Fix `°C` running past the panel's right edge.
26. **`feeds/FeedInspector.svelte`:** delete the `RECEIVER PARAMETERS` disclosure and its caption
    (`GAIN · SQUELCH DEFAULTS · FFT SIZE · PPM CORRECTION`). It only calls EDIT, which is in the head.
27. **`feeds/SpectrumPlot.svelte` channel labels:** adjacent channels collide (`1617`, `223 2527`). Group them as the
    Live Ops ruler does (`16-17`, `22-23`) or drop a label that would overlap.
28. **`feeds/SourceCard.svelte`:** the agency on the sub-line shows only when it differs from the name (`AMTRAK` under
    `AMTRAK`, `BRIGHTLINE` under `BRIGHTLINE`). The state chip shows only when not OK (`STALE`, `ERROR`); 19 `OK` chips are
    noise next to a hero that says the feeds are fresh.
29. **`feeds/SourceDetail.svelte`:** same two rules. Delete the `AMTRAK` agency line under `AMTRAK AMTRAKER` when it
    equals the name; no `OK` chip.
30. **Forms (`FeedForm.svelte`, `SourceForm.svelte`, `ReceiverForm.svelte`):** `NEW SOURCE` becomes `NEW FEED` (the button
    says `+ NEW FEED`; `EDIT · name` stays). `SIMULATED` checkbox only when `session.sim`. Examples move from `hint`
    (under the field, where they read as values) into `placeholder`; rules stay as hints:
    - FeedForm FEED ID: hint `Permanent.`, placeholder `feed-ann`. NAME: hint `Callsign first.`, placeholder
      `ALX-01 Alexandria`. SHORT: unchanged.
    - SourceForm ID: hint `Permanent.`, placeholder `septa`. NAME: placeholder `MARC Train`, no hint. AGENCY: placeholder
      `MARC`, no hint. ROUTE TYPES: hint `GTFS route_type. Empty: all.`, placeholder `2`.
    - ReceiverForm HOST: hint `rtl_tcp server.`, placeholder `sdr.local`. NAME: no hint.

---

## Lane 3: shell, AI panel, shared components, Settings, Docs, Login (22 items)

### Shell

1. **`TitleBlock.svelte`:** delete the `WLT-1`, `SCREEN`, scope and `BUILD` cells and the `compact` logic. It renders the
   `SIM` tag when `sim` is true and the OSM credit on Map, and nothing at all otherwise (no empty cell, no rule). The
   default for `sim` becomes `false` (today `true`, so an unknown sim state shows SIM).
2. **`ShellFooter.svelte`, `stores/shell.svelte.ts`, `screens/kit/Screen.svelte`:** delete `shell.scope`, the blank-scope
   line for Live Ops, `COMPACT_TITLE_PX` and the kit's scope assignment. Merge after lanes 1 and 2.
3. **`StatusLine.svelte`:** with nothing to say, render nothing. Delete `NO OPEN EVENTS`.
4. **`settings/Screen.svelte`, `docs/Screen.svelte`:** delete the `statusFallback` assignments
   (`SETTINGS · 1 NODE · CHANGES APPLY LIVE`, `API DOCS · <title>`, which repeats the rail). Nothing else on Docs: the
   rail, contents sheet and previous / next are lean.
5. **`ShellBar.svelte`:** hide `.hud-screen-name` at 900 px and wider (the selected tab names the screen; Frequency and
   Docs name themselves on the page). It stays in the phone bar.

### AI panel (AI off is the production state)

6. **`ai/sentences.ts`:** add a short form for blocks already titled `AI OFF`: `No API key on the server.`,
   `The server's API key was refused.`, `The daily AI budget is set to $0.`, and no sentence for a bare `AI is off.`
   The long forms stay for bands, which have no title.
7. **`ai/DigestTab.svelte`, off with no digest:** an empty toolbar (no `1H`/`3H`, no `—`, no `REFRESH`). The block title
   is `AI OFF` (was `NO DIGEST YET`) with the short sentence. Off with an old digest: the window chips stay, `REFRESH` goes
   (it can never enable while off). With no digest, `.dg-span` and `.dg-age` render nothing instead of `—`.
8. **`ai/AskTab.svelte`:** when off, do not render the empty `.ai-toolbar` band. The `AI OFF` block uses the short
   sentence; `AI ACCESS ›` stays for admins.
9. **`ai/AiPanel.svelte` caption:** on the phone it is cut to `Listen to …`. It wraps (two lines), never an ellipsis. It
   is safety copy.

### Shared components

10. **`ChannelTile.svelte`:** delete `VIA x` from the foot (`AMTRAK · VIA SDR-01`; one-node rule, never on Live Ops). Keep
    it in the aria label. The index box fits two digits: today `10AMTK 47`, `11AMTK NEC` touch.
11. **`NodePicker.svelte`:** the trigger `FEED · SDR-01` becomes `NODE · SDR-01` (the menu under it says
    `LISTEN TO · 1 NODE`); title `Choose the node to listen to`. Drop the lowercase `remote node` site fallback: no site,
    no text.
12. **`WiderScreen.svelte`:** it offers only SPOT and MAP, but Live Ops, Frequencies and Feeds work on a phone too. Build
    the links from the phone-ready nav routes (as `ShellBar` does), names only, no descriptions. Note:
    `1280 PX OR MORE. ON A PHONE, USE:`.
13. **`frequency-editor/FrequencyEditor.svelte`:** `ON: THE NODE DECODES IT · THE SERVER RECORDS AND TRANSCRIBES EVERY
    KEY-UP` becomes `ON: DECODED, RECORDED AND TRANSCRIBED`. LINE is cut off in a one-line input
    (`… Old Main Lin`); make it a textarea that grows to 2 lines, like NOTES.

### Settings

14. **`settings/NodesSection.svelte`:** delete `REMOTE RECEIVERS`. Empty-state detail: `Add one to receive from outside
    the LAN.` (the title already says NO NODES).
15. **`settings/NodeCard.svelte`:** delete `NODE 1`. `LAST SEEN` reads `NOW` while the node is ONLINE (today an online node
    says `8D 4H AGO`; see BACKEND 1). `PRESET` only when it is not `assigned` (`ENABLED FREQUENCIES` is every node since
    decision 66).
16. **`settings/NodeDetail.svelte`:** `NODE 1 · AGENT 0.1.0` becomes `AGENT 0.1.0`. `TEMPERATURE 49.6 C` becomes
    `49.6 °C`.
17. **`settings/AddNodeForm.svelte`:** examples move to placeholders: NAME `Union Station roof`, LATITUDE `38.897`,
    LONGITUDE `-77.006`, with no hints (under an empty field they read as entered values). `OR COPY FROM FEED` becomes
    `COPY LOCATION FROM`; its first option `TYPE IT` becomes `—`.
18. **`settings/DocsCard.svelte`:** delete `FOR YOUR OWN APPLICATIONS` and the sentence. One row: `API` on the left,
    `API DOCS ›` on the right (sprint 6 G.6 still met).
19. **`settings/AiAccessCard.svelte`, `aiAccessView.ts`:** delete the head caption `CHAT, DIGEST AND MCP`. When AI is off
    altogether: STATUS only (CHAT and DIGEST cells hidden, they inherit it), and one line:
    `No API key on the server. Add ANTHROPIC_API_KEY to the server .env and restart the api.` (bad key, in fault:
    `The server's API key was refused. Check ANTHROPIC_API_KEY in the server .env and restart the api.`). Hide SPEND
    TODAY while off with both spends at $0.00. Models, MCP and tokens stay.
20. **`settings/BackendPanel.svelte`, debug readouts (the owner asked):** delete `PID` (always 1 in the container),
    `PYTHON`, `PLATFORM`, `LOAD 1/5/15`, `PEAK MEMORY`, `AUDIO SUBSCRIPTIONS` and `SPECTRUM WATCHERS`. `SIMULATION` only
    when ON. The WEBSOCKET heading goes; `LIVE CLIENTS` joins PROCESS. Kept: VERSION (with commit when known), UPTIME, CPU,
    MEMORY, DISK.
21. **`settings/BackendPanel.svelte`:** RADIO RECEIVER shows only when the local receiver is not off (the LAN source,
    decision 47; production is permanently `OFF`). Delete TRANSIT TIMINGS: Feeds › TRANSIT FEEDS shows each feed's state
    and ages (decision 67).

### Login

22. **`system/LoginPanel.svelte`:** delete the sub-line `WAYSIDE LISTENING TABLE · NEC DC–BAL`. The field label
    `WLT-1 · AUTHORIZATION` becomes `PASSWORD`. Mark, field, ENTER and the ruler stay.

---

## BACKEND (not in these lanes)

1. **Node `last_seen`** is set at connect and never refreshed (production: ONLINE, last seen 2026-11-23). Refresh it on
   heartbeat or health. Lane 3 item 15 covers the UI meanwhile.
2. **Placeholder frequencies** made by right-click (decision 69) get railroad `UNKNOWN` and use `live` (left over from the
   live bank, decision 54). Default both to empty, and clear them on the seven `live-chNN` rows. Until then the tables
   show `UNKNOWN · LIVE`, which is true to the data, so the frontend does not special-case it.
3. **Build identity:** `VERSION` is `0.1.0` with no commit. If the owner wants to confirm a deploy from the UI, the
   backend reports the git commit; Settings already shows it beside the version.

## Keep (considered, deliberately kept: do not strip)

- The AI caption `AI summary of radio transcripts: may be wrong. Listen to the cited audio.` and the unverified-citation
  wording. Safety copy.
- `PASSES · DOES NOT STOP` and `~` times on trip and station rows (decision 17).
- The footer key-up strip with whole seconds (decision 72), the bar chips (FEEDS, ASR, AI) and the clock.
- Coordinate labels, scale bar, N arrow, range rings, registration marks, the coverage strip, and the frequency ruler on
  login. They carry scale or position.
- The tile sparkline baseline and the lights above M and S. They are state.
- A placeholder frequency labelled with its AAR pair (`2323` over `2323`). That is decision 69's naming.
- `RECORDED + TRANSCRIBED` in the Frequencies hero, the one place that defines ENABLED, and `APPLY AT ONCE` /
  `SAVE TO APPLY` in the editor (two commit models).
- `AUDIO STARTS ON YOUR FIRST CLICK` and the not-audible notes (decision 55; browsers require it).
- `Select a tile, or press 1–9.` in the empty Live Ops pane.
- Instrument scales: `10 dB/div · 135 kHz/div`, `30 S/ROW · NEWEST AT TOP`, the 7-day legend.
- The new-token explanation, the shown-once warnings, and the revoke / re-key confirmations.
- `© OpenStreetMap contributors` (licence), and `SIM` whenever sim is on (brief: simulated data is always flagged).
- `FEEDS NOMINAL 1/1` on Feeds although the bar chip says `FEEDS 1/1`: it is that page's subject.
- `TRANSIT FEEDS 19` (all) next to `18/18 FRESH` (enabled). Both are correct; Coaster is disabled.
- The 880 px cap on the Feeds detail. It is a reading width, not a bug.
- The trip glance `LIVE · 4 MIN AGO`, the station kind `STATION · INTERCITY`, the map `ZOOM` readout on the controls.
- Settings DISK, CPU, MEMORY and UPTIME: audio retention (decision 59) and Whisper on the server CPU (decision 58)
  make them the owner's real health signals.

# SPRINT 8: ADDITIONS (GMUNK direction)

Owner, 2026-11-30, after the declutter audit:

> can you put together a change log page that is linked at the bottom of settings. each update should have max 7 bullet
> points and a 3 sentence summary.
>
> can you also add state border lines to maps, with major cities called out. make station name text on map clickable.
> make station markers larger, more visible in lower zoom levels (lower zoom, higher altitude, smaller map)

These items continue the lanes of `declutter.md` with the same ownership, so no file is in two lanes. The map work is in
lane 1 (A1 to A9) and the changelog is in lane 3 (A10 to A15). `frontend/src/routes.ts` belongs to lane 3 for this sprint.
New data and tool files belong to the lane that makes them.

What exists today (checked in main at 2d8d24f):
- There is no state or city geometry. `data/geo/` has only the OSM corridor rail and water, which cover Quantico to
  Perryville.
- Corridor station names (`geoLayout.stationNames`, the terminal labels) are plain `<text>` with no click handler. Only
  the 6 px tick under the name opens the station.
- Corridor stations are 6 px hairline ticks. Terminals are 9 px squares. Transit stops are a 10 px diamond (intercity) or
  an r3 circle (commuter). The regional layer fades out between zoom 0.25 and 0.6.
- The Docs page already turns repo Markdown into a page (`screens/docs/docs.ts`, `marked`, sanitised), so the changelog
  reuses it.

---

## Lane 1: map (9 items)

### Data

A1. **New `tools/fetch_borders.py`** (stdlib + the requirements already in the repo) writes two files next to the
    existing geometry: `data/geo/states.geojson` (+ `.js`, as `rail.geojson.js` does) and `data/geo/cities.geojson`
    (+ `.js`).
    - Source: **Natural Earth 1:10m** (public domain). For states use `ne_10m_admin_1_states_provinces_lines`, US
      features only, plus the US land border from `ne_10m_admin_0_boundary_lines_land`. For cities use
      `ne_10m_populated_places`, US only.
    - States: lines only, not polygons, simplified to about 1 km. Also write one label point per state with
      `{ code: "MD", name: "Maryland" }`, taken from the admin-1 polygons' label point, plus DC.
    - Cities: `{ name, state, pop, tier }`. Tier 1 is a population of 1,000,000 or more. Tier 2 is 250,000 or more. Tier 3
      is 50,000 or more, kept only inside the corridor box that `fetch_geo.py` uses, widened by 0.5°. Use the Natural Earth
      population field, and name cities as Natural Earth spells them.
    - Size budget: both files together at most 250 KB uncompressed. The tool prints the sizes and the counts.
    - Add a section to `data/geo/ATTRIBUTION.md`: "State lines and cities: Made with Natural Earth (public domain)." The
      OSM credit stays as it is. Natural Earth needs no on-screen credit.

### Drawing

A2. **`map/MapCanvas.svelte`, state lines:** a new layer above the water and below the rail.
    - Style: 1 px non-scaling stroke in `ink-3` at 0.55 opacity, `stroke-dasharray: 1 3` with round caps, which reads as a
      dotted line. It must not read as a dashed line, because dashes already mean freight rail on this map, and it must
      not read as a grid line. The national border uses the same stroke at full `ink-3`.
    - The lines are drawn at every zoom and do not fade with the regional layer.
    - Load both files with a dynamic `import()` so the first paint of the map does not wait for them. Before they arrive
      the layer is simply absent: no placeholder and no spinner.

A3. **State codes:** the two-letter code (`MD`, `VA`, `DC`) at each state's label point. Style: 500 `--fs-11` label font,
    tracking 0.2em, `ink-3` at 0.7.
    - Show a code only while its label point is on screen and at least 48 px from any other label.
    - From zoom 4 and up, hide the codes, because the corridor names carry the place by then.
    - In the schematic mode there are no state codes and no city labels.

A4. **Cities:** a 7 px `+` mark (two 1 px `ink-3` strokes, a registration mark, so it can never be mistaken for a
    station) and the name. Style: 500 `--fs-11` label font, uppercase, tracking 0.1em, `ink-3`, 6 px right of the mark.
    The mark and name are not clickable and have no hover.
    - Tier by zoom:
      - Tier 1 is always shown.
      - Tier 2 from zoom 0.6, the zoom where the regional layer finishes fading in.
      - Tier 3 from zoom 2.
    - Placement priority:
      - Station names, terminal names and line labels are placed first. A city label that would collide with any of them
        is dropped, mark and all.
      - At the default view this drops `WASHINGTON` and `BALTIMORE`, because their stations' labels already name them.
        That is correct, not a bug.
    - Thin the city labels with the existing `thinByGrid` (a 120 px cell), largest population first.

### Station names and markers

A5. **`map/lib/labelPlacer.ts` / `geoLayout.ts`:** add `id` to `TextLabel` for station names and terminal labels, so that
    every placed name knows its station.

A6. **`map/MapCanvas.svelte` / `TransitStops.svelte`, clickable names:** each station name and terminal label goes inside
    the same `mp-hit` group as its marker and calls the same handler: `onplace(id)` for corridor stations and terminals,
    and `onselect(stop.id)` for transit stops.
    - Behind each name, a transparent hit `rect` of the text's measured box, padded 4 px, because SVG text only takes
      clicks on its glyph shapes.
    - Hover: the name goes from `ink-2` to `ink`, with `cursor: pointer`. No underline and no colour change; the selection
      bracket is the selected state.
    - Keyboard: as the marker. Enter on a focused group opens it.
    - The phone uses the same rule (a tap on the name opens the panel).

A7. **Marker sizes:** the marks are drawn in screen pixels, so they never shrink with zoom. The problem is that they are
    hairline and tiny where the map is dense. New marks, all with a `bg-void` fill and a 1.25 px `ink` stroke (`s-emph`):

    | Mark | Zoom 4 and up (street) | Zoom 1 to 4 | Under zoom 1 (altitude) |
    |---|---|---|---|
    | Commuter stop, corridor station (was a 6 px tick and an r3 circle) | circle r4 | r5 | r6 |
    | Intercity station (was a 10 px diamond) | diamond 12 px | 14 | 16 |
    | Terminal (was a 9 px square) | square 12 px, rotated with the line as today | 14 | 16 |

    - The step between sizes animates over `--t-commit` and is instant under reduced motion.
    - The selection bracket's offset follows the size (`o = size + 6`).
    - The hit target is at least r12 on the desktop and r16 on the phone, whichever is larger than the mark.

A8. **Visibility at altitude:**
    - Intercity stations stay on the map at every zoom, down to the NATIONAL view. They are thinned by a 28 px grid with
      the busiest station first (most routes), so that the Northeast does not turn into a solid bar.
    - Commuter stops appear from zoom 0.6 and are thinned by a 20 px grid below zoom 2.
    - A thinned-out station draws nothing at all: no smaller dot.
    - Intercity names show from zoom 0.6, which was 1.2.

A9. **Done when:** run `prodwalk.mjs` or a local walk at 1920, 1280 and 390, at the default view, at the NATIONAL view and
    zoomed into Washington Union Station.
    - State lines and codes are visible at NATIONAL, and city labels never overlap a station name.
    - Every visible station name opens its panel on click.
    - At NATIONAL, the intercity diamonds along the NEC and the major routes are visible without zooming.
    - Tests: `placers.test.ts` covers city labels yielding to station labels. A new `borders.test.ts` covers the zoom tiers
      and code hiding.

---

## Lane 3: changelog (6 items)

A10. **Source `docs/CHANGELOG.md`:** newest first. One H2 per update, then the summary paragraph, then the bullets:

    ```markdown
    # Changelog

    ## Sprint 7 · 2026-11-22
    Three sentences of summary.

    - Up to seven bullets.
    ```

    - An update is one sprint's release (sprints 1 to 7 now, and sprint 8 when it is accepted). Hotfix deploys fold into
      the next sprint's entry.
    - **The summary is exactly 3 sentences:** what changed, why it matters to whoever is listening, and what is off or
      waiting (for example, "AI ships off until the server has a key.").
    - **At most 7 bullets.** Each starts with the thing (`Live Ops`, `Map`, `Settings`), one line, past tense, with no
      decision numbers and no file names.
    - The lane writes sprints 1 to 7 from `docs/sprint-*/sprint-*.md`, the review docs and `docs/decisions.md`. Leave out
      anything that was later removed (banks, the History and Stats screens), unless the removal is the news.
    - The sprint 7 entry shows the voice:

      > ## Sprint 7 · 2026-11-22
      > Every page gained an AI panel with a digest of the last hour or three of radio traffic and a chat that answers
      > questions from the transcripts. Outside AI clients can now read the same data through an MCP server, with tokens
      > made and revoked in Settings. AI ships off until the server has an Anthropic key, and its answers may be wrong, so
      > every claim links to the audio.
      >
      > - AI panel on every page, opened from the top bar or with A.
      > - DIGEST: 1-hour and 3-hour summaries with links to each recording.
      > - ASK: questions answered from transcripts, frequencies, nodes and trains.
      > - MCP server at /mcp for Claude Code and other clients.
      > - Settings: AI ACCESS card with status, models, daily spend and tokens.
      > - Transcript search across every recording.
      > - Daily spending caps, in effect from the day AI is switched on.

A11. **`docs.ts` (shared parse) / new `screens/changelog/changelog.ts`:** parse `CHANGELOG.md` into
     `{ title, date, summary, bullets[] }[]` with `marked`'s lexer, no new dependency.
     - New `changelog.test.ts` reads the real file and **fails** if any entry has more than 7 bullets, a summary that is
       not exactly 3 sentences (split on `.`, `?` or `!` followed by a space or the end; ignore the `.` in decimals and in
       "e.g."), a missing date, or entries out of date order.
     - The rule holds for every future entry.

A12. **New route `/changelog`** in `routes.ts`: name `CHANGELOG`, `layout: "page"`, `shell: true`. It is not in the nav
     and not admin-only (viewers may read it). It works on the phone, so it is not a plate.

A13. **New `screens/changelog/Screen.svelte`:** one column at the Docs reading width (760 px), on the Docs type and
     tokens, with no rail.
     - Each entry is a block with a 1 px `grid` top rule, 40 px apart.
       - Head row: the title in `--type-title` (`SPRINT 7`), with the date on the right in 400 `--fs-13` mono `ink-2`.
       - Summary: 400 `--fs-15`/1.55 read font, `ink`.
       - Bullets: 400 `--fs-14`/1.5, `ink-2`, each led by a 6 px `line` hairline dash instead of a dot.
     - The newest entry builds on with the panel's standard stagger: head, then summary, then bullets, 40 ms apart. The
       older entries are static. Reduced motion: no build.
     - No footer status (declutter lane 3, item 3) and no "last updated" line: the first entry's date already says it.

A14. **Link at the bottom of Settings** (`settings/Screen.svelte`, right column, after BACKEND, outside any card):
     - One row: a 1 px `grid` top rule; then `CHANGELOG` (500 `--fs-11` label `ink-3`); then the latest entry's title and
       date in mono `ink-2` (`SPRINT 7 · 2026-11-22`); a grow; then `Glyph chevron-right` 12. The whole row is the link to
       `/changelog`.
     - This is the one place the latest version shows in the UI, now that the footer `BUILD` cell is gone (declutter lane
       3, item 1).

A15. **Done when:** `/changelog` renders at 1920, 1280 and 390 from `docs/CHANGELOG.md`, the Settings row opens it, and
     `changelog.test.ts` passes on the real file and fails on a fixture with 8 bullets or 4 sentences.

---

## Defaults the owner can change

- **City tiers:** 1 M, 250 k, and 50 k inside the corridor.
- **State line style:** dotted `ink-3`. Dashed was rejected because dashes mean freight rail.
- **One changelog entry per sprint,** not per deploy.
- **The changelog is readable by viewers,** not admins only.

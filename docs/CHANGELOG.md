# Changelog

## Sprint 8 update · 2026-12-13
SPOT can now page back a week and ahead two weeks, by the day, by six hours or to a picked date and time, and the window stays on the moment you chose. Station boards say which way each train heads, filter by direction, and keep their routes folded away until asked. The frequency editor shows the 24-hour key-up strip again, and on a phone it closes and works as it should.

- SPOT: −1D, −6H, +6H and +1D steps and a date and time readout that opens a picker.
- SPOT: away from now, rows lead with their clock and day, and the timetable fills days the live feed cannot reach.
- Station boards: a DIR column (N, E, S or W) on departures, arrivals and passing trains.
- Station boards: direction chips filter the table, and ROUTES opens on a tap.
- Frequencies: the editor's 24-hour key-up strip, on desktop and phone; a bar opens that day's page.
- Frequencies on a phone: SAVE, CANCEL and DELETE sit above the status line, and BACK closes the editor for good.

## Sprint 8 · 2026-12-06
Every page lost repeated readouts, placeholder dashes and labels that said the same thing twice, so each fact now appears once, where you act on it. The map gained state lines, major cities and larger station marks that stay visible when zoomed out, and every station name now opens its board. This changelog is new, and it is linked from the bottom of Settings.

- Declutter: 73 small fixes across every page, from the title block to the login form.
- Map: dotted state lines, state codes and major cities by population.
- Map: station names and terminal labels open their station on a click or a tap.
- Map: station marks grow as the map zooms out, and intercity stations stay visible at national zoom.
- Nodes: an online node's last seen time reads NOW instead of the moment it connected.
- Changelog: a page of every update, linked from Settings.

## Sprint 7 · 2026-11-22
Every page gained an AI panel with a digest of the last hour or three of radio traffic and a chat that answers questions from the transcripts. Outside AI clients can now read the same data through an MCP server, with tokens made and revoked in Settings. AI ships off until the server has an Anthropic key, and its answers may be wrong, so every claim links to the audio.

- AI panel on every page, opened from the top bar or with A.
- DIGEST: 1-hour and 3-hour summaries with links to each recording.
- ASK: questions answered from transcripts, frequencies, nodes and trains.
- MCP server at /mcp for Claude Code and other clients.
- Settings: AI ACCESS card with status, models, daily spend and tokens.
- Transcript search across every recording.
- Daily spending caps, in effect from the day AI is switched on.

## Sprint 6 · 2026-11-20
Every page now shares one shell, with a top bar, a footer key-up strip and the app's own drawn glyphs. Each browser session listens to its own node, so picking a node on a phone no longer moves the laptop. The public API is documented on an in-app Docs page, reached from Settings.

- Shell: one top bar and footer on every page, with a key-up strip for whoever is on the air.
- Sessions: each one picks its own node, and the server keeps the one clock.
- Docs: the API documentation at /docs, linked from Settings.
- Feeds: SDR FEEDS and TRANSIT FEEDS tabs in a layout that fills the window.
- Live Ops: tile timers, tiles two wide and a node picker.
- Map: train labels on 45 degree leaders that keep clear of names and each other.

## Sprint 5 · 2026-11-20
Banks were replaced by one Frequencies list, where each frequency is assigned to nodes and enabled or disabled on each one. A node decodes, and the server records, exactly its enabled frequencies, and Live Ops listens to one node at a time. Feeds and Banks became Feeds, which now also holds the transit sources that used to live in Settings.

- Frequencies: a new page lists every frequency with filters, node assignments and a shared editor.
- Nodes: decode only their enabled frequencies, and each recording carries the node that heard it.
- Live Ops: node tabs and channel tiles from low to high frequency.
- Waterfall: a click selects, a hold listens without recording, and a right-click adds a frequency.
- Feeds: SDR feeds and the GTFS transit sources on one page.

## Sprint 4 · 2026-11-20
Live Ops became the one place to listen, read and replay: the transcript pane now follows the selected frequency, and the layout fills any window. The dividers can be dragged, and Live Ops works on a phone with its own spectrum view. The separate frequency index was removed, since every frequency is now reached from Live Ops.

- Live Ops: a layout that fills every screen size, with two draggable dividers.
- Live Ops: the selected frequency's pane, with a day-strip lid, replaced the all-channel transcript.
- Phones: Live Ops with a spectrum view, 44 px touch targets and layers above the status line.
- Spectrum: axis labels, a scale strip and dB numerals that thin to fit.
- Waterfall: shows only the history it has received and never invents rows.
- Feeds: node health fills the feed card telemetry.

## Sprint 3 · 2026-11-18
Every transmission on an enabled channel is now recorded and transcribed, and each frequency has its own page with a day strip, a week grid and a log. The site was hardened for the public web with viewer and admin roles and a login lockout, and phones got layouts of their own. Transcripts come from a local Whisper model, so they can be wrong, and node changes that need root on the Pi wait for the owner to install them.

- Recording: each transmission is saved as Ogg Opus and transcribed by faster-whisper.
- Frequency pages: identity, a day strip, a week grid and a paged log with playback.
- Login: a lockout after repeated failures, with a countdown, and separate viewer and admin passwords.
- Phones: land on SPOT, with phone layouts for login, the map and the station and trip panels.
- Radio: an overloaded node steps its gain down, and ghost key-ups from adjacent channels are dropped.
- Nodes: a node that stops sending samples is flagged as a fault.
- Audio: live audio ducks while a recorded clip plays.

## Sprint 2 · 2026-11-17
sdrviz moved to a public server, while the radios stay behind home routers as nodes that send their audio and spectrum out. A node is added in Settings and enrolled with a one-time key, so a receiver can join from anywhere without opening a port. Login lockout and database migrations were left for the next sprint.

- Radio: an FFT channelizer decodes all 91 AAR channels with room to spare on the Pi.
- Nodes: the sdrviz-node agent connects out to the server and streams audio and spectrum.
- Settings: nodes are added with a key shown once, and can be revoked or re-keyed.
- Settings: each node has a health view with link, lag, faults and events.
- Deploy: the app runs as Docker images on a Hetzner server behind Caddy.
- SPOT: a new trainspotting page shows the trains due at your position.
- Live Ops: tap to listen works on touch screens.

## Sprint 1 · 2026-11-13
Train data became trustworthy enough to chase a train with, because boards, trip pages and the map now agree on times, states and stations. Delays, non-stop passes and a train's real position are shown honestly instead of as a confident number that was wrong. The History and Stats screens were removed to keep the focus on live traffic.

- Boards: layover departures are estimated, and a train's state comes from its position.
- Stations: stops within 400 m merge into one station, with short names and no boilerplate.
- Trips and boards: non-stop passes read PASSES · DOES NOT STOP, with a PASSING tab.
- Delays: shown in brightness steps with a bar, and marked when a delay looks suspect.
- Map: a freshness mark replaced the MPH and AGE columns in the train list.
- Transit: MBTA and Brightline realtime were added, and VIA Rail was dropped.
- Header: chips warn while a source is warming up or has gone stale.

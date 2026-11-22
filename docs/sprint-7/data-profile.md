# Production transcript profile (read-only, 2026-11-22)

Measured on production (`/data/db/sdrviz.sqlite`, opened `mode=ro`) by the orchestrator, for the PM and the data
engineer's size estimates (the dev DB has no recordings).

- `recording`: 36,170 rows. `transcript_state`: done 26,530, empty 9,639 (27 %), pending 1.
- Non-empty transcripts: mean 58.7 chars, max 1,114.
- Volume: 6,700-9,600 recordings/day (310-390k transcript chars/day, about 80-100k tokens/day of raw text).
- Busiest hours: 570-670 recordings and 23-29k chars (about 6-7k tokens). A busy 3 h window is about 75-85k chars
  (about 20k tokens), above the proposed 60k-char 3 h cap: the digest input needs trimming/dedupe or a larger cap.
- Whisper phantoms among the most frequent texts: "Thank you." 556, "We'll be right back." 151, "Thank you very
  much." 37. Short radio acknowledgements are real speech and frequent: "Roger." 115, "Copy." 63 (+31 lower case),
  "Roger that." 42, "Copy that." 32. Fragments like "AMTK," 48 and "Station," 27.
- Columns: id, frequency_id, aar_channel, feed_id, feed_lat, feed_lon, started_at (UTC, naive), duration_s,
  audio_path, audio_bytes, audio_state, transcript, transcript_state, engine, created_at, node_id.
- Samples (garbled but useful): "Amtrak 2216, flag to heading in position for the brake set, over." / "AMTK office,
  we have a track for 2216 over. ... track 20, track 20. Roger that, I'm on the platform ..." / "And you wish to be a
  evening for lots of alcohol." (nonsense). Train numbers appear as digits ("2216").

import { api } from "$lib/api/client";
import type { RecordingRef } from "$lib/api/ai";
import type { Recording } from "$lib/types/recordings";

/**
 * The recording the shared player needs for a cited transmission. The panel knows only the id, the frequency and the
 * start time; the duration arrives with the audio file's own metadata.
 */
export function citationClip(item: RecordingRef): Recording {
  return {
    id: item.id,
    frequency_id: item.freq,
    aar_channel: null,
    feed_id: "",
    node_id: null,
    feed_lat: null,
    feed_lon: null,
    started_at: item.time,
    duration_s: 0,
    audio_bytes: 0,
    audio_state: "ok",
    audio_url: api.recordings.audioUrl(item.id),
    transcript: "",
    transcript_state: "done",
    engine: "",
  };
}

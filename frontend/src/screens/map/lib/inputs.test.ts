import { describe, expect, it } from "vitest";
import type { Feed } from "$lib/types/live";
import { feedLook } from "./inputs";

const feed = (over: Partial<Feed>): Feed => ({ id: "f", state: "ok", coverage_radius_km: 20, snr_db: 22.4, label: "", in_state_label: "", last_sample_age_s: 0, ...over }) as Feed;

describe("feedLook line 2", () => {
  it("is the SNR for a healthy feed (the range rings label the radius)", () => expect(feedLook(feed({}), 0).l2).toBe("SNR 22 dB"));
  it("is empty for a healthy feed with no SNR", () => expect(feedLook(feed({ snr_db: null }), 0).l2).toBe(""));
  it("is the fault label for a fault", () => expect(feedLook(feed({ state: "fault", label: "NO SAMPLES" }), 0).l2).toBe("NO SAMPLES"));
});

import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { bordersFrom, CODE_HIDE_ZOOM, placeCities, placeStateCodes, type Borders, type BorderLabelInput } from "./borders";
import { estimateMeasure } from "./measure";
import { bracketOffset, hitRadius, layoutStops, markHalf, visibleStops } from "./marks";
import type { Stop } from "$lib/types/transit";

const read = (name: string) => JSON.parse(readFileSync(new URL(`../../../../../data/geo/${name}.geojson`, import.meta.url), "utf-8"));

/** a flat test projection: 100 px per degree from (-80, 41) */
const project = ([lon, lat]: [number, number]): [number, number] => [(lon + 80) * 100, (41 - lat) * 100];

const city = (name: string, pop: number, tier: 1 | 2 | 3, at: [number, number]) => ({ name, state: "", pop, tier, at });
const fixture: Borders = {
  lines: { state: [], border: [], coast: [] },
  labels: [
    { code: "MD", name: "Maryland", at: [-76.8, 39.0] },
    { code: "DC", name: "District of Columbia", at: [-77.02, 38.9] },
    { code: "VA", name: "Virginia", at: [-78.5, 38.0] },
  ],
  cities: [city("Washington", 4_000_000, 1, [-77.0, 38.9]), city("Harrisburg", 500_000, 2, [-76.9, 40.3]), city("Annapolis", 80_000, 3, [-76.3, 38.5])],
};
const input = (k: number, avoid: BorderLabelInput["avoid"] = []): BorderLabelInput => ({ borders: fixture, project, width: 600, height: 400, k, measure: estimateMeasure, avoid });

describe("the generated files", () => {
  const borders = bordersFrom(read("states"), read("cities"));
  it("hold the state lines, the national border, a label per state and DC, and cities in three tiers", () => {
    expect(borders.lines.state.length).toBeGreaterThan(100);
    expect(borders.lines.border.length).toBeGreaterThan(0);
    expect(borders.labels.map((l) => l.code)).toEqual(expect.arrayContaining(["MD", "VA", "DC", "DE", "PA"]));
    expect(borders.labels).toHaveLength(51);
    expect(new Set(borders.cities.map((c) => c.tier))).toEqual(new Set([1, 2, 3]));
    expect(borders.cities.find((c) => c.name === "Baltimore")?.tier).toBe(1);
  });
});

describe("city tiers by zoom", () => {
  const names = (k: number) => placeCities(input(k)).map((c) => c.city.name);
  it("shows tier 1 always, tier 2 from 0.6, tier 3 from 2", () => {
    expect(names(0.3)).toEqual(["Washington"]);
    expect(names(0.6)).toEqual(["Washington", "Harrisburg"]);
    expect(names(2)).toEqual(["Washington", "Harrisburg", "Annapolis"]);
  });
  it("does not name a city twice when a nearby station already carries its name", () => {
    const named = [{ text: "WASHINGTON UNION STATION", at: [340, 260] as [number, number] }];
    expect(placeCities({ ...input(2), named }).map((c) => c.city.name)).not.toContain("Washington");
  });
  it("drops a city, mark and all, whose label would touch a station name", () => {
    const stationName = { x0: 290, y0: 200, x1: 400, y1: 220 }; // over Washington's label
    expect(placeCities(input(2, [stationName])).map((c) => c.city.name)).not.toContain("Washington");
  });
});

describe("state codes", () => {
  it("hide from zoom 4", () => {
    expect(placeStateCodes(input(CODE_HIDE_ZOOM - 0.1)).length).toBeGreaterThan(0);
    expect(placeStateCodes(input(CODE_HIDE_ZOOM))).toEqual([]);
  });
  it("keep 48 px from every other label and stay on screen", () => {
    const codes = placeStateCodes(input(1)).map((c) => c.label.code);
    expect(codes).toContain("MD");
    expect(codes).not.toContain("DC"); // 22 px from MD
    expect(placeStateCodes(input(1), placeCities(input(1))).map((c) => c.label.code)).not.toContain("DC");
  });
});

describe("station marks", () => {
  it("grow as the map zooms out", () => {
    expect([4, 2, 0.5].map((k) => markHalf("stop", k))).toEqual([4, 5, 6]);
    expect([4, 2, 0.5].map((k) => markHalf("intercity", k) * 2)).toEqual([12, 14, 16]);
    expect(bracketOffset("intercity", 0.5)).toBe(14);
    expect(hitRadius("stop", 5, false)).toBe(12);
    expect(hitRadius("stop", 5, true)).toBe(16);
  });

  const stop = (id: string, kind: "intercity" | "commuter", lon: number, routes = 1): Stop =>
    ({ id, source: "x", sources: ["x"], name: id, lat: 39, lon, kind, routes: Array.from({ length: routes }, (_, i) => `r${i}`) }) as Stop;
  const at = (s: Stop) => ({ s, at: project([s.lon, s.lat]) });

  it("keep intercity stations at altitude, one per 28 px, busiest first; commuter stops from 0.6", () => {
    const placed = [stop("a", "intercity", -77, 1), stop("b", "intercity", -76.95, 3), stop("c", "commuter", -76)].map(at);
    expect(visibleStops(placed, 0.1, null).map((p) => p.s.id)).toEqual(["b"]);
    expect(visibleStops(placed, 0.1, "a").map((p) => p.s.id)).toEqual(["a", "b"]);
    expect(visibleStops(placed, 0.6, null).map((p) => p.s.id)).toEqual(["b", "c"]);
  });
  it("name intercity stations from zoom 0.6", () => {
    const stops = [stop("a", "intercity", -77)];
    const base = { stops, project, width: 600, height: 400, avoid: [], selectedId: null, measure: estimateMeasure };
    expect(layoutStops({ ...base, k: 0.5 })[0].name).toBeNull();
    expect(layoutStops({ ...base, k: 0.6 })[0].name?.text).toBe("a");
  });
});

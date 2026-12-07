/**
 * State lines, state codes and major cities (docs/sprint-8/additions.md, A2 to A4). The geometry comes from
 * GET /geo/states and /geo/cities (tools/fetch_borders.py, Natural Earth); this module only decides what shows.
 */

import { dist, overlap, padRect, type Pt, type Rect } from "./geom";
import type { Measure } from "./measure";
import type { LonLat } from "./project";
import { thinByGrid } from "./transitView";

export interface StateLabel {
  code: string;
  name: string;
  at: LonLat;
}

export interface City {
  name: string;
  state: string;
  pop: number;
  tier: 1 | 2 | 3;
  at: LonLat;
}

export interface Borders {
  /** state lines, the national land border, and the coastline (drawn only while the regional layer is faded out) */
  lines: { state: LonLat[][]; border: LonLat[][]; coast: LonLat[][] };
  labels: StateLabel[];
  cities: City[];
}

interface Feature {
  properties: Record<string, unknown>;
  geometry: { type: string; coordinates: unknown };
}

/** The two collections as served, turned into what the map draws. */
export function bordersFrom(states: { features: Feature[] }, cities: { features: Feature[] }): Borders {
  const lines: Borders["lines"] = { state: [], border: [], coast: [] };
  const labels: StateLabel[] = [];
  for (const f of states.features) {
    const kind = f.properties.kind as string;
    if (kind === "label") labels.push({ code: f.properties.code as string, name: f.properties.name as string, at: f.geometry.coordinates as LonLat });
    else if (kind in lines) lines[kind as keyof Borders["lines"]].push(...(f.geometry.coordinates as LonLat[][]));
  }
  const towns = cities.features.map((f) => ({ ...(f.properties as Omit<City, "at">), at: f.geometry.coordinates as LonLat }));
  return { lines, labels, cities: towns };
}

/** State codes give way to the corridor names from this zoom. */
export const CODE_HIDE_ZOOM = 4;
/** A code keeps this far from any other label. */
export const CODE_CLEAR = 48;
/** Zoom from which each city tier shows: tier 1 always, tier 2 where the regional layer has faded in, tier 3 closer. */
export const TIER_ZOOM: Record<City["tier"], number> = { 1: 0, 2: 0.6, 3: 2 };
export const CITY_CELL = 120;
/** the + mark's half-size and the gap to the name */
const MARK = 3.5;
const GAP = 6;
const CAP = 10;
/** state codes: label face at 0.2em tracking (lab11 measures at 0.1em) */
const CODE_EXTRA_EM = 0.1;
const CODE_PX = 14;

export interface PlacedCity {
  city: City;
  pt: Pt;
  /** name baseline origin (text-anchor start) */
  x: number;
  y: number;
  box: Rect;
}

export interface PlacedCode {
  label: StateLabel;
  x: number;
  y: number;
}

export interface BorderLabelInput {
  borders: Borders;
  project: (p: LonLat) => Pt;
  width: number;
  height: number;
  k: number;
  measure: Measure;
  /** labels already on the map (station, terminal, line and stop names): a city or code that would touch one is dropped */
  avoid: Rect[];
  /** station names on the map: a city already named by a nearby station ("WASHINGTON UNION STATION") is not named twice */
  named?: { text: string; at: Pt }[];
}

/** How near a station name must be to stand in for its city. */
export const NAMED_BY_STATION_PX = 160;

const onScreen = ([x, y]: Pt, width: number, height: number, margin = 0): boolean => x >= -margin && x <= width + margin && y >= -margin && y <= height + margin;

/** Cities for this zoom, largest first, one per grid cell, none touching another label. */
export function placeCities({ borders, project, width, height, k, measure, avoid, named = [] }: BorderLabelInput): PlacedCity[] {
  const namedBy = (city: City, pt: Pt): boolean =>
    named.some((n) => dist(n.at, pt) < NAMED_BY_STATION_PX && n.text.toUpperCase().includes(city.name.toUpperCase()));
  const shown = borders.cities
    .filter((c) => k >= TIER_ZOOM[c.tier])
    .map((city) => ({ city, pt: project(city.at) }))
    .filter(({ pt }) => onScreen(pt, width, height))
    .filter(({ city, pt }) => !namedBy(city, pt))
    .sort((a, b) => b.city.pop - a.city.pop);
  const placed: PlacedCity[] = [];
  for (const { city, pt } of thinByGrid(shown, (c) => c.pt, CITY_CELL)) {
    const w = measure.tracked(city.name, "lab11");
    const x = pt[0] + MARK + GAP;
    const y = pt[1] + CAP / 2;
    const box: Rect = { x0: pt[0] - MARK - 2, y0: pt[1] - CAP / 2 - 3, x1: x + w + 2, y1: y + 3 };
    if (box.x1 > width || [...avoid, ...placed.map((p) => p.box)].some((r) => overlap(box, r))) continue;
    placed.push({ city, pt, x, y, box });
  }
  return placed;
}

/** State codes on screen below CODE_HIDE_ZOOM, each at least CODE_CLEAR px from every other label. */
export function placeStateCodes(input: BorderLabelInput, cities: PlacedCity[] = []): PlacedCode[] {
  const { borders, project, width, height, k, measure, avoid } = input;
  if (k >= CODE_HIDE_ZOOM) return [];
  const taken = [...avoid, ...cities.map((c) => c.box)];
  const placed: PlacedCode[] = [];
  for (const label of borders.labels) {
    const [x, y] = project(label.at);
    if (!onScreen([x, y], width, height, -8)) continue;
    const w = measure.tracked(label.code, "lab11") + label.code.length * CODE_EXTRA_EM * CODE_PX;
    const box: Rect = { x0: x - w / 2, y0: y - CAP, x1: x + w / 2, y1: y };
    if (taken.some((r) => overlap(padRect(box, CODE_CLEAR), r))) continue;
    taken.push(box);
    placed.push({ label, x, y });
  }
  return placed;
}

/** Whether the coastline shows: only while the regional water is not (it fades out as the regional layer does). */
export const coastOpacity = (regional: number): number => 1 - regional;

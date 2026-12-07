/**
 * Station mark sizes and which transit stops show at a zoom (docs/sprint-8/additions.md, A7 and A8). The marks are
 * drawn in screen pixels, larger the further out the map is, so a station stays findable at altitude.
 */

import { displayName } from "$lib/displayName";
import type { Stop } from "$lib/types/transit";
import { dist, type Pt, type Rect } from "./geom";
import type { Measure } from "./measure";
import type { LonLat } from "./project";
import { thinByGrid } from "./transitView";

export type MarkKind = "stop" | "intercity" | "terminal";

/** [zoom 4 and up, zoom 1 to 4, under zoom 1]: a circle's radius, or a diamond's or square's full size */
const SIZES: Record<MarkKind, [number, number, number]> = {
  stop: [4, 5, 6],
  intercity: [12, 14, 16],
  terminal: [12, 14, 16],
};

/** The size step for a zoom: 0 street (4 and up), 1 middle, 2 altitude (under 1). */
export const sizeStep = (k: number): 0 | 1 | 2 => (k >= 4 ? 0 : k >= 1 ? 1 : 2);

/** The mark's half-extent in px: the radius of a circle, half the size of a diamond or square. */
export function markHalf(kind: MarkKind, k: number): number {
  const size = SIZES[kind][sizeStep(k)];
  return kind === "stop" ? size : size / 2;
}

/** The selection bracket stands this far from the centre. */
export const bracketOffset = (kind: MarkKind, k: number): number => markHalf(kind, k) + 6;

/** A hit target at least r12 on the desktop and r16 on the phone, never smaller than the mark. */
export const hitRadius = (kind: MarkKind, k: number, phone: boolean): number => Math.max(phone ? 16 : 12, markHalf(kind, k) + 2);

export const COMMUTER_ZOOM = 0.6;
export const COMMUTER_THIN_BELOW = 2;
export const INTERCITY_CELL = 28;
export const COMMUTER_CELL = 20;
export const INTERCITY_NAME_ZOOM = 0.6;

export interface StopLike {
  id: string;
  kind: string;
  routes: string[];
}

/**
 * The stops drawn at zoom k: intercity at every zoom, one per 28 px (the busiest first); commuter from zoom 0.6, one per
 * 20 px below zoom 2. A thinned-out stop draws nothing. The selected stop always shows.
 */
export function visibleStops<T extends { s: StopLike; at: Pt }>(placed: T[], k: number, selectedId: string | null): T[] {
  const busiest = (a: T, b: T): number => b.s.routes.length - a.s.routes.length;
  const intercity = thinByGrid(placed.filter((p) => p.s.kind === "intercity").sort(busiest), (p) => p.at, INTERCITY_CELL);
  const commuterAll = k >= COMMUTER_ZOOM ? placed.filter((p) => p.s.kind !== "intercity").sort(busiest) : [];
  const commuter = k < COMMUTER_THIN_BELOW ? thinByGrid(commuterAll, (p) => p.at, COMMUTER_CELL) : commuterAll;
  const keep = new Set([...intercity, ...commuter].map((p) => p.s.id));
  if (selectedId) keep.add(selectedId);
  return placed.filter((p) => keep.has(p.s.id));
}

export const NAME_CELL = 120;
const NAME_DX = 6;
const NAME_CAP = 10;

export interface PlacedStop {
  s: Stop;
  at: Pt;
  /** the name drawn beside it, with its box (for the hit rect and for the city labels to keep clear of) */
  name: { text: string; x: number; y: number; box: Rect } | null;
}

export interface StopLayoutInput {
  stops: Stop[];
  project: (p: LonLat) => Pt;
  width: number;
  height: number;
  k: number;
  /** marks already on the map (the regional stations): a stop on top of one is not drawn again */
  avoid: Pt[];
  /** how close counts as "on top of", in px (the station merge radius at this zoom, never under 7) */
  avoidPx?: number;
  selectedId: string | null;
  measure: Measure;
}

/** Which stops draw at this zoom and which carry a name (intercity from zoom 0.6, every stop from zoom 6). */
export function layoutStops({ stops, project, width, height, k, avoid, avoidPx = 7, selectedId, measure }: StopLayoutInput): PlacedStop[] {
  const MARGIN = 20;
  const covered = (at: Pt): boolean => avoid.some((a) => dist(a, at) < Math.max(7, avoidPx));
  const onView = stops
    .map((s) => ({ s, at: project([s.lon, s.lat]) }))
    .filter(({ at }) => at[0] > -MARGIN && at[0] < width + MARGIN && at[1] > -MARGIN && at[1] < height + MARGIN)
    .filter(({ at, s }) => s.id === selectedId || !covered(at));
  const drawn = visibleStops(onView, k, selectedId);
  // a selected stop on top of a regional station shows its bracket; the station's own name already labels it
  const nameable = k >= INTERCITY_NAME_ZOOM ? drawn.filter(({ s, at }) => (s.kind === "intercity" || k >= 6) && !covered(at)) : [];
  const named = new Set(thinByGrid(nameable, (p) => p.at, NAME_CELL).map((p) => p.s.id));
  const names = drawn.map(({ s }) => s.name);
  return drawn.map(({ s, at }) => {
    if (!named.has(s.id)) return { s, at, name: null };
    const text = displayName(s, names);
    const x = at[0] + markHalf(s.kind === "intercity" ? "intercity" : "stop", k) + NAME_DX;
    const y = at[1] + 4;
    const w = measure.tracked(text, "lab11");
    return { s, at, name: { text, x, y, box: { x0: x - 2, y0: y - NAME_CAP - 3, x1: x + w + 2, y1: y + 3 } } };
  });
}

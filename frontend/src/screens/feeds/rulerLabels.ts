/**
 * The channel numerals under the inspector spectrum. Adjacent channels sit closer than a numeral is wide, so
 * consecutive channels share one range label (16 and 17 read "16-17") and a label that would still touch the one
 * before it is dropped; its tick stays.
 */

const CHAR_PX = 6.6;
const CLEAR_PX = 8;

export interface HeardLabels {
  /** channels that keep their own numeral, drawn by the shared ruler */
  singles: number[];
  /** range labels, at ruler-local x */
  ranges: { x: number; text: string }[];
}

const pad2 = (n: number): string => String(n).padStart(2, "0");

/** Split the heard channels into runs of consecutive numbers. */
function runsOf(channels: number[]): number[][] {
  const runs: number[][] = [];
  for (const ch of [...channels].sort((a, b) => a - b)) {
    const run = runs.at(-1);
    if (run && run.at(-1) === ch - 1) run.push(ch);
    else runs.push([ch]);
  }
  return runs;
}

export function heardLabels(heard: number[], xOf: (ch: number) => number): HeardLabels {
  const singles: number[] = [];
  const ranges: HeardLabels["ranges"] = [];
  let edge = -Infinity;
  for (const run of runsOf(heard)) {
    const first = run[0];
    const last = run[run.length - 1];
    const text = run.length > 1 ? `${pad2(first)}-${pad2(last)}` : pad2(first);
    const x = (xOf(first) + xOf(last)) / 2;
    const half = (text.length * CHAR_PX) / 2;
    if (x - half < edge + CLEAR_PX) continue;
    edge = x + half;
    if (run.length > 1) ranges.push({ x, text });
    else singles.push(first);
  }
  return { singles, ranges };
}

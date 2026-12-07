import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseChangelog, problems, sentences } from "./changelog";

const real = readFileSync(new URL("../../../../docs/CHANGELOG.md", import.meta.url), "utf-8");

const entry = (summary: string, bullets: number, heading = "Sprint 9 · 2026-12-20") =>
  `## ${heading}\n${summary}\n\n${Array.from({ length: bullets }, (_, i) => `- Item ${i + 1}.`).join("\n")}\n`;
const THREE = "One thing changed. It matters to you. Nothing is waiting.";

describe("docs/CHANGELOG.md", () => {
  const entries = parseChangelog(real);
  it("keeps every rule: a date, a three-sentence summary, at most seven bullets, newest first", () => {
    expect(problems(entries)).toEqual([]);
  });
  it("has an entry for every sprint, newest first", () => {
    expect(entries.map((e) => e.title).slice(-1)).toEqual(["Sprint 1"]);
    expect(entries[0].date >= entries.at(-1)!.date).toBe(true);
  });
});

describe("the rules fail when broken", () => {
  it("eight bullets", () => {
    expect(problems(parseChangelog(entry(THREE, 8)))).toEqual(["Sprint 9: 8 bullets (at most 7)"]);
  });
  it("four sentences", () => {
    expect(problems(parseChangelog(entry(`${THREE} One more.`, 3)))).toEqual(["Sprint 9: summary has 4 sentences (exactly 3)"]);
  });
  it("a missing date", () => {
    expect(problems(parseChangelog(entry(THREE, 3, "Sprint 9")))).toEqual(["Sprint 9: no date"]);
  });
  it("entries out of date order", () => {
    const source = entry(THREE, 2, "Sprint 1 · 2026-11-13") + entry(THREE, 2, "Sprint 2 · 2026-11-17");
    expect(problems(parseChangelog(source))).toEqual(["Sprint 2: dated after the entry above it"]);
  });
});

describe("sentences", () => {
  it("does not split on decimals or e.g.", () => {
    expect(sentences("Version 0.1.0 shipped, e.g. on the Pi. It runs at 1.5 MS/s! Why?")).toHaveLength(3);
  });
});

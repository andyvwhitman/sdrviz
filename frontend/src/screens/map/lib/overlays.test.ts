import { describe, expect, it } from "vitest";
import { countOnly, heroTerse, listFoldedByDefault } from "./overlays";

const view = (stageWidth: number, panelWidth = 0, mode: "geo" | "schematic" = "geo", aiWidth = 0) => ({ stageWidth, panelWidth, aiWidth, mode });

describe("listFoldedByDefault", () => {
  it("is open on a wide stage", () => expect(listFoldedByDefault(view(2138))).toBe(false));
  it("folds under 1400", () => expect(listFoldedByDefault(view(1399))).toBe(true));
  it("stays open at exactly 1400 with no panel", () => expect(listFoldedByDefault(view(1400))).toBe(false));
  it("folds with a panel docked under 1700", () => {
    expect(listFoldedByDefault(view(1699, 440))).toBe(true);
    expect(listFoldedByDefault(view(1700, 440))).toBe(false);
  });
  it("folds in schematic mode", () => expect(listFoldedByDefault(view(2138, 0, "schematic"))).toBe(true));
});

describe("countOnly", () => {
  it("is full when there is room", () => expect(countOnly(view(1295))).toBe(false));
  it("shrinks when the panel leaves under 900", () => {
    expect(countOnly(view(1295, 440))).toBe(true);
    expect(countOnly(view(1340, 440))).toBe(false);
  });
  it("shrinks with the AI panel docked at 1280 and 1100, not at 1920", () => {
    expect(countOnly(view(1670, 659, "geo", 659))).toBe(true);
    expect(countOnly(view(1670, 677, "geo", 677))).toBe(true);
    expect(countOnly(view(1805, 467, "geo", 467))).toBe(false);
  });
  it("reads the same with the map panel open as well as the AI panel", () => {
    // the caller passes max(map panel, AI dock), so the 440 px map panel changes nothing
    expect(countOnly(view(1670, Math.max(440, 659), "geo", 659))).toBe(countOnly(view(1670, 659, "geo", 659)));
  });
});

describe("heroTerse", () => {
  it("only with the AI panel docked and little room", () => {
    expect(heroTerse(view(1247, 505, "geo", 505))).toBe(true);
    expect(heroTerse(view(1381, 545, "geo", 545))).toBe(false);
    expect(heroTerse(view(1000, 0))).toBe(false);
  });
});

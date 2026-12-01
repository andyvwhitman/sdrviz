import { describe, expect, it } from "vitest";
import { heardLabels } from "./rulerLabels";

const xOf = (ch: number): number => ch * 6;

describe("heardLabels", () => {
  it("keeps a lone channel as it is", () => {
    expect(heardLabels([8, 40], xOf)).toEqual({ singles: [8, 40], ranges: [] });
  });

  it("groups consecutive channels into a range", () => {
    expect(heardLabels([16, 17], xOf)).toEqual({ singles: [], ranges: [{ x: 99, text: "16-17" }] });
  });

  it("drops a label that would touch the one before it", () => {
    const labels = heardLabels([22, 23, 25, 28], xOf);
    expect(labels.ranges.map((r) => r.text)).toEqual(["22-23"]);
    expect(labels.singles).toEqual([28]);
  });
});

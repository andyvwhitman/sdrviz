// @vitest-environment jsdom
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { flushSync, mount, unmount } from "svelte";
import { afterEach, describe, expect, it } from "vitest";
import type { Citation } from "$lib/api/ai";
import AnswerText from "./AnswerText.svelte";
import { holdBackOpenMarker, parseAnswer, splitCitations, type Block, type Segment } from "./answer";

const text = (segments: Segment[]): string => segments.map((s) => (s.type === "text" ? s.text : `<${s.id}>`)).join("");
const para = (block: Block): string => (block.kind === "p" ? text(block.segments) : "");

describe("parseAnswer: blocks", () => {
  it("splits paragraphs on blank lines and keeps single newlines", () => {
    const blocks = parseAnswer("First line\nsecond line\n\nNext paragraph");
    expect(blocks.map(para)).toEqual(["First line\nsecond line", "Next paragraph"]);
  });

  it("reads an unordered list, with any of the three markers", () => {
    for (const marker of ["-", "*", "+"]) {
      const [block] = parseAnswer(`${marker} one\n${marker} two`);
      expect(block.kind).toBe("ul");
      expect(block.kind === "ul" && block.items.map(text)).toEqual(["one", "two"]);
    }
  });

  it("reads an ordered list with either numbering style", () => {
    const [a] = parseAnswer("1. first\n2. second");
    const [b] = parseAnswer("1) first\n2) second");
    expect(a.kind === "ol" && a.items.map(text)).toEqual(["first", "second"]);
    expect(b.kind).toBe("ol");
  });

  it("keeps lists to one level: a deeper line joins the item above", () => {
    const [block] = parseAnswer("- parent\n    - child");
    expect(block.kind === "ul" && block.items.map(text)).toEqual(["parent\n- child"]);
  });

  it("makes a block that mixes list and prose a paragraph", () => {
    expect(parseAnswer("Intro:\n- one").map((b) => b.kind)).toEqual(["p"]);
  });

  it("leaves text with no markup unchanged", () => {
    const plain = "K Tower gave a 30 mph slow order at 14:05. Nothing else.";
    expect(parseAnswer(plain).map(para)).toEqual([plain]);
  });
});

describe("parseAnswer: stripped markup", () => {
  it("removes bold and italic marks and keeps the words", () => {
    expect(para(parseAnswer("**Slow order** and __held__ and *near* and _CP Landover_")[0])).toBe("Slow order and held and near and CP Landover");
  });

  it("leaves underscores and asterisks inside words and sums alone", () => {
    expect(para(parseAnswer("train_2216 on channel_5, 3 * 4 * 5")[0])).toBe("train_2216 on channel_5, 3 * 4 * 5");
  });

  it("drops the hashes of a heading line", () => {
    expect(para(parseAnswer("## Summary\nbody")[0])).toBe("Summary\nbody");
  });

  it("drops backticks and the fence lines of a code block", () => {
    expect(para(parseAnswer("Use `ls` here")[0])).toBe("Use ls here");
    expect(para(parseAnswer("```\nline one\nline two\n```")[0])).toBe("line one\nline two");
  });

  it("shows a Markdown link as text followed by its address, never as a link", () => {
    expect(para(parseAnswer("see [the yard](https://evil.example/x) now")[0])).toBe("see the yard (https://evil.example/x) now");
  });
});

describe("citation markers", () => {
  it("turns one marker into a chip between its words", () => {
    expect(splitCitations("said so [rec:41207].")).toEqual([
      { type: "text", text: "said so " },
      { type: "cite", id: 41207 },
      { type: "text", text: "." },
    ]);
  });

  it("makes one chip per id, in both forms of a double marker", () => {
    expect(text(splitCitations("[rec:41207, rec:41213]"))).toBe("<41207><41213>");
    expect(text(splitCitations("[rec:41207, 41213]"))).toBe("<41207><41213>");
    expect(text(splitCitations("[rec: 7 ,rec: 8 , 9]"))).toBe("<7><8><9>");
  });

  it("works next to punctuation", () => {
    expect(text(splitCitations("(see [rec:5]), and [rec:6]; then [rec:7]!"))).toBe("(see <5>), and <6>; then <7>!");
  });

  it("leaves text that only looks like a marker as text", () => {
    expect(text(splitCitations("[rec:abc] [rec:] [recording 5] [5]"))).toBe("[rec:abc] [rec:] [recording 5] [5]");
  });

  it("finds markers inside list items too", () => {
    const [list] = parseAnswer("- one [rec:1]\n- two [rec:2]");
    expect(list.kind === "ul" && list.items.map(text)).toEqual(["one <1>", "two <2>"]);
  });
});

describe("streaming", () => {
  it("holds back a marker that is still being written", () => {
    for (const open of ["[", "[r", "[rec", "[rec:", "[rec:412", "[rec:412, rec:4"]) expect(holdBackOpenMarker(`so far ${open}`)).toBe("so far ");
  });

  it("shows a marker once it closes, and an ordinary bracket at once", () => {
    expect(holdBackOpenMarker("done [rec:41207]")).toBe("done [rec:41207]");
    expect(holdBackOpenMarker("a [note] here")).toBe("a [note] here");
    expect(holdBackOpenMarker("a [note")).toBe("a [note");
  });

  it("gives up on a marker that stays open for 40 characters", () => {
    const long = `[rec:${"1".repeat(40)}`;
    expect(holdBackOpenMarker(`x ${long}`)).toBe(`x ${long}`);
  });

  it("renders no half-marker when a marker is split across two deltas", () => {
    const first = parseAnswer("Heard on K TOWER [rec:41", { streaming: true });
    expect(first.map(para)).toEqual(["Heard on K TOWER "]);
    const second = parseAnswer("Heard on K TOWER [rec:41207] then", { streaming: true });
    expect(second.map(para)).toEqual(["Heard on K TOWER <41207> then"]);
  });
});

// ---- the component: what reaches the DOM -------------------------------------------------------------------------

let app: ReturnType<typeof mount> | undefined;
afterEach(() => {
  if (app) unmount(app);
  app = undefined;
  document.body.innerHTML = "";
});

function render(props: { text: string; citations?: Citation[] | null; streaming?: boolean; unknown?: "unverified" | "plain" }): HTMLElement {
  const target = document.createElement("div");
  document.body.append(target);
  app = mount(AnswerText, { target, props });
  flushSync();
  return target;
}

const item = (id: number, verified = true): Citation => ({ id, time: "2026-11-22T14:03:12-05:00", freq: "amtk-k-tower", label: "K TOWER", verified });

describe("AnswerText", () => {
  it("shows <script> and <img onerror> as visible text, not as elements", () => {
    const target = render({ text: 'Heard <script>alert(1)</script> and <img src=x onerror="alert(2)">' });
    expect(target.querySelector("script, img")).toBeNull();
    expect(target.textContent).toContain("<script>alert(1)</script>");
    expect(target.textContent).toContain('<img src=x onerror="alert(2)">');
  });

  it("makes no link from a Markdown link or a bare address", () => {
    const target = render({ text: "[click](https://evil.example) or https://evil.example/path" });
    expect(target.querySelector("a")).toBeNull();
    expect(target.textContent).toContain("click (https://evil.example) or https://evil.example/path");
  });

  it("keeps the words around a chip with no extra spaces", () => {
    const target = render({ text: "said [rec:1]." , citations: [item(1)] });
    expect(target.querySelector("p")?.textContent?.replace(/\s+/g, " ").trim()).toMatch(/^said .+\.$/);
    expect(target.querySelectorAll(".rc--ok")).toHaveLength(1);
  });

  it("draws a verified chip with a play and a link half, and the link goes to the frequency at that moment", () => {
    const target = render({ text: "[rec:1]", citations: [item(1)] });
    expect(target.querySelector("button.rc__play")?.getAttribute("aria-label")).toBe("Play 14:03:12 on K TOWER");
    const link = target.querySelector<HTMLAnchorElement>("a.rc__link");
    expect(link?.getAttribute("href")).toBe("/frequency/amtk-k-tower?at=2026-11-22T19%3A03%3A12.000Z");
  });

  it("draws pending chips (dashed, no buttons) until the citations arrive", () => {
    const target = render({ text: "[rec:1] and [rec:2]", citations: null, streaming: true });
    expect(target.querySelectorAll(".rc--pending")).toHaveLength(2);
    expect(target.querySelector("button, a")).toBeNull();
  });

  it("strikes through an unverified chip and plays nothing: it is not a button", () => {
    const target = render({ text: "[rec:1] [rec:2] [rec:3]", citations: [item(1), item(2, false)] });
    expect(target.querySelectorAll(".rc--ok")).toHaveLength(1);
    const bad = target.querySelectorAll<HTMLElement>(".rc--unverified");
    expect(bad).toHaveLength(2); // the unverified item and the id the server never mentioned
    for (const chip of bad) {
      expect(chip.querySelector("button, a")).toBeNull();
      expect(chip.getAttribute("aria-label")).toMatch(/^Unverified citation: recording \d+ was not among what the AI read\. It may be wrong\.$/);
    }
    expect(bad[1].textContent).toContain("REC 3");
  });

  it("shows an id a digest does not know as plain text, with no struck-out chip", () => {
    const target = render({ text: "see [rec:9]", citations: [item(1)], unknown: "plain" });
    expect(target.querySelector(".rc")).toBeNull();
    expect(target.textContent).toContain("REC 9");
  });

  it("draws a static caret only while streaming", () => {
    expect(render({ text: "so far", streaming: true }).querySelector(".an__caret")).not.toBeNull();
    document.body.innerHTML = "";
    expect(render({ text: "so far" }).querySelector(".an__caret")).toBeNull();
  });
});

describe("the AI components never reach for HTML", () => {
  it("has no {@html} or innerHTML in lib/components/ai", () => {
    const files = readdirSync(__dirname).filter((name) => /\.(svelte|ts)$/.test(name) && !name.endsWith(".test.ts"));
    expect(files.length).toBeGreaterThan(5);
    for (const name of files) {
      const source = readFileSync(join(__dirname, name), "utf8");
      expect(source, name).not.toContain("{@html");
      expect(source, name).not.toContain("innerHTML");
    }
  });
});

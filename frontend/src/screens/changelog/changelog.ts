/**
 * docs/CHANGELOG.md as entries: one H2 per update ("Sprint 7 · 2026-11-22"), a three-sentence summary, at most seven
 * bullets (docs/sprint-8/additions.md, A10 and A11). `problems` states the rules the test holds every entry to.
 */

import { marked, type Tokens } from "marked";

export interface Entry {
  title: string;
  /** YYYY-MM-DD, or "" when the heading has none */
  date: string;
  summary: string;
  bullets: string[];
}

export const MAX_BULLETS = 7;
export const SUMMARY_SENTENCES = 3;

const DATE = /^\d{4}-\d{2}-\d{2}$/;

export function parseChangelog(source: string): Entry[] {
  const entries: Entry[] = [];
  for (const token of marked.lexer(source)) {
    if (token.type === "heading" && (token as Tokens.Heading).depth === 2) {
      const [title, date = ""] = (token as Tokens.Heading).text.split(" · ").map((s) => s.trim());
      entries.push({ title, date: DATE.test(date) ? date : "", summary: "", bullets: [] });
      continue;
    }
    const entry = entries.at(-1);
    if (!entry) continue;
    if (token.type === "paragraph") entry.summary = [entry.summary, (token as Tokens.Paragraph).text.replace(/\s+/g, " ").trim()].filter(Boolean).join(" ");
    if (token.type === "list") entry.bullets.push(...(token as Tokens.List).items.map((item) => item.text.trim()));
  }
  return entries;
}

/** Sentences end at ".", "?" or "!" before a space or the end; a decimal point and "e.g." do not end one. */
export function sentences(text: string): string[] {
  const guarded = text.replace(/\be\.g\./gi, "e․g․").replace(/(\d)\.(\d)/g, "$1․$2");
  return guarded
    .split(/(?<=[.?!])(?:\s+|$)/)
    .map((s) => s.trim())
    .filter(Boolean);
}

/** What is wrong with the changelog, one line per broken rule; empty when it is fine. */
export function problems(entries: Entry[]): string[] {
  const out: string[] = [];
  if (entries.length === 0) out.push("no entries");
  entries.forEach((e, i) => {
    if (!e.date) out.push(`${e.title}: no date`);
    if (e.bullets.length > MAX_BULLETS) out.push(`${e.title}: ${e.bullets.length} bullets (at most ${MAX_BULLETS})`);
    const n = sentences(e.summary).length;
    if (n !== SUMMARY_SENTENCES) out.push(`${e.title}: summary has ${n} sentences (exactly ${SUMMARY_SENTENCES})`);
    const previous = entries[i - 1];
    if (previous?.date && e.date && e.date > previous.date) out.push(`${e.title}: dated after the entry above it`);
  });
  return out;
}

/**
 * The answer renderer's parser. Model text and digest summaries are untrusted (a transmission can carry words from
 * the air), so this turns them into plain data: paragraphs, one-level lists and citation markers. The components draw
 * that data as Svelte text nodes. Nothing here produces HTML, and no link from model text is ever made clickable.
 */

export type Segment = { type: "text"; text: string } | { type: "cite"; id: number };
export type Block =
  | { kind: "p"; segments: Segment[] }
  | { kind: "ul" | "ol"; items: Segment[][] };

/** `[rec:41207]`, `[rec:41207, rec:41213]`, `[rec:41207, 41213]` */
const MARKER = /\[rec:\s*(\d+)((?:\s*,\s*(?:rec:)?\s*\d+)*)\]/g;
const BULLET = /^ {0,3}[-*+] +/;
const NUMBERED = /^ {0,3}\d+[.)] +/;
/** how far past a `[` a marker may still be open before it is taken for plain text */
const MARKER_REACH = 40;

/** Markup the model may write that this app does not draw: shown without the marks, never as bold or a link. */
function stripLine(line: string): string {
  return line
    .replace(/^ {0,3}#{1,6} +/, "")
    .replace(/`/g, "")
    .replace(/\[([^\]\n]+)\]\(([^)\s]+)\)/g, "$1 ($2)")
    .replace(/\*\*(?=\S)(.+?)(?<=\S)\*\*/g, "$1")
    .replace(/__(?=\S)(.+?)(?<=\S)__/g, "$1")
    .replace(/(?<![\w*])\*(?=[^\s*])([^*\n]*[^\s*])\*(?![\w*])/g, "$1")
    .replace(/(?<![\w_])_(?=[^\s_])([^_\n]*[^\s_])_(?![\w_])/g, "$1");
}

/** Text with its citation markers cut out: text segments and one cite segment per id. */
export function splitCitations(text: string): Segment[] {
  const segments: Segment[] = [];
  let last = 0;
  for (const match of text.matchAll(MARKER)) {
    if (match.index > last) segments.push({ type: "text", text: text.slice(last, match.index) });
    const ids = `${match[1]}${match[2]}`.match(/\d+/g) ?? [];
    for (const id of ids) segments.push({ type: "cite", id: Number(id) });
    last = match.index + match[0].length;
  }
  if (last < text.length) segments.push({ type: "text", text: text.slice(last) });
  return segments;
}

/** While text streams, a marker still being written (`[`, `[rec`, `[rec:412`) is held back until it closes. */
export function holdBackOpenMarker(text: string): string {
  const open = text.lastIndexOf("[");
  if (open === -1) return text;
  const tail = text.slice(open);
  if (tail.length >= MARKER_REACH || !/^\[(?:|r|re|rec|rec:[\s\d,rec:]*)$/.test(tail)) return text;
  return text.slice(0, open);
}

/** The lines of a block as list items, or null when the block is not a list of that kind. */
function listItems(lines: string[], marker: RegExp): string[] | null {
  if (!marker.test(lines[0])) return null;
  const items: string[] = [];
  for (const line of lines) {
    if (marker.test(line)) items.push(line.replace(marker, ""));
    else if (/^(?: {4,}|\t)/.test(line)) items[items.length - 1] += `\n${line.trim()}`; // one level: deeper joins the item above
    else return null;
  }
  return items;
}

/** Fenced code: the fence lines go, the lines between stay. */
const withoutFences = (lines: string[]): string[] => lines.filter((line) => !/^ {0,3}(```|~~~)/.test(line));

const LISTS = [["ul", BULLET], ["ol", NUMBERED]] as const;

function parseBlock(lines: string[]): Block {
  for (const [kind, marker] of LISTS) {
    const items = listItems(lines, marker);
    if (items) return { kind, items: items.map((item) => splitCitations(stripLine(item))) };
  }
  return { kind: "p", segments: splitCitations(lines.map(stripLine).join("\n")) };
}

export function parseAnswer(text: string, { streaming = false } = {}): Block[] {
  const source = (streaming ? holdBackOpenMarker(text) : text).replace(/\r\n?/g, "\n");
  return source
    .split(/\n[ \t]*\n+/)
    .map((raw) => withoutFences(raw.replace(/^\n+|\n+$/g, "").split("\n")))
    .filter((lines) => lines.some((line) => line.trim()))
    .map(parseBlock);
}

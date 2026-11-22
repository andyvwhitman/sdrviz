import { describe, expect, it } from "vitest";
import { readSse, SseParser, type SseEvent } from "./sse";

const encoder = new TextEncoder();

/** a response body that delivers the given chunks one after another */
function body(chunks: (string | Uint8Array)[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(typeof chunk === "string" ? encoder.encode(chunk) : chunk);
      controller.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>): Promise<SseEvent[]> {
  const events: SseEvent[] = [];
  for await (const event of readSse(stream)) events.push(event);
  return events;
}

const block = (event: string, data: unknown): string => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

describe("SseParser", () => {
  it("reads one event", () => {
    expect(new SseParser().push(block("text", { delta: "Hi" }))).toEqual([{ event: "text", data: { delta: "Hi" } }]);
  });

  it("joins an event split across chunks, at any point", () => {
    const whole = block("text", { delta: "split me" });
    for (let cut = 1; cut < whole.length; cut++) {
      const parser = new SseParser();
      expect([...parser.push(whole.slice(0, cut)), ...parser.push(whole.slice(cut))]).toEqual([{ event: "text", data: { delta: "split me" } }]);
    }
  });

  it("returns several events from one chunk, in order", () => {
    const events = new SseParser().push(block("start", { conversation_id: "c1" }) + block("text", { delta: "a" }) + block("done", { stop_reason: "end_turn" }));
    expect(events.map((e) => e.event)).toEqual(["start", "text", "done"]);
  });

  it("ignores `: ping` comments, alone or between events", () => {
    const parser = new SseParser();
    expect(parser.push(": ping\n\n")).toEqual([]);
    expect(parser.push(`${block("text", { delta: "a" })}: ping\n\n${block("text", { delta: "b" })}`)).toHaveLength(2);
  });

  it("takes CRLF line endings, even when the pair is cut between chunks", () => {
    const parser = new SseParser();
    expect(parser.push('event: text\r\ndata: {"delta":"x"}\r')).toEqual([]);
    expect(parser.push("\n\r\n")).toEqual([{ event: "text", data: { delta: "x" } }]);
  });

  it("joins several data lines and keeps text that is not JSON", () => {
    expect(new SseParser().push("event: note\ndata: one\ndata: two\n\n")).toEqual([{ event: "note", data: "one\ntwo" }]);
  });

  it("names an event with no name `message`", () => {
    expect(new SseParser().push('data: {"a":1}\n\n')).toEqual([{ event: "message", data: { a: 1 } }]);
  });

  it("flushes a last block that never got its blank line", () => {
    const parser = new SseParser();
    expect(parser.push('event: done\ndata: {"stop_reason":"end_turn"}\n')).toEqual([]);
    expect(parser.flush()).toEqual([{ event: "done", data: { stop_reason: "end_turn" } }]);
  });
});

describe("readSse", () => {
  it("reads a whole stream, with a ping in it", async () => {
    const events = await collect(body([block("start", { conversation_id: "c1" }), ": ping\n\n", block("text", { delta: "hi" }), block("done", { stop_reason: "end_turn", cost_usd: 0.1 })]));
    expect(events.map((e) => e.event)).toEqual(["start", "text", "done"]);
  });

  it("ends cleanly after an `error` event", async () => {
    const events = await collect(body([block("text", { delta: "a" }), block("error", { code: "upstream_error", message: "x" })]));
    expect(events.at(-1)).toEqual({ event: "error", data: { code: "upstream_error", message: "x" } });
  });

  it("ends, with what it has, when the stream stops with no `done`", async () => {
    const events = await collect(body([block("text", { delta: "a" })]));
    expect(events).toEqual([{ event: "text", data: { delta: "a" } }]);
  });

  it("does not break a multi-byte character cut between two chunks", async () => {
    const bytes = encoder.encode(block("text", { delta: "café – ok" }));
    const cut = bytes.indexOf(0xc3) + 1; // between the two bytes of the e-acute
    const events = await collect(body([bytes.slice(0, cut), bytes.slice(cut)]));
    expect(events).toEqual([{ event: "text", data: { delta: "café – ok" } }]);
  });
});

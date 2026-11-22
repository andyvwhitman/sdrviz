/**
 * A reader for Server-Sent Events over a `fetch` response. EventSource cannot POST, so the AI chat reads the body
 * stream itself. The format is small: blocks of `field: value` lines separated by a blank line; a line that starts
 * with `:` is a comment (the server's `: ping` keep-alive).
 */

export interface SseEvent {
  /** the `event:` name; "message" when the block has none */
  event: string;
  /** the `data:` lines joined with newlines, parsed as JSON when they are JSON, else the raw text */
  data: unknown;
}

/** a blank line ends an event, whichever line ending the server uses */
const BLANK_LINE = /\r\n\r\n|\n\n|\r\r/;

function parseBlock(block: string): SseEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split(/\r\n|\r|\n/)) {
    if (line === "" || line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    const value = colon === -1 ? "" : line.slice(colon + 1).replace(/^ /, "");
    if (field === "event") event = value;
    else if (field === "data") data.push(value);
  }
  if (!data.length) return null; // a comment-only block, such as a ping
  const text = data.join("\n");
  try {
    return { event, data: JSON.parse(text) };
  } catch {
    return { event, data: text };
  }
}

/** Feed it text as it arrives, in any chunking; it returns the events that are complete. */
export class SseParser {
  private buffer = "";

  push(chunk: string): SseEvent[] {
    this.buffer += chunk;
    const blocks = this.buffer.split(BLANK_LINE);
    this.buffer = blocks.pop() ?? "";
    return blocks.flatMap((block) => {
      const event = parseBlock(block);
      return event ? [event] : [];
    });
  }

  /** The stream ended: a last block with no closing blank line still counts. */
  flush(): SseEvent[] {
    const rest = this.buffer;
    this.buffer = "";
    const event = rest.trim() ? parseBlock(rest) : null;
    return event ? [event] : [];
  }
}

/** The events of a response body, as they arrive. Ends when the stream ends, whatever the last event was. */
export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  const parser = new SseParser();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      yield* parser.push(decoder.decode(value, { stream: true }));
    }
    yield* parser.push(decoder.decode());
    yield* parser.flush();
  } finally {
    reader.releaseLock();
  }
}

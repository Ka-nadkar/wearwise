import { describe, expect, it } from 'vitest';
import { readNdjson } from './ndjson.js';

const encoder = new TextEncoder();

/** A response whose body arrives in the given chunks, as a slow network would deliver it. */
function responseOf(...chunks) {
  const body = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(typeof chunk === 'string' ? encoder.encode(chunk) : chunk);
      controller.close();
    },
  });
  return new Response(body);
}

async function collect(response) {
  const events = [];
  for await (const event of readNdjson(response)) events.push(event);
  return events;
}

describe('readNdjson', () => {
  it('yields one object per line', async () => {
    const events = await collect(responseOf('{"type":"meta"}\n{"type":"product"}\n'));
    expect(events).toEqual([{ type: 'meta' }, { type: 'product' }]);
  });

  it('waits for the rest of a line that was cut between two chunks', async () => {
    const events = await collect(responseOf('{"type":"pri', 'ces","n":1}\n{"type"', ':"done"}\n'));
    expect(events).toEqual([{ type: 'prices', n: 1 }, { type: 'done' }]);
  });

  it('does not break a character that arrives in two pieces', async () => {
    const bytes = encoder.encode('{"title":"Birkenstock 119,99 €"}\n');
    const cut = bytes.indexOf(0xe2) + 1; // in the middle of the three bytes of "€"
    const events = await collect(responseOf(bytes.slice(0, cut), bytes.slice(cut)));
    expect(events).toEqual([{ title: 'Birkenstock 119,99 €' }]);
  });

  it('reads a last line that has no newline', async () => {
    expect(await collect(responseOf('{"a":1}\n{"b":2}'))).toEqual([{ a: 1 }, { b: 2 }]);
  });

  it('skips blank lines', async () => {
    expect(await collect(responseOf('\n{"a":1}\n\n   \n{"b":2}\n'))).toEqual([{ a: 1 }, { b: 2 }]);
  });

  it('says so in plain words when a line is not JSON', async () => {
    await expect(collect(responseOf('<html>Bad gateway</html>\n'))).rejects.toThrow('could not be read');
  });

  it('stops the download when the reader stops early', async () => {
    let cancelled = false;
    const body = new ReadableStream({
      pull(controller) {
        controller.enqueue(encoder.encode('{"a":1}\n'));
      },
      cancel() {
        cancelled = true;
      },
    });
    for await (const event of readNdjson(new Response(body))) {
      expect(event).toEqual({ a: 1 });
      break;
    }
    expect(cancelled).toBe(true);
  });
});

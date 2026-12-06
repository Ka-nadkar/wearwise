import { afterEach, describe, expect, it, vi } from 'vitest';
import { analyze, ApiError, getConfig, rejectOffer, removeWatchItem, restoreOffers, saveToWatchlist } from './api.js';

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

function stubFetch(handler) {
  const fetchMock = vi.fn(handler);
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe('requests', () => {
  it('returns the JSON of a successful answer', async () => {
    stubFetch(() => json({ mode: 'demo', samples: [] }));
    expect(await getConfig()).toEqual({ mode: 'demo', samples: [] });
  });

  it('turns an error answer into an error that carries the sentence from the server', async () => {
    stubFetch(() => json({ detail: 'That analysis has expired. Analyse the link again, then save it.' }, 409));
    const error = await saveToWatchlist('https://shop.example/p/1').catch((caught) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe('That analysis has expired. Analyse the link again, then save it.');
    expect(error.status).toBe(409);
  });

  it('uses a generic sentence when the error answer is not JSON', async () => {
    stubFetch(() => new Response('<html>Bad gateway</html>', { status: 502 }));
    await expect(getConfig()).rejects.toThrow('The server answered with an error (502).');
  });

  it('explains a server that cannot be reached', async () => {
    stubFetch(() => {
      throw new TypeError('Failed to fetch');
    });
    await expect(getConfig()).rejects.toThrow('Cannot reach the Wearwise server');
  });

  it('returns null for an answer without a body', async () => {
    stubFetch(() => new Response(null, { status: 204 }));
    expect(await removeWatchItem(7)).toBeNull();
  });

  it('sends the product link and the offer link of a rejection in the body', async () => {
    const fetchMock = stubFetch(() => json({ rejected: 1, prices: null }));
    await rejectOffer('https://shop.example/p/1', 'https://other.example/p');
    const [path, options] = fetchMock.mock.calls[0];
    expect(path).toBe('/api/rejections');
    expect(options.method).toBe('POST');
    expect(JSON.parse(options.body)).toEqual({ url: 'https://shop.example/p/1', offer_url: 'https://other.example/p' });
  });

  it('puts the link of a restore in the query string, encoded', async () => {
    const fetchMock = stubFetch(() => json({ restored: 2 }));
    await restoreOffers('https://shop.example/p/1?color=white&size=9');
    const [path, options] = fetchMock.mock.calls[0];
    expect(path).toBe('/api/rejections?url=https%3A%2F%2Fshop.example%2Fp%2F1%3Fcolor%3Dwhite%26size%3D9');
    expect(options.method).toBe('DELETE');
  });
});

describe('analyze', () => {
  const stream = (...lines) =>
    new Response(lines.map((line) => JSON.stringify(line) + '\n').join(''), { headers: { 'Content-Type': 'application/x-ndjson' } });

  it('hands every event of the stream to the caller, in order', async () => {
    const fetchMock = stubFetch(() => stream({ type: 'meta' }, { type: 'product' }, { type: 'done' }));
    const seen = [];
    await analyze('https://shop.example/p/1', { fresh: true, onEvent: (event) => seen.push(event.type) });
    expect(seen).toEqual(['meta', 'product', 'done']);
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ url: 'https://shop.example/p/1', fresh: true });
  });

  it('refuses a link the server refuses, with the server own sentence', async () => {
    stubFetch(() => json({ detail: 'Please paste a product link.' }, 422));
    await expect(analyze('', { onEvent() {} })).rejects.toThrow('Please paste a product link.');
  });

  it('lets a cancelled request pass as it is, so the caller can ignore it', async () => {
    stubFetch(() => {
      throw new DOMException('Aborted', 'AbortError');
    });
    await expect(analyze('https://shop.example/p/1', { onEvent() {} })).rejects.toMatchObject({ name: 'AbortError' });
  });
});

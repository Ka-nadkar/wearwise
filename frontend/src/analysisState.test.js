import { describe, expect, it } from 'vitest';
import { initialState, reducer, stateFromAnalysis } from './analysisState.js';

const product = { url: 'https://shop.example/p/1', title: 'Samba OG' };
const panel = (status = 'ok') => ({ status });

const play = (...actions) => actions.reduce(reducer, initialState);
const event = (payload) => ({ type: 'event', event: payload });

describe('the analysis state', () => {
  it('starts idle and empty', () => {
    expect(initialState).toMatchObject({ phase: 'idle', product: null, prices: null, reviews: null, specs: null });
  });

  it('fills in as the events of a stream arrive, in any panel order', () => {
    const state = play(
      { type: 'start', url: 'https://shop.example/p/1' },
      event({ type: 'meta', url: 'https://shop.example/p/1', mode: 'demo', cached: false }),
      event({ type: 'product', product }),
      event({ type: 'specs', panel: panel() }),
    );
    expect(state.phase).toBe('loading');
    expect(state.product).toEqual(product);
    expect(state.specs).toEqual(panel());
    expect(state.prices).toBeNull(); // a panel that has not arrived is still null, which shows a placeholder
    expect(state.mode).toBe('demo');

    const done = reducer(
      reducer(reducer(state, event({ type: 'reviews', panel: panel() })), event({ type: 'prices', panel: panel() })),
      event({ type: 'done', analyzed_at: '2026-12-05T10:00:00Z' }),
    );
    expect(done.phase).toBe('done');
    expect(done.analyzedAt).toBe('2026-12-05T10:00:00Z');
    expect([done.prices, done.reviews, done.specs].every(Boolean)).toBe(true);
  });

  it('remembers that the product is being found in other shops, until the next analysis starts', () => {
    const state = play({ type: 'start', url: 'u' }, event({ type: 'stage', stage: 'identifying' }));
    expect(state.stage).toBe('identifying');
    expect(reducer(state, { type: 'start', url: 'v' }).stage).toBeNull();
  });

  it('remembers that an answer came from the cache', () => {
    const state = play({ type: 'start', url: 'u' }, event({ type: 'meta', url: 'u', mode: 'live', cached: true }));
    expect(state.cached).toBe(true);
  });

  it('fails with the message of a fatal event', () => {
    const state = play({ type: 'start', url: 'u' }, event({ type: 'fatal', message: 'I could not read that page.' }));
    expect(state).toMatchObject({ phase: 'failed', error: 'I could not read that page.' });
  });

  it('ignores an event type it does not know', () => {
    const before = play({ type: 'start', url: 'u' });
    expect(reducer(before, event({ type: 'something-new' }))).toBe(before);
  });

  it('fails when the stream closes without saying done or fatal', () => {
    const state = play({ type: 'start', url: 'u' }, event({ type: 'product', product }), { type: 'ended' });
    expect(state.phase).toBe('failed');
    expect(state.error).toMatch(/connection closed/);
  });

  it('keeps a finished analysis when the stream then closes', () => {
    const state = play({ type: 'start', url: 'u' }, event({ type: 'done', analyzed_at: 'x' }), { type: 'ended' });
    expect(state.phase).toBe('done');
  });

  it('starts a new analysis from nothing', () => {
    const state = play(
      { type: 'start', url: 'a' },
      event({ type: 'product', product }),
      { type: 'prices', prices: panel(), hidden: 2 },
      { type: 'start', url: 'b' },
    );
    expect(state).toMatchObject({ phase: 'loading', url: 'b', product: null, prices: null, hidden: 0 });
  });

  it('can keep the count of hidden matches when it asks again after a rejection', () => {
    const state = play({ type: 'start', url: 'a' }, { type: 'prices', prices: panel(), hidden: 2 }, { type: 'start', url: 'a', keepHidden: true });
    expect(state.hidden).toBe(2);
  });

  it('replaces the prices after a rejection and counts what is hidden', () => {
    const state = play({ type: 'start', url: 'a' }, { type: 'prices', prices: { status: 'ok', offers: [] }, hidden: 1 });
    expect(state.prices).toEqual({ status: 'ok', offers: [] });
    expect(state.hidden).toBe(1);
  });

  it('resets to idle', () => {
    expect(play({ type: 'start', url: 'a' }, { type: 'reset' })).toEqual(initialState);
  });

  it('shows a saved analysis like a finished one', () => {
    const analysis = { product, prices: panel(), reviews: panel(), specs: panel(), analyzed_at: '2026-12-05T10:00:00Z', mode: 'demo' };
    expect(stateFromAnalysis(analysis)).toMatchObject({ phase: 'done', url: product.url, product, mode: 'demo', analyzedAt: analysis.analyzed_at });
  });
});

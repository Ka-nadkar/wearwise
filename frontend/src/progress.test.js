import { describe, expect, it } from 'vitest';
import { initialState } from './analysisState.js';
import { progressOf } from './progress.js';

const loading = (changes = {}) => ({ ...initialState, phase: 'loading', url: 'https://www.adidas.com/us/samba/B75806.html', ...changes });
const statuses = (progress) => progress.steps.map((step) => step.status);

describe('the progress of an analysis', () => {
  it('starts by reading the shop’s page while the three panels wait', () => {
    const progress = progressOf(loading());
    expect(statuses(progress)).toEqual(['active', 'waiting', 'waiting', 'waiting']);
    expect(progress.current.detail).toBe('Reading the product page at adidas.com');
    expect(progress.percent).toBe(0);
  });

  it('says so when the product is being found in other shops', () => {
    const progress = progressOf(loading({ stage: 'identifying' }));
    expect(progress.current.detail).toBe('The product page at adidas.com can’t be read, so Wearwise is finding it in other shops');
    expect(progress.steps[0].detour).toBe(true);
  });

  it('works on every panel at once once the product is known', () => {
    const progress = progressOf(loading({ product: { title: 'Samba OG' } }));
    expect(statuses(progress)).toEqual(['done', 'active', 'active', 'active']);
    expect(progress.current.key).toBe('prices');
    expect(progress.percent).toBe(40);
  });

  it('counts the panels in the order they arrive', () => {
    const progress = progressOf(loading({ product: { title: 'Samba OG' }, specs: { status: 'ok' }, prices: { status: 'error' } }));
    expect(statuses(progress)).toEqual(['done', 'done', 'active', 'done']);
    expect(progress.ready).toBe(2);
    expect(progress.current.key).toBe('reviews');
    expect(progress.percent).toBe(80);
  });

  it('is complete when every panel is in', () => {
    const panel = { status: 'ok' };
    const progress = progressOf(loading({ product: { title: 'Samba OG' }, prices: panel, reviews: panel, specs: panel }));
    expect(progress.percent).toBe(100);
    expect(progress.ready).toBe(3);
  });
});

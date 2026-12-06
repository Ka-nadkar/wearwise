/**
 * Where an analysis stands, step by step, for the search animation.
 *
 * The steps follow the stream: first the product is found, then prices, reviews and details fill in,
 * in whatever order they finish. Everything is derived from the analysis state, so the animation
 * never claims more than the back-end has actually done.
 */
import { hostnameOf } from './format.js';

const PANELS = [
  { key: 'prices', label: 'Comparing prices', detail: 'Searching other shops for the same item' },
  { key: 'reviews', label: 'Reading reviews', detail: 'Collecting what buyers say about it' },
  { key: 'specs', label: 'Checking the details', detail: 'Materials, sizes and care' },
];

const SHARE_OF_FINDING = 40; // per cent of the bar; each of the three panels is worth 20

/**
 * The steps of an analysis with their status: ``waiting``, ``active`` or ``done``.
 *
 * Returns ``{ steps, percent, ready, current }``: ``ready`` counts the panels that arrived and
 * ``current`` is the step to announce.
 */
export function progressOf(state) {
  const shop = hostnameOf(state.url || '') || 'the shop';
  const found = Boolean(state.product);
  const finding = {
    key: 'product',
    label: 'Finding the product',
    detail:
      state.stage === 'identifying'
        ? `The product page at ${shop} can’t be read, so Wearwise is finding it in other shops`
        : `Reading the product page at ${shop}`,
    status: found ? 'done' : 'active',
    detour: state.stage === 'identifying', // the longer road, shown as such
  };
  const panels = PANELS.map((step) => ({
    ...step,
    status: state[step.key] ? 'done' : found ? 'active' : 'waiting',
  }));
  const steps = [finding, ...panels];
  const ready = panels.filter((step) => step.status === 'done').length;
  const percent = found ? SHARE_OF_FINDING + ready * ((100 - SHARE_OF_FINDING) / PANELS.length) : 0;
  const current = steps.find((step) => step.status === 'active') ?? steps[steps.length - 1];
  return { steps, percent: Math.round(percent), ready, current };
}

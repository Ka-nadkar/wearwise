/**
 * What the Analyse page knows about the link being analysed.
 *
 * The stream delivers the product first and then each panel when it is ready, so a panel that has
 * not arrived yet is ``null`` and the page shows a placeholder for it. ``stage`` is set when the
 * shop's page could not be used and the product is being found in other shops instead.
 */

export const initialState = {
  phase: 'idle', // idle | loading | done | failed
  url: null,
  mode: null,
  cached: false,
  stage: null, // null, or 'identifying' while the product is found from its link in other shops
  product: null,
  prices: null,
  reviews: null,
  specs: null,
  analyzedAt: null,
  error: null,
  hidden: 0, // offers the user rejected during this visit
};

function applyEvent(state, event) {
  switch (event.type) {
    case 'meta':
      return { ...state, url: event.url, mode: event.mode, cached: event.cached };
    case 'stage':
      return { ...state, stage: event.stage };
    case 'product':
      return { ...state, product: event.product };
    case 'prices':
    case 'reviews':
    case 'specs':
      return { ...state, [event.type]: event.panel };
    case 'fatal':
      return { ...state, phase: 'failed', error: event.message };
    case 'done':
      return { ...state, phase: 'done', analyzedAt: event.analyzed_at };
    default:
      return state; // an event type from a newer back-end is ignored, not an error
  }
}

export function reducer(state, action) {
  switch (action.type) {
    case 'start':
      return { ...initialState, phase: 'loading', url: action.url, hidden: action.keepHidden ? state.hidden : 0 };
    case 'event':
      return applyEvent(state, action.event);
    case 'failed':
      return { ...state, phase: 'failed', error: action.message };
    case 'ended': // the stream closed; if it never said "done" or "fatal", the connection broke
      return state.phase === 'loading'
        ? { ...state, phase: 'failed', error: 'The connection closed before the analysis was finished.' }
        : state;
    case 'prices':
      return { ...state, prices: action.prices, hidden: action.hidden ?? state.hidden };
    case 'reset':
      return initialState;
    default:
      return state;
  }
}

/** The panels of a saved analysis, in the shape the Analyse page uses. */
export function stateFromAnalysis(analysis) {
  return {
    ...initialState,
    phase: 'done',
    url: analysis.product.url,
    mode: analysis.mode,
    product: analysis.product,
    prices: analysis.prices,
    reviews: analysis.reviews,
    specs: analysis.specs,
    analyzedAt: analysis.analyzed_at,
  };
}

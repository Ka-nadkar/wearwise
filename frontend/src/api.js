/**
 * Every call to the Wearwise back-end. The browser never talks to Tavily or Gemini: the back-end
 * does, so no key ever reaches this code.
 */
import { readNdjson } from './ndjson.js';

const JSON_HEADERS = { 'Content-Type': 'application/json' };

/** An error whose message is a plain sentence that can be shown to the user as it is. */
export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function messageOf(response) {
  try {
    const body = await response.json();
    if (typeof body.detail === 'string' && body.detail) return body.detail;
  } catch {
    // not JSON: fall through to the generic sentence
  }
  return `The server answered with an error (${response.status}).`;
}

async function send(path, options = {}) {
  try {
    return await fetch(path, options);
  } catch (error) {
    if (error?.name === 'AbortError') throw error; // the caller cancelled on purpose
    throw new ApiError('Cannot reach the Wearwise server. Check that it is running.');
  }
}

async function request(path, options = {}) {
  const response = await send(path, { headers: JSON_HEADERS, ...options });
  if (!response.ok) throw new ApiError(await messageOf(response), response.status);
  return response.status === 204 ? null : response.json();
}

/** The mode (live or demo) and the example links. */
export const getConfig = () => request('/api/config');

/**
 * Analyse a product link. ``onEvent`` is called with every event of the stream as it arrives:
 * meta, product, prices, reviews, specs, then done (or fatal).
 */
export async function analyze(url, { fresh = false, signal, onEvent }) {
  const response = await send('/api/analyze', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ url, fresh }),
    signal,
  });
  if (!response.ok) throw new ApiError(await messageOf(response), response.status);
  for await (const event of readNdjson(response)) onEvent(event);
}

export const listWatchlist = () => request('/api/watchlist');
export const getWatchItem = (id) => request(`/api/watchlist/${id}`);
export const saveToWatchlist = (url) => request('/api/watchlist', { method: 'POST', body: JSON.stringify({ url }) });
export const refreshWatchItem = (id) => request(`/api/watchlist/${id}/refresh`, { method: 'POST' });
export const removeWatchItem = (id) => request(`/api/watchlist/${id}`, { method: 'DELETE' });

/** Tell the back-end that an offer is not the product behind ``url``. Answers with the new prices. */
export const rejectOffer = (url, offerUrl) =>
  request('/api/rejections', { method: 'POST', body: JSON.stringify({ url, offer_url: offerUrl }) });

/** Show the rejected offers of a product again. */
export const restoreOffers = (url) => request(`/api/rejections?url=${encodeURIComponent(url)}`, { method: 'DELETE' });

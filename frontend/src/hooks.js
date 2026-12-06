/**
 * The page's behaviour, kept out of the components so that they only draw.
 *
 * Each hook owns one part of the state and talks to the back-end through ``api.js``.
 */
import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import * as api from './api.js';
import { initialState, reducer } from './analysisState.js';
import { applyTheme, oppositeTheme, readStoredTheme, resolveTheme, storeTheme } from './theme.js';

const DARK_QUERY = '(prefers-color-scheme: dark)';

/** Reading ``window.localStorage`` can itself throw when a browser blocks storage. */
function browserStorage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** The light or dark theme: the visitor's pick, or the system's until they pick one. */
export function useTheme() {
  const [stored, setStored] = useState(() => readStoredTheme(browserStorage()));
  const [systemDark, setSystemDark] = useState(() => window.matchMedia(DARK_QUERY).matches);

  useEffect(() => {
    const query = window.matchMedia(DARK_QUERY);
    const follow = (event) => setSystemDark(event.matches);
    query.addEventListener('change', follow);
    return () => query.removeEventListener('change', follow);
  }, []);

  const theme = resolveTheme(stored, systemDark);
  useEffect(() => {
    applyTheme(document, theme);
  }, [theme]);

  const toggle = useCallback(() => {
    const next = oppositeTheme(theme);
    // Switch every colour at once: without this, elements with a colour transition lag behind the page.
    const root = document.documentElement;
    root.classList.add('theme-switching');
    window.setTimeout(() => root.classList.remove('theme-switching'), 120);
    setStored(next);
    storeTheme(browserStorage(), next);
  }, [theme]);

  return { theme, toggle };
}

/** Short messages that appear for a few seconds: what just happened, or what went wrong. */
export function useToasts() {
  const [toasts, setToasts] = useState([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id) => setToasts((list) => list.filter((toast) => toast.id !== id)), []);
  const notify = useCallback(
    (message, kind = 'info') => {
      const id = nextId.current++;
      setToasts((list) => [...list, { id, message, kind }]);
      setTimeout(() => dismiss(id), kind === 'error' ? 9000 : 4500);
    },
    [dismiss],
  );
  return { toasts, notify, dismiss };
}

/** The Analyse page: stream an analysis, reject a wrong match, bring rejected matches back. */
export function useAnalysis(notify) {
  const [state, dispatch] = useReducer(reducer, initialState);
  const running = useRef(null);

  const analyse = useCallback(async (url, { fresh = false, keepHidden = false } = {}) => {
    running.current?.abort(); // a newer link replaces the one still being analysed
    const mine = new AbortController();
    running.current = mine;
    dispatch({ type: 'start', url, keepHidden });
    try {
      await api.analyze(url, { fresh, signal: mine.signal, onEvent: (event) => dispatch({ type: 'event', event }) });
      if (!mine.signal.aborted) dispatch({ type: 'ended' });
    } catch (error) {
      if (error?.name !== 'AbortError') dispatch({ type: 'failed', message: error.message });
    }
  }, []);

  const origin = state.product?.url ?? state.url;

  const reject = useCallback(
    async (offer) => {
      try {
        const outcome = await api.rejectOffer(origin, offer.url);
        if (outcome.prices) {
          dispatch({ type: 'prices', prices: outcome.prices, hidden: outcome.rejected });
        } else {
          await analyse(origin, { fresh: true, keepHidden: true }); // the old answer is gone: ask again
        }
        notify(`${offer.retailer} is hidden and stays hidden for this product.`);
      } catch (error) {
        notify(error.message, 'error');
      }
    },
    [origin, analyse, notify],
  );

  const restore = useCallback(async () => {
    try {
      const { restored } = await api.restoreOffers(origin);
      if (restored === 0) {
        notify('No matches were hidden for this product.');
        return;
      }
      notify(`${restored} hidden ${restored === 1 ? 'match is' : 'matches are'} back.`);
      await analyse(origin, { fresh: true });
    } catch (error) {
      notify(error.message, 'error');
    }
  }, [origin, analyse, notify]);

  const reset = useCallback(() => {
    running.current?.abort();
    dispatch({ type: 'reset' });
  }, []);

  return { state, analyse, reject, restore, reset };
}

/** The saved products: list them, save the one on screen, check a price again, remove one. */
export function useWatchlist(notify) {
  const [items, setItems] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState({}); // item id -> what is happening to it

  const reload = useCallback(async () => {
    try {
      setItems(await api.listWatchlist());
    } catch (error) {
      notify(error.message, 'error');
    } finally {
      setLoaded(true);
    }
  }, [notify]);

  useEffect(() => {
    reload();
  }, [reload]);

  const working = useCallback((id, what) => setBusy((current) => ({ ...current, [id]: what })), []);

  const save = useCallback(
    async (url) => {
      const item = await api.saveToWatchlist(url); // the caller shows the error, for example "expired"
      await reload();
      return item;
    },
    [reload],
  );

  const refresh = useCallback(
    async (id) => {
      working(id, 'refresh');
      try {
        const detail = await api.refreshWatchItem(id);
        await reload();
        notify(`Checked again: ${detail.title}.`);
        return detail;
      } catch (error) {
        notify(error.message, 'error');
        return null;
      } finally {
        working(id, null);
      }
    },
    [reload, notify, working],
  );

  const remove = useCallback(
    async (id) => {
      working(id, 'remove');
      try {
        await api.removeWatchItem(id);
        await reload();
        notify('Removed from your watchlist.');
        return true;
      } catch (error) {
        notify(error.message, 'error');
        return false;
      } finally {
        working(id, null);
      }
    },
    [reload, notify, working],
  );

  return { items, loaded, busy, reload, save, refresh, remove };
}

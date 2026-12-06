/**
 * The light and dark theme: which one is on, and how the choice is kept.
 *
 * The theme is a ``data-theme`` attribute on the page, which the stylesheet reads. Until the visitor
 * picks one, the operating system's choice is followed; a pick is remembered on this device.
 *
 * ``index.html`` repeats the few lines that read the saved pick, so the right theme is on the page
 * before the first paint and a dark visitor never sees a white flash.
 */
export const THEME_KEY = 'wearwise-theme';

/** The colour the browser paints its own bar with, for example the address bar on a phone. */
export const THEME_COLORS = { light: '#3b1f4e', dark: '#130a1a' };

const isTheme = (value) => value === 'light' || value === 'dark';

/** What to show: the visitor's saved pick if there is one, otherwise what the system prefers. */
export function resolveTheme(stored, systemPrefersDark) {
  if (isTheme(stored)) return stored;
  return systemPrefersDark ? 'dark' : 'light';
}

export const oppositeTheme = (theme) => (theme === 'dark' ? 'light' : 'dark');

/** The saved pick, or null. Storage can be missing or blocked, and that must never break the page. */
export function readStoredTheme(storage) {
  try {
    const value = storage?.getItem(THEME_KEY);
    return isTheme(value) ? value : null;
  } catch {
    return null;
  }
}

export function storeTheme(storage, theme) {
  try {
    storage?.setItem(THEME_KEY, theme);
  } catch {
    // Private mode or blocked storage: the choice then lasts only until the page is closed.
  }
}

/** Put a theme on the page: the attribute the stylesheet reads, and the colour of the browser's bar. */
export function applyTheme(doc, theme) {
  doc.documentElement.dataset.theme = theme;
  doc.querySelector('meta[name="theme-color"]')?.setAttribute('content', THEME_COLORS[theme]);
}

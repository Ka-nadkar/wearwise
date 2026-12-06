import { describe, expect, it } from 'vitest';
import { applyTheme, oppositeTheme, readStoredTheme, resolveTheme, storeTheme, THEME_COLORS, THEME_KEY } from './theme.js';

/** A stand-in for localStorage that keeps what it is given. */
function memoryStorage(initial = {}) {
  const data = { ...initial };
  return {
    getItem: (key) => (key in data ? data[key] : null),
    setItem: (key, value) => {
      data[key] = String(value);
    },
    data,
  };
}

const blockedStorage = {
  getItem() {
    throw new DOMException('Blocked', 'SecurityError');
  },
  setItem() {
    throw new DOMException('Blocked', 'SecurityError');
  },
};

describe('resolveTheme', () => {
  it('follows the system until the visitor picks one', () => {
    expect(resolveTheme(null, true)).toBe('dark');
    expect(resolveTheme(null, false)).toBe('light');
  });

  it('lets a saved pick win over the system', () => {
    expect(resolveTheme('light', true)).toBe('light');
    expect(resolveTheme('dark', false)).toBe('dark');
  });

  it('ignores a saved value that is not a theme', () => {
    expect(resolveTheme('sepia', true)).toBe('dark');
    expect(resolveTheme('', false)).toBe('light');
  });
});

describe('oppositeTheme', () => {
  it('flips between the two', () => {
    expect(oppositeTheme('light')).toBe('dark');
    expect(oppositeTheme('dark')).toBe('light');
  });
});

describe('the saved pick', () => {
  it('is read back after it was stored', () => {
    const storage = memoryStorage();
    storeTheme(storage, 'dark');
    expect(storage.data[THEME_KEY]).toBe('dark');
    expect(readStoredTheme(storage)).toBe('dark');
  });

  it('is null when nothing was stored or the value is junk', () => {
    expect(readStoredTheme(memoryStorage())).toBeNull();
    expect(readStoredTheme(memoryStorage({ [THEME_KEY]: 'purple' }))).toBeNull();
  });

  it('never breaks the page when storage is missing or blocked', () => {
    expect(readStoredTheme(null)).toBeNull();
    expect(readStoredTheme(blockedStorage)).toBeNull();
    expect(() => storeTheme(blockedStorage, 'dark')).not.toThrow();
    expect(() => storeTheme(null, 'dark')).not.toThrow();
  });
});

describe('applyTheme', () => {
  function fakeDocument(withMeta = true) {
    const meta = { content: '', setAttribute(name, value) { this[name] = value; } };
    return { meta, documentElement: { dataset: {} }, querySelector: (selector) => (withMeta && selector.includes('theme-color') ? meta : null) };
  }

  it('sets the attribute the stylesheet reads and the colour of the browser bar', () => {
    const doc = fakeDocument();
    applyTheme(doc, 'dark');
    expect(doc.documentElement.dataset.theme).toBe('dark');
    expect(doc.meta.content).toBe(THEME_COLORS.dark);
    applyTheme(doc, 'light');
    expect(doc.documentElement.dataset.theme).toBe('light');
    expect(doc.meta.content).toBe(THEME_COLORS.light);
  });

  it('still works on a page without a theme-color tag', () => {
    const doc = fakeDocument(false);
    applyTheme(doc, 'dark');
    expect(doc.documentElement.dataset.theme).toBe('dark');
  });
});

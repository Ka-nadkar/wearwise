import { describe, expect, it } from 'vitest';
import {
  formatMoney,
  hostnameOf,
  hueOf,
  initialOf,
  initialsOf,
  percent,
  sameShop,
  savingPercent,
  scorePosition,
  sortOffers,
  timeAgo,
  withoutBrand,
  withoutCode,
} from './format.js';

describe('formatMoney', () => {
  it('writes an amount with its currency', () => {
    const text = formatMoney(119.99, 'EUR');
    expect(text).toContain('119');
    expect(text).toMatch(/€|EUR/);
  });

  it('still prints an amount whose currency the browser does not know', () => {
    expect(formatMoney(12.5, 'NOTACURRENCY')).toBe('12.50 NOTACURRENCY');
    expect(formatMoney(12.5, null)).toBe('12.50');
  });

  it('shows a dash when there is no amount', () => {
    expect(formatMoney(null, 'EUR')).toBe('–');
    expect(formatMoney(undefined, 'EUR')).toBe('–');
  });
});

describe('hostnameOf', () => {
  it('drops the scheme, the path and a leading www', () => {
    expect(hostnameOf('https://www.shop.example/p/1?x=2')).toBe('shop.example');
    expect(hostnameOf('https://api.shop.example/p')).toBe('api.shop.example');
  });

  it('gives back text that is not a link', () => {
    expect(hostnameOf('not a link')).toBe('not a link');
  });
});

describe('percent', () => {
  it('rounds a confidence to a whole percent', () => {
    expect(percent(0.944)).toBe('94%');
    expect(percent(1)).toBe('100%');
    expect(percent(0)).toBe('0%');
  });
});

describe('savingPercent', () => {
  it('is the saving as a whole percent of the price it comes off', () => {
    expect(savingPercent(119.99, 26.09)).toBe(22);
    expect(savingPercent(100, 12.5)).toBe(13);
  });

  it('is 0 when there is nothing to save or nothing to compare with', () => {
    expect(savingPercent(100, 0)).toBe(0);
    expect(savingPercent(100, -5)).toBe(0);
    expect(savingPercent(0, 10)).toBe(0);
    expect(savingPercent(null, 10)).toBe(0);
    expect(savingPercent(undefined, undefined)).toBe(0);
  });

  it('does not make a figure out of a fraction of a percent', () => {
    expect(savingPercent(1000, 2)).toBe(0);
  });
});

describe('timeAgo', () => {
  const now = Date.parse('2026-12-05T12:00:00Z');
  const ago = (seconds) => new Date(now - seconds * 1000).toISOString();

  it('uses the largest sensible unit', () => {
    expect(timeAgo(ago(10), now)).toBe('just now');
    expect(timeAgo(ago(5 * 60), now)).toBe('5 min ago');
    expect(timeAgo(ago(3 * 3600), now)).toBe('3 h ago');
    expect(timeAgo(ago(24 * 3600), now)).toBe('1 day ago');
    expect(timeAgo(ago(3 * 24 * 3600), now)).toBe('3 days ago');
  });

  it('never says something happened in the future', () => {
    expect(timeAgo(ago(-120), now)).toBe('just now');
  });

  it('says nothing for a date it cannot read', () => {
    expect(timeAgo('yesterday-ish', now)).toBe('');
  });
});

describe('sortOffers', () => {
  const offer = (name, level, confidence, price) => ({ name, level, confidence, price });

  it('puts confirmed matches first, then the more certain, then the cheaper', () => {
    const sorted = sortOffers([
      offer('possible-high', 'possible', 0.65, 50),
      offer('confirmed-low', 'confirmed', 0.72, 80),
      offer('confirmed-high-dear', 'confirmed', 0.95, 120),
      offer('confirmed-high-cheap', 'confirmed', 0.95, 90),
    ]);
    expect(sorted.map((item) => item.name)).toEqual(['confirmed-high-cheap', 'confirmed-high-dear', 'confirmed-low', 'possible-high']);
  });

  it('does not change the list it is given', () => {
    const list = [offer('b', 'possible', 0.5, 1), offer('a', 'confirmed', 0.9, 1)];
    sortOffers(list);
    expect(list[0].name).toBe('b');
  });
});

describe('scorePosition', () => {
  it('maps -1..1 onto 0..100 and clamps what is outside', () => {
    expect(scorePosition(-1)).toBe(0);
    expect(scorePosition(0)).toBe(50);
    expect(scorePosition(0.8)).toBeCloseTo(90);
    expect(scorePosition(7)).toBe(100);
    expect(scorePosition(null)).toBe(50);
  });
});

describe('withoutBrand', () => {
  it('drops the brand a title starts with, whatever its capitals', () => {
    expect(withoutBrand("Nike Air Force 1 '07", 'Nike')).toBe("Air Force 1 '07");
    expect(withoutBrand('Birkenstock Arizona Birko-Flor', 'birkenstock')).toBe('Arizona Birko-Flor');
  });

  it('keeps a title that only looks like it starts with the brand', () => {
    expect(withoutBrand('Nikeish trainer', 'Nike')).toBe('Nikeish trainer');
    expect(withoutBrand('Air Max by Nike', 'Nike')).toBe('Air Max by Nike');
  });

  it('keeps the title when it is nothing but the brand, or when there is no brand', () => {
    expect(withoutBrand('Nike', 'Nike')).toBe('Nike');
    expect(withoutBrand('Linen shirt', null)).toBe('Linen shirt');
    expect(withoutBrand(null, 'Nike')).toBe('');
  });
});

describe('withoutCode', () => {
  it('drops the style code a title starts or ends with', () => {
    expect(withoutCode('0051791 Arizona Birko-Flor', '0051791')).toBe('Arizona Birko-Flor');
    expect(withoutCode("Air Force 1 '07 - CW2288-111", 'cw2288-111')).toBe("Air Force 1 '07");
    expect(withoutCode('Better Sweater, 25523', '25523')).toBe('Better Sweater');
  });

  it('keeps a code inside the title, or one that is glued to a word', () => {
    expect(withoutCode('Arizona 0051791 Birko-Flor', '0051791')).toBe('Arizona 0051791 Birko-Flor');
    expect(withoutCode('0051791Arizona', '0051791')).toBe('0051791Arizona');
  });

  it('keeps the title when it is nothing but the code, or when there is no code', () => {
    expect(withoutCode('0051791', '0051791')).toBe('0051791');
    expect(withoutCode('Linen shirt', null)).toBe('Linen shirt');
    expect(withoutCode('Shirt (S+)', 'S+')).toBe('Shirt (S+)');
  });
});

describe('initialsOf', () => {
  it('takes the first letters of the first two words', () => {
    expect(initialsOf("Nike Air Force 1 '07")).toBe('NA');
    expect(initialsOf('birkenstock')).toBe('B');
    expect(initialsOf('')).toBe('?');
  });
});

describe('initialOf', () => {
  it('is the first letter of a shop name, in capitals', () => {
    expect(initialOf('jekoshop.com')).toBe('J');
    expect(initialOf('éclat.fr')).toBe('É');
  });

  it('skips leading punctuation and accepts a digit', () => {
    expect(initialOf('  -the-store.com')).toBe('T');
    expect(initialOf('1stdibs.com')).toBe('1');
  });

  it('shows a question mark when there is nothing to show', () => {
    expect(initialOf('')).toBe('?');
    expect(initialOf(null)).toBe('?');
    expect(initialOf('...')).toBe('?');
  });
});

describe('hueOf', () => {
  it('gives the same hue for the same name, always inside the colour wheel', () => {
    expect(hueOf('jekoshop.com')).toBe(hueOf('jekoshop.com'));
    for (const name of ['', 'a', 'jekoshop.com', 'rafaelos.com', 'a-much-longer-shop-name.example.co.uk']) {
      const hue = hueOf(name);
      expect(Number.isInteger(hue)).toBe(true);
      expect(hue).toBeGreaterThanOrEqual(0);
      expect(hue).toBeLessThan(360);
    }
  });

  it('tells different shops apart', () => {
    const hues = new Set(['jekoshop.com', 'rafaelos.com', 'zalando.de', 'asos.com', 'footlocker.eu'].map(hueOf));
    expect(hues.size).toBeGreaterThan(3);
  });
});

describe('sameShop', () => {
  it('knows a shop by its domain, whatever its sub-domain', () => {
    expect(sameShop('https://www.converse.com/uk/p/1', 'https://www.converse.com/shop/p/2')).toBe(true);
    expect(sameShop('https://en.zalando.de/a.html', 'https://www.zalando.de/b.html')).toBe(true);
  });

  it('tells two shops apart', () => {
    expect(sameShop('https://www.jdsports.gr/p/1', 'https://www.adidas.com/us/p/1')).toBe(false);
    expect(sameShop(null, 'https://www.adidas.com/us/p/1')).toBe(false);
  });
});

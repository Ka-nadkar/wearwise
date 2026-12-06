/** Small pure helpers that turn the API's data into text and numbers for the screen. */

/** "119.99" and "EUR" become "€119.99" in the visitor's own format; an unknown currency still prints. */
export function formatMoney(amount, currency) {
  if (amount === null || amount === undefined) return '–';
  try {
    return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(amount);
  } catch {
    return `${Number(amount).toFixed(2)}${currency ? ` ${currency}` : ''}`;
  }
}

/** "https://www.shop.example/p/1" becomes "shop.example". */
export function hostnameOf(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

/** True when two links belong to the same shop: "en.zalando.de" and "zalando.de" do. */
export function sameShop(first, second) {
  const a = hostnameOf(first || '');
  const b = hostnameOf(second || '');
  return Boolean(a && b) && (a === b || a.endsWith(`.${b}`) || b.endsWith(`.${a}`));
}

/** A confidence between 0 and 1 as "94%". */
export function percent(confidence) {
  return `${Math.round(confidence * 100)}%`;
}

/** What a saving is, as a whole percent of the price it comes off. 0 when there is no saving worth a figure. */
export function savingPercent(price, saving) {
  if (!(price > 0) || !(saving > 0)) return 0;
  return Math.round((saving / price) * 100);
}

/** "5 min ago", "3 h ago", "2 days ago". */
export function timeAgo(iso, now = Date.now()) {
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (Number.isNaN(seconds)) return '';
  if (seconds < 45) return 'just now';
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? '' : 's'} ago`;
}

/** "12 Dec" for a chart axis. */
export function shortDate(iso) {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}

/**
 * The offers in the order they are shown: confirmed matches first, the more certain first, and a
 * cheaper price before a dearer one when the confidence is the same.
 */
export function sortOffers(offers) {
  return [...offers].sort(
    (a, b) => Number(b.level === 'confirmed') - Number(a.level === 'confirmed') || b.confidence - a.confidence || a.price - b.price,
  );
}

/** Where a review score between -1 and 1 sits on a bar, as a percentage from the left. */
export function scorePosition(score) {
  const clamped = Math.max(-1, Math.min(1, Number(score) || 0));
  return ((clamped + 1) / 2) * 100;
}

/** "Nike Air Force 1 '07" under the brand "Nike" is "Air Force 1 '07": the brand is already printed above it. */
export function withoutBrand(title, brand) {
  const text = String(title || '').trim();
  const name = String(brand || '').trim();
  if (!name || text.length <= name.length) return text;
  const startsWithBrand = text.slice(0, name.length).toLowerCase() === name.toLowerCase();
  return startsWithBrand && /\s/.test(text[name.length]) ? text.slice(name.length).trim() : text;
}

/** "0051791 Arizona Birko-Flor" with the style code "0051791" is "Arizona Birko-Flor": the code is printed beside it. */
export function withoutCode(title, code) {
  const text = String(title || '').trim();
  const sku = String(code || '').trim();
  if (!sku || text.length <= sku.length) return text;
  const escaped = sku.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const atEitherEnd = new RegExp(`^${escaped}[\\s,:–—-]+|[\\s,:–—-]+${escaped}$`, 'i');
  return text.replace(atEitherEnd, '').trim() || text;
}

/** The first letters of a title, for the picture that stands in when a product has no image. */
export function initialsOf(title) {
  const words = String(title || '').split(/\s+/).filter(Boolean);
  return words.slice(0, 2).map((word) => word[0].toUpperCase()).join('') || '?';
}

/** The first letter or digit of a shop's name, for its badge. */
export function initialOf(name) {
  const first = String(name || '').match(/[\p{L}\p{N}]/u);
  return first ? first[0].toUpperCase() : '?';
}

/**
 * A hue from 0 to 359 that depends only on the name, so a shop gets the same colour every time and
 * the list of offers is easy to scan. The stylesheet decides how light and how strong the colour is.
 */
export function hueOf(name) {
  let hash = 0;
  for (const character of String(name || '')) hash = (hash * 31 + character.codePointAt(0)) % 360;
  return hash;
}

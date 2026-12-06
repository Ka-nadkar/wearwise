# Wearwise brand notes

The name says what the product does: it helps a shopper be *wise* about what they *wear*, and what they pay for it.

## The mark

A coat hanger. Its hook is drawn as a question mark ("is it cheaper somewhere else?") and a check mark is cut
out of its body ("checked"). The wordmark sets **Wear** upright and *wise* in italic, in the coral that is the
app's one action colour.

| File | Use |
| --- | --- |
| `logo.svg`, `logo.png` | Mark and wordmark for **light** backgrounds. Transparent. |
| `logo-on-dark.svg`, `logo-on-dark.png` | Mark and wordmark for **dark** backgrounds. Transparent. |
| `mark.svg`, `mark-512.png` | The mark alone, as a rounded tile (app icon, avatar). |
| `mark-square.svg` | The same tile with square corners, for icon systems that round them themselves. |
| `social-preview.png` | 1280 × 640 card for the repository's social preview and for links shared in chat. |

The browser icons and the web app manifest are in `frontend/public/` (`favicon.svg`, `favicon-32.png`,
`apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `manifest.json`).

The wordmark is converted to outlines, so none of the logo files needs the typeface installed.

### Rules

- Keep clear space around the lockup of at least the height of the letter **W**.
- Smallest sizes: lockup 28 px high, mark alone 16 px.
- Use the `on-light` files on light grounds and the `on-dark` files on dark ones. Do not recolour, stretch or
  rotate the mark, and do not put the lockup on a coral or orange ground.
- The tile's gradient runs from `#f0703f` (top left) to `#b53716` (bottom right).

## Colour

Every colour in the app is a CSS custom property, defined once for the light theme and once for the dark theme in
`frontend/src/styles.css`. Nothing else in the stylesheet names a colour.

| Role | Light | Dark | Used for |
| --- | --- | --- | --- |
| Plum | `#3b1f4e` | `#f7f0fc` | Headings, the top bar and the footer |
| Orchid | `#6a3d86` | `#cdaaec` | Links and focus rings |
| Coral | `#c8421f` | `#ff9468` (text), `#c8421f` (buttons) | The one action colour: buttons, the *wise* in the logo |
| Teal | `#1f7a70` | `#4cc2b2` | Good news: verified prices, savings, confirmed matches |
| Amber | `#e39a2b` | `#f2b04a` | Careful: possible matches, the demo label |
| Page | `#f6f1f9` | `#130a1a` | Background |
| Card | `#ffffff` | `#1e1229` | Surfaces |

The text and background pairs were checked against WCAG 2.1 level AA. In both themes every body-text and label
pair reaches at least 4.5 : 1 (the lowest is 4.9 : 1 for the small coral labels on cards). The one pair below 4.5 : 1
is the coral *somewhere else* in the headline on the bare page (4.4 : 1); that is large text, for which AA asks for
3 : 1.

## Type

| Typeface | Role |
| --- | --- |
| **Fraunces** (variable, optical size) | Headings, prices and the wordmark. A soft serif that feels like a fashion magazine and stays readable at large sizes. |
| **DM Sans** (variable) | Everything else. Clean and legible on small screens. |

Both are licensed under the SIL Open Font License 1.1 and are bundled with the app through
[Fontsource](https://fontsource.org), so the page loads no font from a third party.

## Light and dark

The theme follows the visitor's system setting until they press the sun/moon button, which stores their choice in
the browser. The page sets the theme before it first paints, so a dark visitor never sees a white flash. Product
photos stay on a light backdrop in the dark theme, because shops photograph their products on white.

## Voice

Plain and friendly, like a shop assistant who is on the shopper's side: *"You could save €26.09"*, not
*"Optimisation opportunity detected"*. No jargon on screen: the shopper sees "Price verified", never the names of
the services that helped find it.

import { hueOf, initialOf } from '../format.js';

/** A round badge with the first letter of a shop's name, in a colour that is always the same for that shop. */
export function Avatar({ name }) {
  return (
    <span className="avatar" style={{ '--hue': hueOf(name) }} aria-hidden="true">
      {initialOf(name)}
    </span>
  );
}

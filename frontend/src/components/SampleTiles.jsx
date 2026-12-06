import { useState } from 'react';
import { formatMoney, initialsOf, withoutBrand } from '../format.js';
import { ArrowRightIcon, HangerIcon } from './Icons.jsx';

/** One product to try: its photo, its name, its price, and a button that compares it. */
function Tile({ sample, onPick }) {
  const [failedImage, setFailedImage] = useState(false);
  const name = withoutBrand(sample.label, sample.brand);
  const showImage = sample.image_url && !failedImage;

  return (
    <li>
      <button type="button" className="tile" onClick={() => onPick(sample)} aria-label={`Compare prices for ${sample.label}`}>
        <span className={`tile__image${showImage ? '' : ' tile__image--empty'}`}>
          {showImage ? (
            <img src={sample.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setFailedImage(true)} />
          ) : (
            <span className="tile__fallback" aria-hidden="true">
              <HangerIcon size={28} />
              <span>{sample.brand || initialsOf(sample.label)}</span>
            </span>
          )}
        </span>
        <span className="tile__body">
          {sample.brand && <span className="tile__brand">{sample.brand}</span>}
          <span className="tile__title">{name}</span>
          <span className="tile__meta">
            {sample.price != null && <strong className="tile__price">{formatMoney(sample.price, sample.currency)}</strong>}
            {sample.retailer && <span className="tile__shop">at {sample.retailer}</span>}
          </span>
        </span>
        <span className="tile__cta">
          Compare prices <ArrowRightIcon size={16} />
        </span>
      </button>
    </li>
  );
}

/** Products a visitor can compare with one click, shown like items in a shop. */
export function SampleTiles({ samples, onPick, demo }) {
  if (samples.length === 0) return null;
  return (
    <section className="examples" aria-labelledby="examples-title">
      <div className="examples__head">
        <h2 id="examples-title">Try a product</h2>
        {demo && <span className="examples__tag">Demo</span>}
      </div>
      <p className="examples__hint">
        {demo
          ? 'This demo comes with three products ready to compare. Pick one.'
          : 'Or start with one of these. Any product link from any shop works too.'}
      </p>
      <ul className="tiles">
        {samples.map((sample) => (
          <Tile key={sample.slug} sample={sample} onPick={onPick} />
        ))}
      </ul>
    </section>
  );
}

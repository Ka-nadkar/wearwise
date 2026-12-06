import { formatMoney, percent, savingPercent, sortOffers } from '../format.js';
import { Avatar } from './Avatar.jsx';
import { ExternalIcon, TagIcon, TrendDownIcon } from './Icons.jsx';
import { PanelFrame } from './PanelFrame.jsx';

function Meter({ value, level }) {
  return (
    <span className="meter" role="img" aria-label={`Confidence ${percent(value)}`}>
      <span className={`meter__fill meter__fill--${level}`} style={{ width: percent(value) }} />
    </span>
  );
}

function OfferRow({ offer, isBest, sameCurrency, onReject, busy }) {
  return (
    <li className={`offer${isBest ? ' offer--best' : ''}`}>
      <Avatar name={offer.retailer} />
      <div className="offer__main">
        <div className="offer__head">
          <a className="offer__shop" href={offer.url} target="_blank" rel="noopener noreferrer">
            {offer.retailer} <ExternalIcon />
          </a>
          {isBest && <span className="pill pill--best">Best price</span>}
        </div>
        <p className="offer__title">{offer.title}</p>
        {!sameCurrency && <p className="hint">Another currency, so it is not counted for the best price.</p>}
        <div className="offer__match">
          <Meter value={offer.confidence} level={offer.level} />
          <span className={`pill pill--${offer.level}`}>
            {offer.level === 'confirmed' ? 'Confirmed' : 'Possible'} match · {percent(offer.confidence)}
          </span>
        </div>
        <details className="offer__why">
          <summary>Why is this the same product?</summary>
          <ul>
            {offer.reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </details>
      </div>
      <div className="offer__side">
        <span className="offer__price">{formatMoney(offer.price, offer.currency)}</span>
        <a
          className={`btn btn--small ${isBest ? 'btn--primary' : 'btn--ghost'}`}
          href={offer.url}
          target="_blank"
          rel="noopener noreferrer"
        >
          View deal <ExternalIcon />
        </a>
        <button type="button" className="link-button link-button--quiet offer__reject" onClick={() => onReject(offer)} disabled={busy}>
          Not the same product
        </button>
      </div>
    </li>
  );
}

export function PricesPanel({ panel, product, onReject, onRestore, hidden }) {
  const offers = panel?.status === 'ok' ? sortOffers(panel.offers) : [];
  const best = offers.find((offer) => offer.url === panel?.best_offer_url);
  const origin = panel?.origin_price;
  const percentSaved = savingPercent(origin, panel?.savings);

  const footer = (
    <>
      {offers.length > 0 && (
        <p className="hint">
          The match percentage is calculated from the style code, brand, name, colour and price of each product.
        </p>
      )}
      <button type="button" className="link-button" onClick={onRestore}>
        {hidden > 0 ? `Show the ${hidden} hidden ${hidden === 1 ? 'match' : 'matches'} again` : 'Show matches I hid before'}
      </button>
    </>
  );

  // When the shop's own page could not be read, its price is unknown: the cheapest offer is then
  // the news, not a saving.
  const unknownOrigin = origin == null && product?.identified_from;
  let summary;
  if (best && panel?.savings) {
    summary = (
      <p className="saving">
        <span className="saving__icon">
          <TrendDownIcon size={20} />
        </span>
        <span className="saving__text">
          You could save <strong className="saving__amount">{formatMoney(panel.savings, panel.currency)}</strong> at{' '}
          <a href={best.url} target="_blank" rel="noopener noreferrer">
            {best.retailer}
          </a>
        </span>
        {percentSaved > 0 && (
          <span className="saving__badge" aria-label={`${percentSaved} percent less`}>
            −{percentSaved}%
          </span>
        )}
      </p>
    );
  } else if (best && origin == null) {
    summary = (
      <p className="saving saving--plain">
        <span className="saving__icon">
          <TagIcon size={20} />
        </span>
        <span className="saving__text">
          Lowest price found: <strong className="saving__amount">{formatMoney(best.price, best.currency)}</strong> at{' '}
          <a href={best.url} target="_blank" rel="noopener noreferrer">
            {best.retailer}
          </a>
        </span>
      </p>
    );
  } else {
    summary = <p className="price-summary__none">No cheaper shop was found for the same product.</p>;
  }

  return (
    <PanelFrame
      id="prices"
      title="Prices in other shops"
      icon={<TagIcon />}
      panel={panel}
      className="panel--prices"
      footer={footer}
      waiting="Searching shops…"
    >
      {panel && (
        <>
          <div className="price-summary">
            <p className="price-summary__origin">
              <span className="price-summary__label">At {product?.retailer ?? 'this shop'}</span>
              {unknownOrigin ? (
                <a className="price-summary__see" href={product.url} target="_blank" rel="noopener noreferrer">
                  See their price <ExternalIcon />
                </a>
              ) : (
                <strong className="price-summary__price">{origin == null ? 'Price not verified' : formatMoney(origin, panel.currency)}</strong>
              )}
            </p>
            {summary}
          </div>
          <ul className="offers">
            {offers.map((offer) => (
              <OfferRow
                key={offer.url}
                offer={offer}
                isBest={offer.url === panel.best_offer_url}
                sameCurrency={!panel.currency || offer.currency === panel.currency}
                onReject={onReject}
              />
            ))}
          </ul>
        </>
      )}
    </PanelFrame>
  );
}

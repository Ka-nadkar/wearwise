import { useState } from 'react';
import { formatMoney, hostnameOf, initialsOf, sameShop, withoutCode } from '../format.js';
import { ExternalIcon, SearchIcon, ShieldIcon } from './Icons.jsx';

function Placeholder() {
  return (
    <section className="product product--loading" aria-busy="true" aria-label="The product, still loading">
      <div className="product__image skeleton__block" />
      <div className="product__skeleton skeleton" aria-hidden="true">
        <span className="skeleton__line skeleton__line--short" />
        <span className="skeleton__line skeleton__line--title" />
        <span className="skeleton__line skeleton__line--short" />
        <span className="skeleton__line skeleton__line--price" />
      </div>
    </section>
  );
}

/** The product behind the pasted link, with its verified price and the buttons that belong to the page. */
export function ProductCard({ product, note = null, actions = null }) {
  const [failedImage, setFailedImage] = useState(null);
  if (!product) return <Placeholder />;

  const details = [product.brand, product.category, product.color].filter(Boolean);
  const showImage = product.image_url && failedImage !== product.image_url;
  return (
    <section className="product" aria-label="The product">
      <div className="product__image">
        {showImage ? (
          <img
            src={product.image_url}
            alt={product.title}
            loading="lazy"
            referrerPolicy="no-referrer"
            onError={() => setFailedImage(product.image_url)}
          />
        ) : (
          <span className="product__initials" aria-hidden="true">
            {initialsOf(product.title)}
          </span>
        )}
      </div>
      <div className="product__body">
        <div className="product__info">
          {details.length > 0 && <p className="product__details">{details.join(' · ')}</p>}
          <h2 className="product__title">{withoutCode(product.title, product.sku)}</h2>
          <p className="product__shop">
            At{' '}
            <a href={product.url} target="_blank" rel="noopener noreferrer">
              {product.retailer} <ExternalIcon />
            </a>
            {product.sku && (
              <>
                {' · '}Style <code>{product.sku}</code>
              </>
            )}
          </p>
          {product.identified_from && (
            <p className="found-elsewhere">
              <SearchIcon size={15} />
              {sameShop(product.identified_from, product.url) ? (
                <span>
                  This page couldn’t be read, so the product was identified from{' '}
                  <a href={product.identified_from} target="_blank" rel="noopener noreferrer">
                    another page of {product.retailer}
                  </a>
                  .
                </span>
              ) : (
                <span>
                  The page at {product.retailer} couldn’t be read, so this product was identified on{' '}
                  <a href={product.identified_from} target="_blank" rel="noopener noreferrer">
                    {hostnameOf(product.identified_from)}
                  </a>
                  , which sells the same item.
                </span>
              )}
            </p>
          )}
        </div>
        <div className="product__buy">
          <p className="product__price">
            {product.price == null ? (
              <span className="muted">
                {product.identified_from ? `See the price at ${product.retailer}` : 'No price could be confirmed on the page'}
              </span>
            ) : (
              <strong>{formatMoney(product.price, product.currency)}</strong>
            )}
            {product.price_verified && (
              <span className="pill pill--verified" title="This price appears on the shop’s own page">
                <ShieldIcon size={14} /> Price verified
              </span>
            )}
          </p>
          {note}
          <div className="product__actions">
            {actions}
            <a className="btn btn--ghost" href={product.url} target="_blank" rel="noopener noreferrer">
              View at {product.retailer} <ExternalIcon />
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}

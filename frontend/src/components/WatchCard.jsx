import { useState } from 'react';
import { formatMoney, initialsOf, timeAgo } from '../format.js';
import { RefreshIcon, TrashIcon } from './Icons.jsx';
import { Sparkline } from './Sparkline.jsx';

/** One saved product: its latest prices, how they moved, and the three things you can do with it. */
export function WatchCard({ item, busy, onOpen, onRefresh, onRemove }) {
  const [imageFailed, setImageFailed] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const cheaper = item.best_price != null && item.origin_price != null && item.best_price < item.origin_price;
  const checks = item.history.length;

  return (
    <li className="watch-card">
      <div className="watch-card__top">
        <div className="watch-card__image">
          {item.image_url && !imageFailed ? (
            <img src={item.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setImageFailed(true)} />
          ) : (
            <span aria-hidden="true">{initialsOf(item.title)}</span>
          )}
        </div>
        <div>
          <h3 className="watch-card__title">{item.title}</h3>
          <p className="muted">{[item.brand, item.retailer].filter(Boolean).join(' · ')}</p>
        </div>
      </div>

      <dl className="watch-card__prices">
        <div>
          <dt>At {item.retailer}</dt>
          <dd>{item.origin_price == null ? 'Price unavailable' : formatMoney(item.origin_price, item.currency)}</dd>
        </div>
        <div>
          <dt>{item.best_retailer ? `Best elsewhere (${item.best_retailer})` : 'Best elsewhere'}</dt>
          <dd className={cheaper ? 'is-cheaper' : undefined}>
            {item.best_price == null ? 'None found' : formatMoney(item.best_price, item.currency)}
          </dd>
        </div>
      </dl>

      <Sparkline history={item.history} currency={item.currency} />
      <p className="hint">
        {checks} {checks === 1 ? 'check' : 'checks'} · last {timeAgo(item.checked_at)}
      </p>

      <div className="watch-card__actions">
        <button type="button" className="btn btn--primary btn--small" onClick={() => onOpen(item.id)} disabled={busy}>
          Details
        </button>
        <button type="button" className="btn btn--ghost btn--small" onClick={() => onRefresh(item.id)} disabled={busy}>
          <RefreshIcon size={16} /> {busy === 'refresh' ? 'Checking…' : 'Check again'}
        </button>
        {confirming ? (
          <span className="confirm" role="group" aria-label="Remove this product?">
            <button type="button" className="btn btn--danger btn--small" onClick={() => onRemove(item.id)} disabled={busy}>
              Yes, remove
            </button>
            <button type="button" className="btn btn--ghost btn--small" onClick={() => setConfirming(false)}>
              Keep
            </button>
          </span>
        ) : (
          <button type="button" className="btn btn--ghost btn--small" onClick={() => setConfirming(true)} disabled={busy} title="Remove">
            <TrashIcon size={16} /> <span className="btn__label">Remove</span>
          </button>
        )}
      </div>
    </li>
  );
}

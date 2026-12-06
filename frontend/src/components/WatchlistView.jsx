import { useState } from 'react';
import * as api from '../api.js';
import { formatMoney } from '../format.js';
import { ArrowLeftIcon, HangerIcon, RefreshIcon, SearchIcon, TrashIcon } from './Icons.jsx';
import { Results } from './Results.jsx';
import { Sparkline } from './Sparkline.jsx';
import { WatchCard } from './WatchCard.jsx';

function History({ detail }) {
  const checks = [...detail.history].reverse(); // newest first in the table
  return (
    <section className="panel history" aria-labelledby="history-title">
      <header className="panel__head">
        <h2 id="history-title">Price history</h2>
      </header>
      <ul className="legend">
        <li>
          <span className="swatch swatch--origin" /> At {detail.retailer}
        </li>
        <li>
          <span className="swatch swatch--best" /> Best price elsewhere
        </li>
      </ul>
      <Sparkline history={detail.history} currency={detail.currency} large />
      <table className="checks">
        <thead>
          <tr>
            <th scope="col">Checked</th>
            <th scope="col">At {detail.retailer}</th>
            <th scope="col">Best elsewhere</th>
          </tr>
        </thead>
        <tbody>
          {checks.map((check) => (
            <tr key={check.at}>
              <td>{new Date(check.at).toLocaleString()}</td>
              <td>{formatMoney(check.origin, detail.currency)}</td>
              <td>{formatMoney(check.best, detail.currency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** A saved product opened up: its history and the analysis that was saved with it. */
function Detail({ detail, busy, onBack, onRefresh, onRemove, onReject, onRestore }) {
  const [confirming, setConfirming] = useState(false);
  const actions = (
    <>
      <button type="button" className="btn btn--primary" onClick={onRefresh} disabled={busy}>
        <RefreshIcon size={16} /> {busy === 'refresh' ? 'Checking…' : 'Check the price again'}
      </button>
      {confirming ? (
        <span className="confirm" role="group" aria-label="Remove this product?">
          <button type="button" className="btn btn--danger" onClick={onRemove} disabled={busy}>
            Yes, remove
          </button>
          <button type="button" className="btn btn--ghost" onClick={() => setConfirming(false)}>
            Keep
          </button>
        </span>
      ) : (
        <button type="button" className="btn btn--ghost" onClick={() => setConfirming(true)} disabled={busy}>
          <TrashIcon size={16} /> Remove
        </button>
      )}
    </>
  );
  const view = { product: detail.analysis.product, prices: detail.analysis.prices, reviews: detail.analysis.reviews, specs: detail.analysis.specs };
  return (
    <div className="detail">
      <h1 className="sr-only">Saved product</h1>
      <button type="button" className="link-button back" onClick={onBack}>
        <ArrowLeftIcon size={16} /> All saved products
      </button>
      <Results view={view} onReject={onReject} onRestore={onRestore} productActions={actions} between={<History detail={detail} />} />
    </div>
  );
}

/** The watchlist tab: every saved product as a card, and one of them opened up when asked. */
export function WatchlistView({ watch, notify, onGoAnalyse }) {
  const { items, loaded, busy, reload, refresh, remove } = watch;
  const [detail, setDetail] = useState(null);
  const [opening, setOpening] = useState(false);

  async function open(id) {
    setOpening(true);
    try {
      setDetail(await api.getWatchItem(id));
      window.scrollTo({ top: 0 });
    } catch (error) {
      notify(error.message, 'error');
    } finally {
      setOpening(false);
    }
  }

  async function refreshOpen() {
    const updated = await refresh(detail.id);
    if (updated) setDetail(updated);
  }

  async function removeOpen() {
    if (await remove(detail.id)) setDetail(null);
  }

  async function reject(offer) {
    try {
      const outcome = await api.rejectOffer(detail.url, offer.url);
      if (outcome.prices) setDetail((current) => ({ ...current, analysis: { ...current.analysis, prices: outcome.prices } }));
      await reload(); // the card's best price was corrected on the server
      notify(`${offer.retailer} is hidden and stays hidden for this product.`);
    } catch (error) {
      notify(error.message, 'error');
    }
  }

  async function restore() {
    try {
      const { restored } = await api.restoreOffers(detail.url);
      if (restored === 0) {
        notify('No matches were hidden for this product.');
        return;
      }
      const updated = await refresh(detail.id); // the saved analysis was made without them: check again
      if (updated) setDetail(updated);
    } catch (error) {
      notify(error.message, 'error');
    }
  }

  if (detail) {
    return (
      <Detail
        detail={detail}
        busy={busy[detail.id]}
        onBack={() => setDetail(null)}
        onRefresh={refreshOpen}
        onRemove={removeOpen}
        onReject={reject}
        onRestore={restore}
      />
    );
  }

  if (!loaded) return <p className="muted" role="status">Loading your watchlist…</p>;

  if (items.length === 0) {
    return (
      <div className="empty">
        <span className="empty__icon">
          <HangerIcon size={34} />
        </span>
        <h1>Nothing saved yet</h1>
        <p>Compare a product and press “Save to watchlist”. Wearwise then follows its price, and you can check it again whenever you like.</p>
        <button type="button" className="btn btn--primary" onClick={onGoAnalyse}>
          <SearchIcon size={18} /> Compare a product
        </button>
      </div>
    );
  }

  return (
    <section aria-labelledby="watch-title">
      <h1 id="watch-title" className="page-title">
        Your watchlist <span className="page-title__count">{items.length}</span>
      </h1>
      {opening && <p className="muted" role="status">Opening…</p>}
      <ul className="watch-grid">
        {items.map((item) => (
          <WatchCard key={item.id} item={item} busy={busy[item.id]} onOpen={open} onRefresh={refresh} onRemove={remove} />
        ))}
      </ul>
    </section>
  );
}

import { PricesPanel } from './PricesPanel.jsx';
import { ProductCard } from './ProductCard.jsx';
import { ReviewsPanel } from './ReviewsPanel.jsx';
import { SearchProgress } from './SearchProgress.jsx';
import { SpecsPanel } from './SpecsPanel.jsx';

/**
 * The product and its three panels. The Analyse page and the saved-product view both use it, so a
 * saved product looks exactly like the analysis it came from.
 *
 * While an analysis runs, the search animation stands in for everything until the product is
 * known, and a slim progress bar follows the product card until the last panel is in.
 */
export function Results({ view, onReject, onRestore, productNote, productActions, between = null }) {
  const running = view.phase === 'loading';
  if (running && !view.product) {
    return (
      <div className="results">
        <SearchProgress state={view} />
      </div>
    );
  }
  return (
    <div className="results">
      <ProductCard product={view.product} note={productNote} actions={productActions} />
      {running && <SearchProgress state={view} />}
      {between}
      <div className="panels">
        <PricesPanel panel={view.prices} product={view.product} onReject={onReject} onRestore={onRestore} hidden={view.hidden ?? 0} />
        <ReviewsPanel panel={view.reviews} />
        <SpecsPanel panel={view.specs} product={view.product} />
      </div>
    </div>
  );
}

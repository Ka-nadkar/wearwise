import { PricesPanel } from './PricesPanel.jsx';
import { ProductCard } from './ProductCard.jsx';
import { ReviewsPanel } from './ReviewsPanel.jsx';
import { SpecsPanel } from './SpecsPanel.jsx';

/**
 * The product and its three panels. The Analyse page and the saved-product view both use it, so a
 * saved product looks exactly like the analysis it came from.
 */
export function Results({ view, onReject, onRestore, productNote, productActions, between = null }) {
  return (
    <div className="results">
      <ProductCard product={view.product} note={productNote} actions={productActions} />
      {between}
      <div className="panels">
        <PricesPanel panel={view.prices} product={view.product} onReject={onReject} onRestore={onRestore} hidden={view.hidden ?? 0} />
        <ReviewsPanel panel={view.reviews} />
        <SpecsPanel panel={view.specs} />
      </div>
    </div>
  );
}

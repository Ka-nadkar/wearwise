import { HangerIcon, LinkIcon, SearchIcon } from './Icons.jsx';

/**
 * The box where a product link is pasted.
 *
 * On the start page it is the centrepiece, with a label and a hint. Once results are showing it
 * shrinks to a slim search bar (``compact``) so that the products have the room.
 */
export function UrlForm({ value, onChange, onSubmit, busy, mode, compact = false }) {
  return (
    <form
      className={compact ? 'url-form url-form--compact' : 'url-form'}
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <label htmlFor="product-link" className={compact ? 'sr-only' : 'url-form__label'}>
        Paste a product link
      </label>
      <div className="url-form__row">
        <span className="url-form__icon" aria-hidden="true">
          <LinkIcon size={18} />
        </span>
        <input
          id="product-link"
          type="text"
          inputMode="url"
          autoComplete="off"
          spellCheck="false"
          placeholder="https://www.shop.com/product-page"
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
        <button type="submit" className="btn btn--primary" disabled={busy || !value.trim()}>
          {busy ? (
            <>
              <HangerIcon size={18} className="swing" /> Comparing…
            </>
          ) : (
            <>
              <SearchIcon size={18} /> Compare prices
            </>
          )}
        </button>
      </div>
      {!compact && (
        <p className="hint">
          {mode === 'demo'
            ? 'In this demo, use one of the example products below.'
            : 'Works with product links from any shop. Use the link of one product, not a category or a search page.'}
        </p>
      )}
    </form>
  );
}

/**
 * The card around each of the three panels.
 *
 * A panel that has not arrived yet (``panel`` is null) shows a placeholder, one that has no data
 * explains why, and only a panel that is "ok" shows its content. So the card is never blank and a
 * slow panel never hides a fast one.
 */

function Placeholder() {
  return (
    <div className="skeleton" aria-hidden="true">
      <span className="skeleton__line" />
      <span className="skeleton__line skeleton__line--short" />
      <span className="skeleton__line" />
    </div>
  );
}

function Notice({ panel }) {
  const failed = panel.status === 'error';
  return (
    <p className={`notice ${failed ? 'notice--error' : 'notice--soft'}`}>
      <strong>{failed ? 'We couldn’t load this part. ' : 'Not enough to say. '}</strong>
      {panel.message}
    </p>
  );
}

export function PanelFrame({ id, title, icon, panel, className = '', children, footer = null, waiting = 'Loading…' }) {
  const loading = panel === null || panel === undefined;
  return (
    <section className={`panel ${className}${loading ? ' panel--waiting' : ''}`} aria-labelledby={`${id}-title`} aria-busy={loading}>
      <header className="panel__head">
        <span className="panel__icon">{icon}</span>
        <h2 id={`${id}-title`}>{title}</h2>
        {loading && (
          <span className="panel__wait">
            <span className="panel__spinner" aria-hidden="true" />
            {waiting}
          </span>
        )}
      </header>
      {loading ? <Placeholder /> : <div className="panel__body">{panel.status === 'ok' ? children : <Notice panel={panel} />}</div>}
      {!loading && footer ? <footer className="panel__foot">{footer}</footer> : null}
    </section>
  );
}

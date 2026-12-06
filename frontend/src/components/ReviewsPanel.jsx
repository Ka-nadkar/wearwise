import { hostnameOf, scorePosition } from '../format.js';
import { ChatIcon, CheckCircleIcon, ExternalIcon, MinusCircleIcon } from './Icons.jsx';
import { PanelFrame } from './PanelFrame.jsx';

const LABELS = { positive: 'Mostly positive', mixed: 'Mixed opinions', negative: 'Mostly negative' };

function Points({ title, kind, points }) {
  const Icon = kind === 'pro' ? CheckCircleIcon : MinusCircleIcon;
  const heading = (
    <h3 className="points__title">
      <Icon size={16} /> {title}
    </h3>
  );
  if (points.length === 0) {
    return (
      <div className={`points points--${kind}`}>
        {heading}
        <p className="muted">Nothing here could be backed by a quote.</p>
      </div>
    );
  }
  return (
    <div className={`points points--${kind}`}>
      {heading}
      <ul>
        {points.map((point) => (
          <li key={point.quote}>
            <strong>{point.text}</strong>
            <blockquote>“{point.quote}”</blockquote>
            <a href={point.source_url} target="_blank" rel="noopener noreferrer">
              {hostnameOf(point.source_url)} <ExternalIcon />
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ReviewsPanel({ panel }) {
  const footer = (
    <p className="hint">
      Every point comes with the words it is based on. We checked that each quote appears word for word on the page named under
      it.
    </p>
  );

  return (
    <PanelFrame
      id="reviews"
      title="What buyers say"
      icon={<ChatIcon />}
      panel={panel}
      className="panel--reviews"
      footer={footer}
      waiting="Reading reviews…"
    >
      {panel && (
        <>
          <div className="sentiment">
            <span className={`pill pill--${panel.label}`}>{LABELS[panel.label] ?? 'Opinions'}</span>
            <div className="scale-box">
              <span
                className="scale"
                role="img"
                aria-label={`Score ${panel.score} on a scale from -1, very negative, to 1, very positive`}
              >
                <span className="scale__marker" style={{ left: `${scorePosition(panel.score)}%` }} />
              </span>
              <span className="muted scale__ends" aria-hidden="true">
                <span>Negative</span>
                <span>Positive</span>
              </span>
            </div>
          </div>
          {panel.summary && <p className="summary">{panel.summary}</p>}
          <div className="points-grid">
            <Points title="What buyers like" kind="pro" points={panel.pros} />
            <Points title="What buyers dislike" kind="con" points={panel.cons} />
          </div>
          {panel.sources.length > 0 && (
            <details className="sources">
              <summary>
                {panel.sources.length} {panel.sources.length === 1 ? 'source' : 'sources'} quoted
              </summary>
              <ul>
                {panel.sources.map((source) => (
                  <li key={source.url}>
                    <a href={source.url} target="_blank" rel="noopener noreferrer">
                      {source.title || hostnameOf(source.url)} <ExternalIcon />
                    </a>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
    </PanelFrame>
  );
}

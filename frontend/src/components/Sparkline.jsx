import { formatMoney, shortDate } from '../format.js';

const PAD = 8;

/** One run of points per stretch of checks that found a price, so a check without one leaves a gap. */
function runsOf(history, key, x, y) {
  const runs = [];
  let run = [];
  history.forEach((point, index) => {
    if (point[key] === null || point[key] === undefined) {
      if (run.length) runs.push(run);
      run = [];
    } else {
      run.push([x(index), y(point[key])]);
    }
  });
  if (run.length) runs.push(run);
  return runs;
}

/**
 * The price of a saved product over time, as a small line chart.
 *
 * Two lines: the price at the shop whose link was pasted, and the best price found elsewhere. The
 * ``large`` version adds the lowest and highest price and the first and last date.
 */
export function Sparkline({ history, currency, large = false }) {
  const width = large ? 560 : 180;
  const height = large ? 170 : 52;
  const values = history.flatMap((point) => [point.origin, point.best]).filter((value) => value !== null && value !== undefined);
  if (values.length === 0) return <p className="muted">No prices recorded yet.</p>;
  if (history.length < 2) {
    // One check is a point, not a line: say when the chart will appear instead of drawing two lonely dots.
    return <p className="spark__empty">The price chart appears after the second check.</p>;
  }

  const low = Math.min(...values);
  const high = Math.max(...values);
  const left = large ? 72 : PAD;
  const right = width - PAD;
  const bottom = large ? 26 : PAD;
  const x = (index) => (history.length === 1 ? (left + right) / 2 : left + (index * (right - left)) / (history.length - 1));
  const y = (value) => (high === low ? (PAD + height - bottom) / 2 : PAD + (1 - (value - low) / (high - low)) * (height - PAD - bottom));

  const description =
    `Price history over ${history.length} ${history.length === 1 ? 'check' : 'checks'}: ` +
    `lowest ${formatMoney(low, currency)}, highest ${formatMoney(high, currency)}.`;

  return (
    <svg className={`spark${large ? ' spark--large' : ''}`} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={description}>
      {large && (
        <>
          <text x={left - 8} y={y(high) + 4} textAnchor="end" className="spark__label">
            {formatMoney(high, currency)}
          </text>
          {high !== low && (
            <text x={left - 8} y={y(low) + 4} textAnchor="end" className="spark__label">
              {formatMoney(low, currency)}
            </text>
          )}
          <text x={left} y={height - 6} textAnchor="start" className="spark__label">
            {shortDate(history[0].at)}
          </text>
          {history.length > 1 && (
            <text x={right} y={height - 6} textAnchor="end" className="spark__label">
              {shortDate(history[history.length - 1].at)}
            </text>
          )}
        </>
      )}
      {[
        ['best', 'spark__series spark__series--best'],
        ['origin', 'spark__series spark__series--origin'],
      ].map(([key, className]) =>
        runsOf(history, key, x, y).map((run, number) => (
          <g key={`${key}-${number}`} className={className}>
            {run.length > 1 && <polyline points={run.map((point) => point.join(',')).join(' ')} fill="none" />}
            {run.map(([cx, cy], index) => (
              <circle key={index} cx={cx} cy={cy} r={run.length === 1 ? 4 : 3} />
            ))}
          </g>
        )),
      )}
    </svg>
  );
}

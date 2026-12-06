import { useId } from 'react';
import { LOCKUP, MARK, WEAR_PATH, WISE_PATH } from './logoPaths.js';

/** An id that is safe inside ``url(#…)``, one per drawing, so two logos on a page never share a gradient. */
const gradientIdOf = (raw) => `ww${raw.replace(/[^a-zA-Z0-9]/g, '')}`;

/**
 * The mark: a hanger on a coral tile, with a check mark cut out of the hanger. The cut-out is the tile's
 * own gradient painted on top, so it needs no mask and draws the same everywhere.
 */
function MarkShapes({ gradientId }) {
  return (
    <>
      <defs>
        <linearGradient id={gradientId} x1="8" y1="2" x2="56" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor={MARK.from} />
          <stop offset="1" stopColor={MARK.to} />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="16" fill={`url(#${gradientId})`} />
      <path d={MARK.body} fill="#fff" stroke="#fff" strokeWidth="2" strokeLinejoin="round" />
      <path d={MARK.hook} fill="none" stroke="#fff" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round" />
      <path
        d={MARK.check}
        fill="none"
        stroke={`url(#${gradientId})`}
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </>
  );
}

export function LogoMark({ size = 40, className = '' }) {
  const gradientId = gradientIdOf(useId());
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <MarkShapes gradientId={gradientId} />
    </svg>
  );
}

/**
 * The mark with the name beside it. ``tone`` picks the colours for the background it sits on:
 * "on-dark" (white and peach) or "on-light" (plum and coral). The colours come from the stylesheet.
 */
export function Lockup({ height = 40, tone = 'on-dark', className = '' }) {
  const gradientId = gradientIdOf(useId());
  const width = (LOCKUP.width / LOCKUP.height) * height;
  return (
    <svg
      className={`lockup lockup--${tone} ${className}`.trim()}
      width={width}
      height={height}
      viewBox={`0 0 ${LOCKUP.width} ${LOCKUP.height}`}
      role="img"
      aria-label="Wearwise"
    >
      <MarkShapes gradientId={gradientId} />
      <path className="lockup__wear" transform={`translate(${LOCKUP.textX} ${LOCKUP.baseline})`} d={WEAR_PATH} />
      <path className="lockup__wise" transform={`translate(${LOCKUP.wiseX} ${LOCKUP.baseline})`} d={WISE_PATH} />
    </svg>
  );
}

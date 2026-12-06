import { useState } from 'react';
import { hostnameOf, sameShop } from '../format.js';
import { ListIcon } from './Icons.jsx';
import { PanelFrame } from './PanelFrame.jsx';

const FEW_SIZES = 12;

function Chips({ items }) {
  return (
    <ul className="chips">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}

function Sizes({ sizes }) {
  const [all, setAll] = useState(false);
  const shown = all ? sizes : sizes.slice(0, FEW_SIZES);
  return (
    <>
      <Chips items={shown} />
      {sizes.length > FEW_SIZES && (
        <button type="button" className="link-button" onClick={() => setAll(!all)}>
          {all ? 'Show fewer sizes' : `Show all ${sizes.length} sizes`}
        </button>
      )}
    </>
  );
}

function Row({ label, children }) {
  return (
    <div className="spec-row">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

export function SpecsPanel({ panel, product = null }) {
  const source = panel?.source_url;
  const link = source && (
    <a href={source} target="_blank" rel="noopener noreferrer">
      {sameShop(source, product?.url) ? `another page of ${product.retailer}` : hostnameOf(source)}
    </a>
  );
  const footer = source ? (
    <p className="hint">
      {sameShop(source, product?.url) ? <>As listed on {link}.</> : <>As listed by {link}, which sells the same product.</>} Only what
      that page states is listed here.
    </p>
  ) : (
    <p className="hint">Only what the product page itself states is listed here.</p>
  );
  return (
    <PanelFrame
      id="specs"
      title="Materials, sizes and care"
      icon={<ListIcon />}
      panel={panel}
      className="panel--specs"
      footer={footer}
      waiting="Reading the details…"
    >
      {panel && (
        <dl className="specs">
          {panel.materials.length > 0 && (
            <Row label="Materials">
              <Chips items={panel.materials} />
            </Row>
          )}
          {panel.care.length > 0 && (
            <Row label="Care">
              <Chips items={panel.care} />
            </Row>
          )}
          {panel.fit && <Row label="Fit">{panel.fit}</Row>}
          {panel.origin && <Row label="Made in">{panel.origin}</Row>}
          {panel.sizes.length > 0 && (
            <Row label="Sizes">
              <Sizes sizes={panel.sizes} />
            </Row>
          )}
          {panel.features.length > 0 && (
            <Row label="Features">
              <ul className="bullets">
                {panel.features.map((feature) => (
                  <li key={feature}>{feature}</li>
                ))}
              </ul>
            </Row>
          )}
        </dl>
      )}
    </PanelFrame>
  );
}

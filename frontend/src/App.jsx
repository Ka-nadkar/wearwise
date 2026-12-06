import { useEffect, useState } from 'react';
import { getConfig } from './api.js';
import { BookmarkIcon, ChatIcon, CheckIcon, LinkIcon, SearchIcon, ShieldIcon, SparkleIcon, TagIcon } from './components/Icons.jsx';
import { Lockup } from './components/Logo.jsx';
import { Results } from './components/Results.jsx';
import { SampleTiles } from './components/SampleTiles.jsx';
import { ThemeToggle } from './components/ThemeToggle.jsx';
import { Toasts } from './components/Toasts.jsx';
import { UrlForm } from './components/UrlForm.jsx';
import { WatchlistView } from './components/WatchlistView.jsx';
import { useAnalysis, useTheme, useToasts, useWatchlist } from './hooks.js';

const TRUST = [
  { icon: ShieldIcon, text: 'Prices checked on the shop’s own page' },
  { icon: ChatIcon, text: 'Review quotes, word for word' },
  { icon: BookmarkIcon, text: 'Follow any price on your watchlist' },
];

const STEPS = [
  {
    icon: LinkIcon,
    title: 'Paste a link',
    text: 'Copy the address of a product page from any fashion shop and paste it into the box at the top.',
  },
  {
    icon: TagIcon,
    title: 'See where it costs less',
    text: 'Wearwise finds the same item in other shops, shows what buyers say and lists what it is made of.',
  },
  {
    icon: BookmarkIcon,
    title: 'Buy, or keep watching',
    text: 'Go straight to the best deal, or save the product and come back to see how its price moves.',
  },
];

/** The bar at the top: the brand, the two pages, the demo label when it applies, and the theme switch. */
function AppBar({ demo, tab, onTab, count, theme, onToggleTheme, onHome }) {
  return (
    <header className="appbar">
      <div className="wrap appbar__inner">
        <button type="button" className="appbar__brand" onClick={onHome} aria-label="Wearwise, back to the start">
          <Lockup height={38} />
        </button>
        <nav className="appbar__nav" aria-label="Main">
          <button type="button" className="navtab" aria-current={tab === 'analyse' ? 'page' : undefined} onClick={() => onTab('analyse')}>
            <SearchIcon size={16} />
            <span>
              Compare<span className="navtab__more"> prices</span>
            </span>
          </button>
          <button type="button" className="navtab" aria-current={tab === 'watchlist' ? 'page' : undefined} onClick={() => onTab('watchlist')}>
            <BookmarkIcon size={16} /> Watchlist {count > 0 && <span className="count">{count}</span>}
          </button>
        </nav>
        <div className="appbar__tools">
          {demo && (
            <span className="mode" title="This demo works with recorded example products">
              Demo
            </span>
          )}
          <ThemeToggle theme={theme} onToggle={onToggleTheme} />
        </div>
      </div>
    </header>
  );
}

/** What visitors see before they have pasted anything: the question, the box that answers it, and why to trust it. */
function Hero({ children }) {
  return (
    <section className="hero" aria-labelledby="hero-title">
      <p className="eyebrow">
        <SparkleIcon size={14} /> Smarter fashion shopping
      </p>
      <h1 id="hero-title" className="hero__title">
        Is it cheaper <em>somewhere else</em>?
      </h1>
      <p className="hero__lead">
        Paste the link of a fashion product. Wearwise finds the same item in other shops, shows what buyers say and lists what it is
        made of.
      </p>
      {children}
      <ul className="trust">
        {TRUST.map(({ icon: TrustIcon, text }) => (
          <li key={text}>
            <TrustIcon size={18} /> {text}
          </li>
        ))}
      </ul>
    </section>
  );
}

function HowItWorks() {
  return (
    <section className="how" aria-labelledby="how-title">
      <h2 id="how-title" className="how__title">
        How Wearwise works
      </h2>
      <ol className="how__steps">
        {STEPS.map((step, index) => {
          const StepIcon = step.icon;
          return (
            <li key={step.title}>
              <span className="how__icon">
                <StepIcon size={22} />
              </span>
              <p className="how__step">Step {index + 1}</p>
              <h3>{step.title}</h3>
              <p className="how__text">{step.text}</p>
            </li>
          );
        })}
      </ol>
      <aside className="promise">
        <span className="promise__icon">
          <ShieldIcon size={24} />
        </span>
        <div>
          <h3>Checked, not guessed</h3>
          <p>
            A price is only shown when it appears on the shop’s own page. A review quote is only shown when it appears word for word
            on its source. When Wearwise is not sure two products are the same, it says so, and you can hide any match that is
            wrong.
          </p>
        </div>
      </aside>
    </section>
  );
}

function Footer({ onTab }) {
  function go(tab) {
    onTab(tab);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  return (
    <footer className="site-footer">
      <div className="wrap site-footer__grid">
        <div className="site-footer__about">
          <Lockup height={34} />
          <p>Compare fashion prices, reviews and materials before you buy.</p>
        </div>
        <nav aria-label="Footer">
          <h2 className="site-footer__heading">Wearwise</h2>
          <ul>
            <li>
              <button type="button" onClick={() => go('analyse')}>
                Compare prices
              </button>
            </li>
            <li>
              <button type="button" onClick={() => go('watchlist')}>
                Your watchlist
              </button>
            </li>
          </ul>
        </nav>
        <div>
          <h2 className="site-footer__heading">Good to know</h2>
          <ul className="site-footer__facts">
            <li>Prices come from each shop’s own page.</li>
            <li>Every review quote is checked against its source.</li>
            <li>Summaries are written by an AI; the quotes show where they come from.</li>
          </ul>
        </div>
      </div>
      <div className="site-footer__legal">
        <div className="wrap">
          <p>
            © {new Date().getFullYear()} Wearwise. Prices, availability and reviews come from the shops’ own pages and can change, so
            check the price at the shop before you buy.
          </p>
        </div>
      </div>
    </footer>
  );
}

export default function App() {
  const { toasts, notify, dismiss } = useToasts();
  const { state, analyse, reject, restore, reset } = useAnalysis(notify);
  const watch = useWatchlist(notify);
  const { theme, toggle: toggleTheme } = useTheme();
  const [config, setConfig] = useState(null);
  const [tab, setTab] = useState(() => (window.location.hash === '#watchlist' ? 'watchlist' : 'analyse'));
  const [link, setLink] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getConfig().then(setConfig).catch((error) => notify(error.message, 'error'));
  }, [notify]);

  useEffect(() => {
    window.history.replaceState(null, '', tab === 'watchlist' ? '#watchlist' : window.location.pathname);
    window.scrollTo({ top: 0 }); // a new page starts at its top, even when the link was clicked far down the old one
  }, [tab]);

  const busy = state.phase === 'loading';
  const idle = state.phase === 'idle';
  const product = state.product;
  const saved = product ? watch.items.some((item) => item.url === product.url) : false;

  async function save() {
    setSaving(true);
    try {
      await watch.save(product.url);
      notify('Saved. Its price is now followed on your watchlist.');
    } catch (error) {
      notify(error.message, 'error');
    } finally {
      setSaving(false);
    }
  }

  function goHome() {
    reset();
    setLink('');
    setTab('analyse');
  }

  function pickSample(sample) {
    setLink(sample.url);
    window.scrollTo({ top: 0 }); // the tiles are far down the start page, the results begin at the top
    analyse(sample.url);
  }

  const cachedNote = state.cached && state.phase === 'done' && (
    <p className="hint">
      Showing results from a few minutes ago.{' '}
      <button type="button" className="link-button" onClick={() => analyse(state.url, { fresh: true })}>
        Refresh
      </button>
    </p>
  );

  const saveButton = (
    <button type="button" className="btn btn--primary" onClick={saved ? () => setTab('watchlist') : save} disabled={busy || saving || !product}>
      {saved ? <CheckIcon size={16} /> : <BookmarkIcon size={16} />} {saved ? 'Saved: view watchlist' : saving ? 'Saving…' : 'Save to watchlist'}
    </button>
  );

  const renderForm = (compact) => (
    <UrlForm value={link} onChange={setLink} onSubmit={() => analyse(link.trim())} busy={busy} mode={config?.mode} compact={compact} />
  );

  const demo = config?.mode === 'demo';

  return (
    <>
      <AppBar demo={demo} tab={tab} onTab={setTab} count={watch.items.length} theme={theme} onToggleTheme={toggleTheme} onHome={goHome} />

      <main className="wrap" id="main">
        {tab === 'analyse' ? (
          idle ? (
            <>
              <Hero>{renderForm(false)}</Hero>
              <SampleTiles samples={config?.samples ?? []} demo={demo} onPick={pickSample} />
              <HowItWorks />
            </>
          ) : (
            <>
              <h1 className="sr-only">Compare prices for a product</h1>
              <div className="form-slot">{renderForm(true)}</div>
              {state.phase === 'failed' && (
                <div className="banner banner--error" role="alert">
                  <strong>We couldn’t compare that link.</strong> {state.error}
                </div>
              )}
              {state.phase === 'failed' && !product && <SampleTiles samples={config?.samples ?? []} demo={demo} onPick={pickSample} />}
              {(state.phase === 'loading' || state.phase === 'done' || (state.phase === 'failed' && product)) && (
                <Results view={state} onReject={reject} onRestore={restore} productNote={cachedNote} productActions={saveButton} />
              )}
            </>
          )
        ) : (
          <WatchlistView watch={watch} notify={notify} onGoAnalyse={() => setTab('analyse')} />
        )}
      </main>

      <Footer onTab={setTab} />
      <Toasts toasts={toasts} onDismiss={dismiss} />
    </>
  );
}

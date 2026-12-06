import { progressOf } from '../progress.js';
import { ChatIcon, CheckIcon, ListIcon, TagIcon } from './Icons.jsx';
import { LogoMark } from './Logo.jsx';

const AGENTS = [
  { key: 'prices', Icon: TagIcon },
  { key: 'reviews', Icon: ChatIcon },
  { key: 'specs', Icon: ListIcon },
];

function StepMark({ status }) {
  return (
    <span className={`step-mark step-mark--${status}`} aria-hidden="true">
      {status === 'done' && <CheckIcon size={13} />}
    </span>
  );
}

const STATUS_WORDS = { done: 'done', active: 'in progress', waiting: 'waiting' };

/**
 * Until the product is known: the search itself. Three helpers, one per panel, circle the link
 * while it is read, and the list beside them says what is happening.
 */
function Seeker({ progress }) {
  return (
    <section className="seeker-card" aria-labelledby="seeker-title">
      <div className="seeker" aria-hidden="true">
        <span className="seeker__sweep" />
        <span className="seeker__ring" />
        <span className="seeker__ring seeker__ring--2" />
        <span className="seeker__ring seeker__ring--3" />
        <span className="seeker__orbit">
          {AGENTS.map(({ key, Icon }) => (
            <span key={key} className={`seeker__slot seeker__slot--${key}`}>
              <span className={`seeker__agent seeker__agent--${key}`}>
                <Icon size={18} />
              </span>
            </span>
          ))}
        </span>
        <span className="seeker__core">
          <LogoMark size={44} />
        </span>
      </div>

      <div className="seeker-card__text">
        <h2 id="seeker-title" className="seeker-card__title">
          Looking for your product
        </h2>
        <p className="seeker-card__lead">Wearwise reads the product page, then searches other shops for the same item.</p>
        <ol className="steps">
          {progress.steps.map((step) => (
            <li key={step.key} className={`step step--${step.status}${step.detour ? ' step--detour' : ''}`}>
              <StepMark status={step.status} />
              <span className="step__text">
                <span className="step__label">
                  {step.label}
                  <span className="sr-only">, {STATUS_WORDS[step.status]}</span>
                </span>
                <span className="step__detail">{step.detail}</span>
              </span>
            </li>
          ))}
        </ol>
        <p className="sr-only" role="status">
          {progress.current.detail}
        </p>
      </div>
    </section>
  );
}

/** Once the product is known: a slim bar under it while the three panels fill in. */
function ProgressStrip({ progress }) {
  const panels = progress.steps.slice(1);
  return (
    <div className="progress">
      <div className="progress__head">
        <span className="progress__title">Gathering prices, reviews and details…</span>
        <span className="sr-only" role="status">
          {progress.current.label}
        </span>
        <span className="progress__count">
          {progress.ready} of {panels.length} ready
        </span>
      </div>
      <div className="progress__bar" aria-hidden="true">
        <span className="progress__fill" style={{ width: `${progress.percent}%` }} />
      </div>
      <ul className="progress__chips">
        {panels.map((step) => (
          <li key={step.key} className={`progress__chip progress__chip--${step.status}`}>
            <StepMark status={step.status} />
            {step.label}
            <span className="sr-only">, {STATUS_WORDS[step.status]}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** What the visitor sees while an analysis runs: the search until the product is found, then the progress of its panels. */
export function SearchProgress({ state }) {
  const progress = progressOf(state);
  return state.product ? <ProgressStrip progress={progress} /> : <Seeker progress={progress} />;
}

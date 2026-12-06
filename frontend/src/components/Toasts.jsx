import { CloseIcon } from './Icons.jsx';

/** Short messages in the corner. A polite live region, so a screen reader announces them too. */
export function Toasts({ toasts, onDismiss }) {
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <p key={toast.id} className={`toast toast--${toast.kind}`}>
          <span>{toast.message}</span>
          <button type="button" className="toast__close" onClick={() => onDismiss(toast.id)} aria-label="Dismiss message">
            <CloseIcon />
          </button>
        </p>
      ))}
    </div>
  );
}

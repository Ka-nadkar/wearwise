import { MoonIcon, SunIcon } from './Icons.jsx';

/** One button that switches between the light and the dark theme. It shows the theme you would get. */
export function ThemeToggle({ theme, onToggle }) {
  const dark = theme === 'dark';
  return (
    <button
      type="button"
      className="icon-button"
      onClick={onToggle}
      aria-pressed={dark}
      aria-label="Dark theme"
      title={dark ? 'Switch to the light theme' : 'Switch to the dark theme'}
    >
      {dark ? <SunIcon size={18} /> : <MoonIcon size={18} />}
    </button>
  );
}

import React from 'react';

/**
 * SimpleIcon — plain, instantly readable section icons.
 * Inline SVG, one stroke style, no emoji. Each icon says what the
 * section does at a glance: chat bubble = ask, book = load past
 * results, chart = teach, sliders = adjust, ticket = picks,
 * check = how picks did, list = games, folder = saved data,
 * clipboard = past runs.
 */
const PATHS = {
  chat: 'M4 5h16v11H9l-5 4z M8 9h8 M8 12h5',
  book: 'M5 4h13v16H5z M5 4v16 M9 8h6 M9 12h6',
  chart: 'M4 20V10 M10 20V4 M16 20v-8 M21 20H3',
  sliders: 'M5 7h9 M18 7h1 M5 12h3 M12 12h7 M5 17h11 M20 17h-1 M16 4v6 M10 9v6 M18 14v6',
  ticket: 'M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4z M14 6v2 M14 11v2 M14 16v2',
  check: 'M4 12.5 9.5 18 20 6.5',
  list: 'M8 6h13 M8 12h13 M8 18h13 M3.5 6h.01 M3.5 12h.01 M3.5 18h.01',
  folder: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  clipboard: 'M6 4h12v17H6z M9 4a3 3 0 0 1 6 0 M9 11h6 M9 15h4',
  target: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z M12 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2z',
  search: 'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12z M15.5 15.5 21 21',
};

export default function SimpleIcon({ name, size = 26 }) {
  const d = PATHS[name] || PATHS.list;
  return (
    <svg
      className="simple-icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      data-icon={name}
    >
      <path d={d} />
    </svg>
  );
}

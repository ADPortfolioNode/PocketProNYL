import React, { act } from 'react';
import { createRoot } from 'react-dom/client';

// eslint-disable-next-line import/first
import SimpleIcon from './SimpleIcon';

global.IS_REACT_ACT_ENVIRONMENT = true;

function renderIcon(name) {
  const el = document.createElement('div');
  document.body.appendChild(el);
  const root = createRoot(el);
  act(() => {
    root.render(<SimpleIcon name={name} />);
  });
  return { el, cleanup: () => { act(() => root.unmount()); el.remove(); } };
}

test('renders a plain svg icon for each section name', () => {
  ['chat', 'book', 'chart', 'sliders', 'ticket', 'check', 'list', 'folder', 'clipboard'].forEach((name) => {
    const { el, cleanup } = renderIcon(name);
    const svg = el.querySelector(`svg[data-icon="${name}"]`);
    expect(svg).not.toBeNull();
    expect(svg.getAttribute('aria-hidden')).toBe('true');
    cleanup();
  });
});

test('unknown icon name falls back instead of breaking', () => {
  const { el, cleanup } = renderIcon('nope');
  expect(el.querySelector('svg.simple-icon')).not.toBeNull();
  cleanup();
});

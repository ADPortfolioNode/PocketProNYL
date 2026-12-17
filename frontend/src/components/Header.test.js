import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import Header from './Header';

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let container;
let root;
let scrollTo;
beforeEach(() => {
  scrollTo = jest.fn();
  window.scrollTo = scrollTo;
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});
afterEach(() => {
  act(() => root.unmount());
  container.remove();
});

const renderHeader = (initialEntries = ['/'], startupStatus = null) => {
  act(() => root.render(
    <MemoryRouter initialEntries={initialEntries}>
      <Header startupStatus={startupStatus} />
    </MemoryRouter>
  ));
};

test('header carries the top anchor so the page starts at the top', () => {
  renderHeader();
  const header = container.querySelector('header.magazine-header');
  expect(header).not.toBeNull();
  expect(header.id).toBe('top');
});

test('page scrolls to top on mount and on route change', () => {
  renderHeader(['/']);
  expect(scrollTo).toHaveBeenCalledWith(0, 0);
  scrollTo.mockClear();
  const resourcesLink = Array.from(container.querySelectorAll('a'))
    .find((a) => a.textContent.trim() === 'Resources');
  expect(resourcesLink).not.toBeUndefined();
  act(() => {
    resourcesLink.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  });
  expect(scrollTo).toHaveBeenCalledWith(0, 0);
});

test('idle or unknown status reads Ready, never Ingesting 0%', () => {
  renderHeader(['/'], { status: 'unknown', progress: 0, total: 8, percent_complete: 0 });
  expect(container.textContent).toContain('Ready');
  expect(container.textContent).not.toContain('Ingesting');
  expect(container.textContent).not.toContain('0%');
});

test('loading status reads Loading game data with percent', () => {
  renderHeader(['/'], {
    status: 'ingesting', progress: 2, total: 8, percent_complete: 45,
    current_game: 'take5', current_game_rows_fetched: 120, current_game_rows_total: 300,
  });
  expect(container.textContent).toContain('Loading game data');
  expect(container.textContent).toContain('45%');
  expect(container.textContent).not.toContain('Ingesting');
});

test('error or stalled status reads a plain-language failure', () => {
  renderHeader(['/'], { status: 'error', progress: 0, total: 8, percent_complete: 0 });
  expect(container.textContent).toContain("Game data didn’t load");
  renderHeader(['/'], { status: 'ingesting', stalled: true, percent_complete: 10 });
  expect(container.textContent).toContain("Game data didn’t load");
});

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

describe('clickable WiFi phone link in the header', () => {
  const originalFetch = global.fetch;
  afterEach(() => { global.fetch = originalFetch; });

  test('shows a clickable phone link with LAN IP and current port', async () => {
    global.fetch = jest.fn(() => Promise.resolve({
      ok: true,
      json: () => Promise.resolve({ app: 'PocketProNYGames', lan_ip: '192.168.1.42' }),
    }));
    renderHeader();
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
    const link = Array.from(container.querySelectorAll('a'))
      .find((a) => a.textContent.includes('Open on your phone (same WiFi):'));
    expect(link).not.toBeUndefined();
    const port = window.location.port ? `:${window.location.port}` : '';
    expect(link.getAttribute('href')).toBe(`http://192.168.1.42${port}/`);
    expect(link.textContent).toContain(`http://192.168.1.42${port}`);
    expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/api/wifi-link'));
  });

  test('no WiFi address: plain words, no invented link', async () => {
    global.fetch = jest.fn(() => Promise.resolve({
      ok: true,
      json: () => Promise.resolve({ app: 'PocketProNYGames', lan_ip: null }),
    }));
    renderHeader();
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
    expect(container.textContent).toContain('could not find your WiFi address');
    const link = Array.from(container.querySelectorAll('a'))
      .find((a) => a.textContent.includes('Open on your phone'));
    expect(link).toBeUndefined();
  });
});

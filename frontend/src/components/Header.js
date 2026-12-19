import React, { useState, useEffect } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import getApiBase from '../utils/apiBase';

// Clickable phone link in the header (Deo: "clickable WiFi links").
// The backend supplies this computer's LAN address (start.sh detects
// it and passes it in); the port is this page's real frontend port,
// so a port+1 bump is reflected. Already on the LAN address (the
// phone itself)? The link is simply this origin. No usable address:
// plain words, no invented link.
export function WifiLink() {
  const [lanIp, setLanIp] = useState(undefined);
  useEffect(() => {
    let cancelled = false;
    fetch(`${getApiBase()}/api/wifi-link`)
      .then((r) => (r.ok ? r.json() : { lan_ip: null }))
      .catch(() => ({ lan_ip: null }))
      .then((d) => {
        if (!cancelled) setLanIp((d && d.lan_ip) || null);
      });
    return () => { cancelled = true; };
  }, []);
  const { protocol, hostname, port } = window.location;
  const onLan = hostname && !['localhost', '127.0.0.1', '::1'].includes(hostname);
  const host = onLan ? hostname : lanIp;
  if (!host) {
    return lanIp === undefined ? null : (
      <span className="magazine-wifi-link is-plain" role="status">
        📱 Phone link: could not find your WiFi address — use the localhost link on this computer
      </span>
    );
  }
  const href = `${protocol}//${host}${port ? `:${port}` : ''}/`;
  return (
    <a
      className="magazine-wifi-link"
      href={href}
      title="Anyone on the same WiFi can open this link too — only use it on a network you trust."
    >
      📱 Open on your phone (same WiFi): {href.replace(/\/$/, '')}
    </a>
  );
}

const Header = ({ startupStatus }) => {
  const [showProgress, setShowProgress] = useState(true);
  const location = useLocation();

  // Top anchor: the page always starts at the top on route change.
  // The header itself carries id="top" so #top links land here too.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);

  useEffect(() => {
    if (startupStatus?.status === 'completed') {
      const timer = setTimeout(() => setShowProgress(false), 2500);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [startupStatus?.status]);

  const progress = Number(startupStatus?.progress || 0);
  const total = Number(startupStatus?.total || 8) || 8;
  const percentFromApi = Number(startupStatus?.percent_complete);
  const progressPercentage = Number.isFinite(percentFromApi)
    ? Math.min(percentFromApi, 100)
    : Math.min((progress / total) * 100, 100);
  const status = String(startupStatus?.status || '').toLowerCase();
  const isLoading = ['ingesting', 'fetching', 'running'].includes(status);
  const isError = ['error', 'failed'].includes(status) || startupStatus?.stalled === true;
  const rows = Number(startupStatus?.current_game_rows_fetched || 0);
  const rowsTotal = Number(startupStatus?.current_game_rows_total || 0);
  const game = startupStatus?.current_game
    ? String(startupStatus.current_game).replace(/[_-]+/g, ' ').toUpperCase()
    : '';

  return (
    <header id="top" className="magazine-header">
      <div className="magazine-header__inner">
        <a className="magazine-brand" href="/">
          Pocket<span>Pro</span>:NYGames
        </a>
        <nav className="magazine-nav" aria-label="Primary">
          <NavLink to="/" end className={({ isActive }) => `magazine-nav-link${isActive ? ' is-active' : ''}`}>
            Dashboard
          </NavLink>
          <NavLink to="/resources" className={({ isActive }) => `magazine-nav-link${isActive ? ' is-active' : ''}`}>
            Resources
          </NavLink>
        </nav>
        <WifiLink />
        {isError ? (
          <span className="magazine-badge" role="status">
            Game data didn&rsquo;t load — make sure the app is running, then try again
          </span>
        ) : showProgress && isLoading ? (
          <div className="magazine-ingest" aria-label="Loading game data">
            <div className="meta">
              Loading game data&hellip;
              {game ? ` ${game}` : ''}
              {rows > 0 ? ` · ${rows.toLocaleString()}${rowsTotal ? ` / ${rowsTotal.toLocaleString()}` : ''} draws` : ''}
              {' · '}
              {Math.round(progressPercentage)}%
            </div>
            <div className="magazine-progress">
              <span style={{ width: `${Math.max(progressPercentage, 2)}%` }} />
            </div>
          </div>
        ) : (
          <span className="magazine-badge" role="status">Ready</span>
        )}
      </div>
    </header>
  );
};

export default Header;

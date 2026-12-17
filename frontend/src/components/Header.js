import React, { useState, useEffect } from 'react';
import { NavLink, useLocation } from 'react-router-dom';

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

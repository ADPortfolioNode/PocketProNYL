// Compute a browser-resolvable API base at runtime.
//
// Dynamic WiFi fix (SBA PR #42 pattern, Deo 2027-01-01): a private-LAN
// page origin (192.168/10/172.16-31) always uses same-origin /api
// through the nginx proxy, ignoring any baked/stale REACT_APP_API_BASE
// or backend_host value — those point somewhere the phone/other WiFi
// device cannot reach (itself, an old LAN address, a Docker name),
// while the page itself was just served by this frontend.
export function isPrivateLanHostname(hostname) {
  return /^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)/.test(
    String(hostname || ''),
  );
}

export function getApiBase() {
  try {
    const hostname =
      typeof window !== 'undefined' && window.location
        ? window.location.hostname
        : '';
    // Same-origin ('' + '/api/...' callers) on the WiFi link, always.
    // A backend_host query param is never read here, so a stale one
    // cannot override the LAN origin either.
    if (isPrivateLanHostname(hostname)) return '';

    const raw = (process.env.REACT_APP_API_BASE || '').toString().trim();
    // Prefer explicit http(s) env var when provided
    if (raw && /^https?:\/\//i.test(raw)) return raw.replace(/\/+$/, '');
    // Allow relative API base (e.g., /api) for same-origin proxy
    if (raw && raw.startsWith('/')) return raw.replace(/\/+$/, '');
    // If env provided without scheme, assume http
    if (raw) return `http://${raw.replace(/\/+$/, '')}`;

    // Empty base means use relative paths with nginx proxy (production)
    return '';
  } catch (e) {
    return '';
  }
}

// Export the function as the default so callers can compute the base at runtime:
export default getApiBase;

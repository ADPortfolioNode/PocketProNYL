import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { getApiBase } from '../utils/apiBase';

/**
 * WorkingAnimation — "Working on it…" while background work runs.
 * The backend renders matplotlib frames of the current threads
 * (teaching, loading past results, checking picks); this polls
 * the plain status and refreshes the frame so it animates.
 * When nothing is running it renders nothing — collapsed, no
 * empty box cluttering the screen. With prefers-reduced-motion
 * the frame is shown once, still, with the same plain label.
 */
export default function WorkingAnimation({ pollMs = 2000, frameMs = 700 }) {
  const [threads, setThreads] = useState([]);
  const [tick, setTick] = useState(0);
  const reduced = typeof window !== 'undefined'
    && window.matchMedia
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  useEffect(() => {
    let alive = true;
    const check = async () => {
      try {
        const res = await axios.get(`${getApiBase()}/api/threads/status`, { timeout: 8000 });
        if (alive) setThreads(res?.data?.threads || []);
      } catch (e) {
        if (alive) setThreads([]);
      }
    };
    check();
    const id = setInterval(check, pollMs);
    return () => { alive = false; clearInterval(id); };
  }, [pollMs]);

  useEffect(() => {
    if (!threads.length || reduced) return undefined;
    const id = setInterval(() => setTick((t) => t + 1), frameMs);
    return () => clearInterval(id);
  }, [threads.length, reduced, frameMs]);

  if (!threads.length) return null; // collapsed: nothing running, nothing shown

  const labels = threads.map((t) => t.label).join(' · ');
  return (
    <section className="working-animation" aria-label="Working on it" aria-live="polite">
      <p className="working-animation-label">Working on it… {labels}</p>
      <img
        className="working-animation-frame"
        src={`${getApiBase()}/api/threads/animation.png?t=${reduced ? 0 : tick}`}
        alt=""
      />
      <p className="working-animation-note">You can keep looking around — this goes away when it is done.</p>
    </section>
  );
}

import { useEffect, useState } from 'react';

/**
 * useLiveChartImage — swap in a chart frame only after it loads.
 *
 * The chart components refresh their PNG every couple of seconds while a
 * workflow runs. Pointing the visible <img> straight at each new URL can
 * blank the chart while the next frame is still rendering (or when one
 * refresh fails under load). This hook preloads the candidate frame and
 * keeps the last good frame on screen until the new one is ready, so the
 * animation never goes blank between frames.
 */
export default function useLiveChartImage(candidateSrc) {
  const [displayedSrc, setDisplayedSrc] = useState(null);
  const [failedSrc, setFailedSrc] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const preload = new Image();
    preload.onload = () => {
      if (cancelled) return;
      setDisplayedSrc(candidateSrc);
      setFailedSrc(null);
    };
    preload.onerror = () => {
      if (cancelled) return;
      setFailedSrc(candidateSrc);
    };
    preload.src = candidateSrc;
    return () => {
      cancelled = true;
    };
  }, [candidateSrc]);

  return { displayedSrc, failed: failedSrc === candidateSrc };
}

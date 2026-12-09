import { useEffect, useState } from 'preact/hooks';
import { readSession, writeSession } from './session';

const NUDGE_KEY = 'gotchu:nudge-dismissed';
const NUDGE_DELAY_MS = 4000;

/**
 * The speech bubble beside the launcher. It shows once per visit: as soon as it appears
 * it is marked as seen, so later pages don't show it again.
 */
export function useNudge(retailer: string, text: string) {
  const key = `${NUDGE_KEY}:${retailer}`;
  const [hidden, setHidden] = useState(() => readSession(key) !== null);
  const [due, setDue] = useState(false);

  useEffect(() => {
    if (hidden || !text) return;
    const timer = setTimeout(() => {
      writeSession(key, '1');
      setDue(true);
    }, NUDGE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [hidden, text, key]);

  function hide() {
    setHidden(true);
    writeSession(key, '1');
  }

  return { visible: due && !hidden && text !== '', hide };
}

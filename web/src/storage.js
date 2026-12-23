// Everything personal (saved jobs, notes, details) stays in this browser.
import { useCallback, useState } from 'react';

const KEYS = { filters: 'eja.filters.v2', tracker: 'eja.tracker.v1', profile: 'eja.profile.v1', install: 'eja.install.dismissed.v1', installed: 'eja.installed.v1' };

export function read(name, fallback) {
  try {
    const v = localStorage.getItem(KEYS[name]);
    return v ? JSON.parse(v) : fallback;
  } catch { return fallback; }
}
function write(name, value) {
  try { localStorage.setItem(KEYS[name], JSON.stringify(value)); } catch { /* private mode: kept in memory only */ }
}

/** useState that also saves to this browser. */
export function useStored(name, initial) {
  const [value, setValue] = useState(() => (typeof initial === 'function' ? initial(read(name, null)) : read(name, initial)));
  const set = useCallback((next) => setValue((old) => {
    const v = typeof next === 'function' ? next(old) : next;
    write(name, v);
    return v;
  }), [name]);
  return [value, set];
}

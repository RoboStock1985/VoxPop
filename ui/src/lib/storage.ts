/**
 * Per-viewer conveniences in localStorage (the Booth's line draft and the
 * like). Storage can be blocked or cleared at any time, so every access is
 * guarded and the app works the same without it. Nothing that must persist
 * reliably lives here: that is the engine's job (SPEC §18.2). Keys are
 * `voxpop.*`; there is no migration from LyreBird's keys (SPEC §1.1.1).
 */

const PREFIX = 'voxpop.';

export function loadJson<T>(key: string, accept: (value: unknown) => value is T): T | null {
  try {
    const raw = window.localStorage.getItem(PREFIX + key);
    if (raw === null) return null;
    const value: unknown = JSON.parse(raw);
    return accept(value) ? value : null;
  } catch (err) {
    console.warn(`VoxPop: could not read saved "${key}"`, err);
    return null;
  }
}

export function saveJson(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(PREFIX + key, JSON.stringify(value));
  } catch (err) {
    console.warn(`VoxPop: could not save "${key}"`, err);
  }
}

/** Debounced saver so typing in the Booth does not write on every keystroke. */
export function debouncedSaver(key: string, delayMs = 400): (value: unknown) => void {
  let timer: number | undefined;
  let latest: unknown;
  return (value: unknown) => {
    latest = value;
    window.clearTimeout(timer);
    timer = window.setTimeout(() => saveJson(key, latest), delayMs);
  };
}

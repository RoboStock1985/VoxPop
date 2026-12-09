/**
 * "Reduce motion" = the OS asks for it (prefers-reduced-motion) or the user
 * turned it on in Settings. The App mirrors the result onto <html
 * data-motion="reduce"> for CSS; canvas animations read it from this hook.
 *
 * The Settings value is pushed in with `setReduceMotionSetting` (by whatever
 * holds the settings), so this module depends on no app state.
 */
import { useSyncExternalStore } from 'react';

const QUERY = '(prefers-reduced-motion: reduce)';

let settingReduced = false;
const settingListeners = new Set<() => void>();

/** Record the Settings "reduce motion" switch and wake every subscriber. */
export function setReduceMotionSetting(on: boolean): void {
  if (settingReduced === on) return;
  settingReduced = on;
  for (const l of settingListeners) l();
}

function subscribe(onChange: () => void): () => void {
  const mql = window.matchMedia(QUERY);
  mql.addEventListener('change', onChange);
  settingListeners.add(onChange);
  return () => {
    mql.removeEventListener('change', onChange);
    settingListeners.delete(onChange);
  };
}

function reduced(): boolean {
  return settingReduced || window.matchMedia(QUERY).matches;
}

export function useReducedMotion(): boolean {
  return useSyncExternalStore(subscribe, reduced);
}

/**
 * Start-up (SPEC §5): exchange the launcher's one-time `#k=<nonce>` for the
 * session cookie, drop the fragment from the URL, read /api/v1/state, then
 * open the live link. An engine started with --dev-no-auth simply has no
 * fragment and no 401s.
 */
import { api, ApiError, setUnauthorizedHandler } from '../api/client';
import { release } from '../audio/player';
import { startLive, stopLive } from './live';
import { fetchState, useServer } from './server';
import { useSession } from './session';

/** While the engine is unreachable at start-up, bootstrap retries this often. */
export const BOOT_RETRY_MS = 4_000;
let bootRetry: number | undefined;

export function readNonce(hash: string = window.location.hash): string | null {
  const m = /^#(?:.*&)?k=([^&]+)/.exec(hash);
  if (!m?.[1]) return null;
  try {
    return decodeURIComponent(m[1]);
  } catch {
    return null;
  }
}

function dropFragment(): void {
  window.history.replaceState(window.history.state, '', `${window.location.pathname}${window.location.search}`);
}

/**
 * The launcher nonce, held from the moment it leaves the URL until the engine
 * has either accepted or refused it. A network failure (engine not up yet)
 * keeps it, so the automatic retry can still sign in within its TTL.
 */
let pendingNonce: string | null = null;

// A sign-in link opened in this same window (e.g. the tray's "Open VoxPop"
// while the no-session screen shows) only changes the hash.
window.addEventListener('hashchange', () => {
  if (!readNonce()) return;
  if (useSession.getState().status === 'ready') dropFragment(); // already signed in: just tidy the URL
  else void bootstrap();
});

setUnauthorizedHandler(() => {
  const session = useSession.getState();
  if (session.status !== 'ready') return;
  session.set('expired');
  stopLive();
  release();
});

export async function bootstrap(): Promise<void> {
  window.clearTimeout(bootRetry);
  const session = useSession.getState();
  session.set('booting');

  const fromUrl = readNonce();
  if (fromUrl) {
    pendingNonce = fromUrl;
    dropFragment();
  }
  let nonceProblem: string | null = null;
  if (pendingNonce) {
    try {
      await api.startSession(pendingNonce);
      pendingNonce = null;
    } catch (err) {
      // The engine answered (it refused the nonce): never resend it. Status 0
      // means it did not answer at all, so the retry below may use it again.
      if (!(err instanceof ApiError) || err.status !== 0) pendingNonce = null;
      // Keep going either way: a cookie from earlier may still be valid (a reload).
      nonceProblem = err instanceof Error ? err.message : String(err);
    }
  }

  try {
    useServer.getState().applyState(await fetchState());
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      session.set('no-session', nonceProblem ? `The sign-in link was not accepted: ${nonceProblem}` : null);
      return;
    }
    session.set('unreachable', err instanceof Error ? err.message : String(err));
    bootRetry = window.setTimeout(() => void bootstrap(), BOOT_RETRY_MS);
    return;
  }

  session.set('ready');
  startLive();
}

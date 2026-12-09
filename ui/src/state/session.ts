/**
 * Session lifecycle (SPEC §5, §17 auth screens):
 *  booting     -> exchanging the launcher nonce / reading /api/state
 *  ready       -> normal app
 *  no-session  -> never authenticated in this window ("open from the desktop icon")
 *  expired     -> a 401 after we were in ("session ended")
 *  unreachable -> the engine could not be reached at start-up
 */
import { create } from 'zustand';

export type SessionStatus = 'booting' | 'ready' | 'no-session' | 'expired' | 'unreachable';

interface SessionState {
  status: SessionStatus;
  /** Extra explanation for the auth/boot screens (e.g. why the nonce failed). */
  detail: string | null;
  set: (status: SessionStatus, detail?: string | null) => void;
}

export const useSession = create<SessionState>()((set) => ({
  status: 'booting',
  detail: null,
  set: (status, detail = null) => set({ status, detail }),
}));

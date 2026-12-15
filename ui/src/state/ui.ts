/**
 * Window-level UI state: the message log popover, the Settings drawer and
 * the "reduce motion" switch. The motion switch is mirrored onto
 * `<html data-motion="reduce">` for CSS and pushed to `lib/motion.ts` for
 * canvas animations (SPEC §18.2). There are no tabs: VoxPop's screens are
 * the shell's (SPEC §18.6).
 */
import { create } from 'zustand';
import { setReduceMotionSetting } from '../lib/motion';
import { DEFAULT_ROOM, hashForRoom, type RoomId } from '../shell/title';

interface UiState {
  /** The visible room (a hash route, SPEC 18.6.2). */
  room: RoomId;
  /** Switch room; `replaceState` keeps the history from piling up. */
  setRoom: (room: RoomId) => void;
  logOpen: boolean;
  settingsOpen: boolean;
  /** The Settings "reduce motion" switch (the OS preference is read separately). */
  reduceMotion: boolean;
  setLogOpen: (open: boolean) => void;
  setSettingsOpen: (open: boolean) => void;
  setReduceMotion: (on: boolean) => void;
}

/** Mirror the setting onto the document element and the motion hook. */
export function applyMotion(on: boolean): void {
  setReduceMotionSetting(on);
  const root = (globalThis as { document?: Document }).document?.documentElement;
  if (!root) return;
  if (on) root.setAttribute('data-motion', 'reduce');
  else root.removeAttribute('data-motion');
}

export const useUi = create<UiState>()((set, get) => ({
  room: DEFAULT_ROOM,
  setRoom: (room) => {
    const hash = hashForRoom(room);
    const w = (globalThis as { window?: Window }).window;
    if (w && w.location.hash !== hash) w.history.replaceState(w.history.state, '', `${w.location.pathname}${w.location.search}${hash}`);
    if (get().room !== room) set({ room });
  },
  logOpen: false,
  settingsOpen: false,
  reduceMotion: false,
  setLogOpen: (logOpen) => set({ logOpen }),
  setSettingsOpen: (settingsOpen) => set({ settingsOpen }),
  setReduceMotion: (reduceMotion) => {
    applyMotion(reduceMotion);
    set({ reduceMotion });
  },
}));

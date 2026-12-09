/**
 * Engine-owned state mirrored in the UI (SPEC §6.7): the `StateView` read at
 * start-up by GET /api/v1/state and re-sent in every `hello`, then kept live
 * by the `settings`, `gpu`, `work.summary` and `engine` events. The field
 * shapes belong to the screens that show them, so they are opaque `View`s here.
 */
import { create } from 'zustand';
import { API_BASE, isRecord, pick, request } from '../api/client';
import type { View } from '../api/types';

export interface ServerState {
  version: string | null;
  fake: boolean;
  /** "launcher" or "dev_no_auth" (SPEC §6.7). */
  auth: string | null;
  settings: View | null;
  work: View | null;
  gpu: View | null;
  engines: View[];
  applyState: (s: View) => void;
  setSettings: (s: View) => void;
  setWork: (w: View) => void;
  setGpu: (g: View) => void;
  upsertEngine: (e: View) => void;
}

const asView = (v: unknown): View | null => (isRecord(v) ? v : null);

export const useServer = create<ServerState>()((set) => ({
  version: null,
  fake: false,
  auth: null,
  settings: null,
  work: null,
  gpu: null,
  engines: [],
  applyState: (s) =>
    set({
      version: typeof s['version'] === 'string' ? s['version'] : null,
      fake: s['fake'] === true,
      auth: typeof s['auth'] === 'string' ? s['auth'] : null,
      settings: asView(s['settings']),
      work: asView(s['work']),
      gpu: asView(s['gpu']),
      engines: Array.isArray(s['engines']) ? s['engines'].filter(isRecord) : [],
    }),
  setSettings: (settings) => set({ settings }),
  setWork: (work) => set({ work }),
  setGpu: (gpu) => set({ gpu }),
  upsertEngine: (e) =>
    set((s) => {
      const key = e['key'] ?? e['id'];
      const i = s.engines.findIndex((x) => (x['key'] ?? x['id']) === key);
      if (i < 0) return { engines: [...s.engines, e] };
      return { engines: s.engines.map((x, j) => (j === i ? e : x)) };
    }),
}));

/** GET /api/v1/state. */
export async function fetchState(): Promise<View> {
  return pick<View>(await request('GET', `${API_BASE}/state`), 'state', 'state');
}

/** GET /api/v1/settings, adopted into the store. */
export async function loadSettings(): Promise<void> {
  useServer.getState().setSettings(pick<View>(await request('GET', `${API_BASE}/settings`), 'settings', 'settings'));
}

/** PATCH /api/v1/settings and adopt the engine's validated result (all or none, SPEC §6.7). */
export async function saveSettings(patch: Record<string, unknown>): Promise<void> {
  useServer.getState().setSettings(pick<View>(await request('PATCH', `${API_BASE}/settings`, patch), 'settings', 'settings'));
}

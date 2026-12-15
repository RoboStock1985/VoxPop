/**
 * Engine-owned state mirrored in the UI (SPEC §6.7): the `StateView` read at
 * start-up by GET /api/v1/state and re-sent in every `hello`, then kept live
 * by the `settings`, `gpu`, `work.summary` and `engine` events.
 */
import { create } from 'zustand';
import { api, isRecord } from '../api/client';
import type { ChipView } from '../lib/chip';
import type { EngineView, GpuStatus, Settings, StateView, View, WorkSummary } from '../api/types';

export interface ServerState {
  version: string | null;
  fake: boolean;
  /** "launcher" or "dev_no_auth" (SPEC §6.7). */
  auth: string | null;
  settings: Settings | null;
  work: WorkSummary | null;
  gpu: GpuStatus | null;
  /** The engine's status chip (SPEC 18.8); the UI adds connecting/offline itself. */
  chip: ChipView | null;
  engines: EngineView[];
  /** Tolerant: a field that is missing or malformed becomes null/empty. */
  applyState: (s: View | StateView) => void;
  setSettings: (s: Settings) => void;
  setWork: (w: WorkSummary) => void;
  setGpu: (g: GpuStatus) => void;
  setChip: (c: ChipView) => void;
  upsertEngine: (e: EngineView) => void;
}

function asView<T>(v: unknown): T | null {
  return isRecord(v) ? (v as unknown as T) : null;
}

export const useServer = create<ServerState>()((set) => ({
  version: null,
  fake: false,
  auth: null,
  settings: null,
  work: null,
  gpu: null,
  chip: null,
  engines: [],
  applyState: (s: View | StateView) => {
    const v = s as View;
    set({
      version: typeof v['version'] === 'string' ? v['version'] : null,
      fake: v['fake'] === true,
      auth: typeof v['auth'] === 'string' ? v['auth'] : null,
      settings: asView<Settings>(v['settings']),
      work: asView<WorkSummary>(v['work']),
      gpu: asView<GpuStatus>(v['gpu']),
      chip: asView<ChipView>(v['chip']),
      engines: Array.isArray(v['engines']) ? (v['engines'].filter(isRecord) as unknown as EngineView[]) : [],
    });
  },
  setSettings: (settings) => set({ settings }),
  setWork: (work) => set({ work }),
  setGpu: (gpu) => set({ gpu }),
  setChip: (chip) => set({ chip }),
  upsertEngine: (e) =>
    set((s) => {
      const i = s.engines.findIndex((x) => x.key === e.key);
      if (i < 0) return { engines: [...s.engines, e] };
      return { engines: s.engines.map((x, j) => (j === i ? e : x)) };
    }),
}));

/** GET /api/v1/state. */
export async function fetchState(): Promise<StateView> {
  return api.state();
}

/** GET /api/v1/settings, adopted into the store. */
export async function loadSettings(): Promise<void> {
  useServer.getState().setSettings(await api.settings());
}

/** PATCH /api/v1/settings and adopt the engine's validated result (all or none, SPEC §6.7). */
export async function saveSettings(patch: Record<string, unknown>): Promise<void> {
  useServer.getState().setSettings(await api.patchSettings(patch));
}

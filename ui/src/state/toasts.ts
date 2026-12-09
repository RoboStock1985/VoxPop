/**
 * Toasts (transient, bottom-right) plus a short log of everything shown, so a
 * message that faded out can still be read from the status bar (ground rule 5:
 * nothing fails silently).
 */
import { create } from 'zustand';
import { ApiError } from '../api/client';
import { setActionErrorReporter } from '../lib/useAction';

export type ToastLevel = 'info' | 'success' | 'warn' | 'error';

export interface ToastAction {
  label: string;
  run: () => void;
}

export interface Toast {
  id: number;
  level: ToastLevel;
  message: string;
  actions: ToastAction[];
  at: number;
}

interface ToastState {
  toasts: Toast[];
  log: Toast[];
  unseenErrors: number;
  push: (level: ToastLevel, message: string, actions?: ToastAction[]) => number;
  dismiss: (id: number) => void;
  markLogSeen: () => void;
}

const MAX_VISIBLE = 5;
const MAX_LOG = 100;
const TTL_MS: Record<ToastLevel, number> = { info: 5000, success: 5000, warn: 9000, error: 14000 };

let nextId = 1;

export const useToasts = create<ToastState>()((set, get) => ({
  toasts: [],
  log: [],
  unseenErrors: 0,
  push: (level, message, actions = []) => {
    const id = nextId++;
    const t: Toast = { id, level, message, actions, at: Date.now() };
    set((s) => ({
      toasts: [...s.toasts, t].slice(-MAX_VISIBLE),
      log: [t, ...s.log].slice(0, MAX_LOG),
      unseenErrors: s.unseenErrors + (level === 'error' ? 1 : 0),
    }));
    window.setTimeout(() => get().dismiss(id), TTL_MS[level]);
    return id;
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  markLogSeen: () => set({ unseenErrors: 0 }),
}));

export function toast(level: ToastLevel, message: string, actions?: ToastAction[]): number {
  return useToasts.getState().push(level, message, actions);
}

/**
 * Show a readable error for a failed action. 401s are not toasted: the
 * session screen takes over the whole window instead.
 */
export function reportError(err: unknown, context?: string): void {
  if (err instanceof ApiError && err.status === 401) return;
  const message =
    err instanceof Error ? err.message : typeof err === 'string' ? err : 'Something went wrong.';
  console.error(context ? `VoxPop: ${context}` : 'VoxPop:', err);
  toast('error', context ? `${context}: ${message}` : message);
}

// Route failures of `useAction` (lib/useAction.ts) into toasts.
setActionErrorReporter(reportError);

/**
 * The live link: one EventSource on GET /api/v1/events feeding every store,
 * with reconnects and the status LED (SPEC §7).
 *
 * - Network blips: the browser reconnects on its own (link `connecting`).
 * - The browser gives up (HTTP error): we probe an authenticated route; a
 *   401 ends the session (auth screen), anything else retries with backoff.
 * - No frame for STALE_MS (the engine sends `gpu` at least every ~10 s): the
 *   stream is treated as dead and reopened (the watchdog).
 * - Every `hello` after the first means events may have been missed; the
 *   `hello` carries the whole StateView, and screens that cache more
 *   register a resync listener with `onResync`.
 *
 * Screens subscribe to the events they own with `onLiveEvent`, so this file
 * does not import them.
 */
import { create } from 'zustand';
import { API_BASE, ApiError, openEventStream, request } from '../api/client';
import type { EventName, LiveEvent, NoticeEvent } from '../api/types';
import { useServer } from './server';
import { reportError, toast, type ToastLevel } from './toasts';

export type LinkStatus = 'connecting' | 'open' | 'down';

export const useLink = create<{ status: LinkStatus }>()(() => ({ status: 'connecting' }));

export const STALE_MS = 45_000;
const BACKOFF_MIN_MS = 1_000;
const BACKOFF_MAX_MS = 15_000;

let closeStream: (() => void) | null = null;
let retryTimer: number | undefined;
let watchdogTimer: number | undefined;
let backoffMs = BACKOFF_MIN_MS;
let lastFrameAt = 0;
let hellos = 0;
let running = false;
let badFrameReported = false;

type Listener = (event: LiveEvent) => void;
const listeners = new Map<EventName, Set<Listener>>();
const resyncListeners = new Set<() => void | Promise<unknown>>();

/** Run `fn` for every event named `name`; returns an unsubscribe function. */
export function onLiveEvent<K extends EventName>(name: K, fn: (event: Extract<LiveEvent, { type: K }>) => void): () => void {
  const set = listeners.get(name) ?? new Set<Listener>();
  listeners.set(name, set);
  set.add(fn as Listener);
  return () => set.delete(fn as Listener);
}

/** Run `fn` after every reconnect (a `hello` after the first). */
export function onResync(fn: () => void | Promise<unknown>): () => void {
  resyncListeners.add(fn);
  return () => resyncListeners.delete(fn);
}

function setLink(status: LinkStatus): void {
  if (useLink.getState().status !== status) useLink.setState({ status });
}

function closeCurrent(): void {
  closeStream?.();
  closeStream = null;
}

export function startLive(): void {
  running = true;
  hellos = 0;
  backoffMs = BACKOFF_MIN_MS;
  connect();
  window.clearInterval(watchdogTimer);
  watchdogTimer = window.setInterval(() => {
    if (running && closeStream && Date.now() - lastFrameAt > STALE_MS) {
      console.warn(`VoxPop: no events for ${STALE_MS / 1000} s, reopening the live link`);
      void recover();
    }
  }, 5_000);
}

export function stopLive(): void {
  running = false;
  window.clearTimeout(retryTimer);
  window.clearInterval(watchdogTimer);
  closeCurrent();
  setLink('down');
}

function connect(): void {
  closeCurrent();
  setLink('connecting');
  lastFrameAt = Date.now();
  closeStream = openEventStream({
    onEvent: (event) => {
      lastFrameAt = Date.now();
      try {
        handle(event);
      } catch (err) {
        reportError(err, `Could not apply a "${event.type}" update`);
      }
    },
    onError: (closed) => {
      if (!running) return;
      if (closed) void recover();
      else setLink('connecting');
    },
    onBadEvent: (name, detail) => {
      console.error(`VoxPop: bad "${name}" event (${detail})`);
      // One toast is enough to flag an engine/UI contract mismatch.
      if (!badFrameReported) {
        badFrameReported = true;
        toast('error', `The engine sent a "${name}" update the UI could not read (${detail}). See the console.`);
      }
    },
  });
}

async function recover(): Promise<void> {
  closeCurrent();
  setLink('down');
  window.clearTimeout(retryTimer);
  try {
    await request('GET', `${API_BASE}/state`);
  } catch (err) {
    // 401: the unauthorised handler has already ended the session.
    if (err instanceof ApiError && err.status === 401) return;
  }
  if (!running) return;
  retryTimer = window.setTimeout(connect, backoffMs);
  backoffMs = Math.min(backoffMs * 2, BACKOFF_MAX_MS);
}

/** After a reconnect: re-read what events would have told us. */
async function resync(): Promise<void> {
  const results = await Promise.allSettled([...resyncListeners].map((fn) => fn()));
  for (const r of results) if (r.status === 'rejected') reportError(r.reason, 'Could not refresh after reconnecting');
}

const NOTICE_LEVEL: Record<NoticeEvent['level'], ToastLevel> = { info: 'info', warn: 'warn', error: 'error' };

function handle(event: LiveEvent): void {
  switch (event.type) {
    case 'hello':
      useServer.getState().applyState(event.data.state);
      setLink('open');
      backoffMs = BACKOFF_MIN_MS;
      hellos += 1;
      if (hellos > 1) void resync();
      break;
    case 'settings':
      useServer.getState().setSettings(event.data.settings);
      break;
    case 'gpu':
      useServer.getState().setGpu(event.data.gpu);
      break;
    case 'work.summary':
      useServer.getState().setWork(event.data.work);
      break;
    case 'engine':
      useServer.getState().upsertEngine(event.data.engine);
      break;
    case 'notice':
      toast(NOTICE_LEVEL[event.data.level] ?? 'info', event.data.message);
      break;
    default:
      break;
  }
  const set = listeners.get(event.type);
  if (set) for (const fn of set) fn(event);
}

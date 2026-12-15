/**
 * The live link: one EventSource on GET /api/v1/events feeding every store,
 * with reconnects and the status LED (SPEC §7).
 *
 * - Network blips: the browser reconnects on its own (link `connecting`).
 * - The browser gives up (HTTP error): we probe an authenticated route; a
 *   401 ends the session (auth screen), anything else retries with backoff.
 * - No frame for STALE_MS (the engine sends `gpu` at least every ~10 s): the
 *   stream is treated as dead and reopened (the watchdog).
 * - Every `hello` after the first, and every `hello` with `resync`, means
 *   events may have been missed; the `hello` carries the whole StateView, and
 *   screens that cache more register a resync listener with `onResync`.
 * - Topics (SPEC §7.2): `setTopics` records the wanted set; it is sent on the
 *   URL of each new stream and re-sent with PUT after every `hello` whose
 *   topics differ (an automatic browser reconnect reopens the original URL).
 *
 * Screens subscribe to the events they own with `onLiveEvent`, so this file
 * does not import them.
 */
import { create } from 'zustand';
import { API_BASE, ApiError, api, openEventStream, request } from '../api/client';
import type { EventName, LiveEvent, NoticeEvent } from '../api/types';
import type { ChipView } from '../lib/chip';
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
let streamId: string | null = null;
let topics: string[] = ['booth'];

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

/** The topics the live link wants (SPEC §7.2): sent now if a stream is open, and after every reconnect. */
export function setTopics(next: string[]): void {
  const same = next.length === topics.length && next.every((t) => topics.includes(t));
  topics = [...next];
  if (!same) void syncTopics();
}

export function currentTopics(): readonly string[] {
  return topics;
}

async function syncTopics(): Promise<void> {
  const id = streamId;
  if (!id) return; // the next stream opens with them on its URL
  try {
    await api.setTopics(id, topics);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return;
    reportError(err, 'Could not update the live subscriptions');
  }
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
  streamId = null;
  window.clearTimeout(retryTimer);
  window.clearInterval(watchdogTimer);
  closeCurrent();
  setLink('down');
}

function connect(): void {
  closeCurrent();
  streamId = null;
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
  }, topics);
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

function sameTopics(other: string[]): boolean {
  return other.length === topics.length && topics.every((t) => other.includes(t));
}

function handle(event: LiveEvent): void {
  switch (event.type) {
    case 'hello':
      useServer.getState().applyState(event.data.state);
      setLink('open');
      backoffMs = BACKOFF_MIN_MS;
      hellos += 1;
      streamId = event.data.stream.id;
      // Topics first, so the re-reads below cannot miss a delta (SPEC §7.2, §7.6).
      {
        const needTopics = hellos > 1 || !sameTopics(event.data.stream.topics);
        const needResync = hellos > 1 || event.data.stream.resync !== null;
        if (needTopics || needResync) {
          void (async () => {
            if (needTopics) await syncTopics();
            if (needResync) await resync();
          })();
        }
      }
      break;
    case 'bye':
      // Shutdown began: the stream will close; the reconnect probe decides what the screen says.
      break;
    case 'settings':
      useServer.getState().setSettings(event.data.settings);
      break;
    case 'gpu':
      useServer.getState().setGpu(event.data.gpu);
      break;
    case 'chip':
      useServer.getState().setChip(event.data.chip as unknown as ChipView);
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

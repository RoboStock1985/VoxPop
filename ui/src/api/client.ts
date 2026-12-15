/**
 * The one typed client for the VoxPop engine (docs/SPEC.md §6, §7).
 *
 * Every HTTP call and the SSE decoding live here so that a contract mismatch
 * with the engine is fixed in exactly one place. Responses are trusted to
 * match ./types once their top-level shape has been checked: a missing
 * wrapper key (e.g. `{"job"}`) is reported as a readable error instead of
 * surfacing later as `undefined` somewhere in the UI.
 */
import type {
  EngineView,
  EventName,
  EventPayloads,
  GpuStatus,
  Health,
  IncidentView,
  LiveEvent,
  Page,
  PerformBody,
  SegmentView,
  Settings,
  StateView,
  TakeView,
  WorkItemView,
  WorkSummary,
} from './types';

/** An engine error (`{"error","message"}`) or a transport failure (status 0). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

let unauthorizedHandler: (() => void) | null = null;

/** Called on every 401 so the app can switch to the "session ended" screen. */
export function setUnauthorizedHandler(handler: () => void): void {
  unauthorizedHandler = handler;
}

const DEFAULT_TIMEOUT_MS = 30_000;
// Mastering and exports run ffmpeg over long audio: routes that do it pass this.
export const LONG_TIMEOUT_MS = 180_000;

const FALLBACK_MESSAGES: Record<number, string> = {
  400: 'The engine rejected the request.',
  401: 'Your session has ended. Reopen VoxPop from the desktop icon or tray.',
  403: 'The engine refused this request.',
  404: 'That item no longer exists.',
  409: 'That is not possible in its current state.',
  413: 'That request was too large for the engine.',
  415: 'The engine did not accept that content type.',
  500: 'The engine hit an internal error. Details are in the engine log.',
  503: 'The engine is not available (it may be starting or stopping).',
};

async function readErrorBody(res: Response): Promise<{ code: string | null; message: string | null }> {
  try {
    const body: unknown = await res.json();
    if (isRecord(body)) {
      return {
        code: typeof body['error'] === 'string' ? body['error'] : null,
        message: typeof body['message'] === 'string' ? body['message'] : null,
      };
    }
  } catch {
    // Not JSON (e.g. a proxy error page): fall back to the status text below.
  }
  return { code: null, message: null };
}

export async function request(method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE', path: string, body?: unknown, timeoutMs: number = DEFAULT_TIMEOUT_MS): Promise<unknown> {
  const init: RequestInit = {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    signal: AbortSignal.timeout(timeoutMs),
  };
  if (body !== undefined) {
    init.headers = { 'Content-Type': 'application/json' };
    init.body = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === 'TimeoutError') {
      throw new ApiError(0, 'timeout', `The engine did not answer within ${Math.round(timeoutMs / 1000)} s.`);
    }
    throw new ApiError(0, 'network', 'Cannot reach the VoxPop engine. Is it still running?');
  }
  if (!res.ok) {
    const { code, message } = await readErrorBody(res);
    if (res.status === 401) unauthorizedHandler?.();
    throw new ApiError(res.status, code ?? `http_${res.status}`, message ?? FALLBACK_MESSAGES[res.status] ?? `The engine answered HTTP ${res.status}.`);
  }
  if (res.status === 204) return null;
  const text = await res.text();
  if (text.trim() === '') return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new ApiError(res.status, 'bad_response', `Unreadable reply from the engine for ${method} ${path}.`);
  }
}

export function badShape(what: string, detail: string): ApiError {
  return new ApiError(0, 'bad_response', `Unexpected reply from the engine for ${what} (${detail}).`);
}

/** `payload[key]`, asserted present and (shallowly) of the expected kind. */
export function pick<T>(payload: unknown, key: string, what: string, kind: 'object' | 'array' | 'any' = 'object'): T {
  if (!isRecord(payload) || !(key in payload)) throw badShape(what, `missing "${key}"`);
  const value = payload[key];
  if (kind === 'object' && !isRecord(value)) throw badShape(what, `"${key}" is not an object`);
  if (kind === 'array' && !Array.isArray(value)) throw badShape(what, `"${key}" is not a list`);
  return value as T;
}

export function expectRecord<T>(payload: unknown, what: string, requiredKey: string): T {
  if (!isRecord(payload) || !(requiredKey in payload)) throw badShape(what, `missing "${requiredKey}"`);
  return payload as T;
}

/**
 * Several action routes have no documented reply body. When the engine does
 * return the updated object we use it; otherwise callers re-read through the
 * documented GET route, so the UI never depends on an unspecified shape.
 */
export function optionalRecord<T>(payload: unknown, key: string): T | null {
  return isRecord(payload) && isRecord(payload[key]) ? (payload[key] as T) : null;
}

export function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue;
    qs.set(key, String(value));
  }
  const s = qs.toString();
  return s ? `?${s}` : '';
}

export const enc = encodeURIComponent;

/** Every route except /api/health lives under this prefix (SPEC §1.6). */
export const API_BASE = '/api/v1';

// ---------------------------------------------------------------------------
// Routes shared by every screen. Screen units add their own routes to `api`
// (or beside it) as they land; each goes through `request` and the shape
// helpers above so a contract mismatch is fixed in one place.
// ---------------------------------------------------------------------------

/** A list route's `{"<key>": [...], "next_cursor", "total"}` as a Page. */
function toPage<T>(payload: unknown, key: string, what: string): Page<T> {
  const items = pick<T[]>(payload, key, what, 'array');
  const rec = payload as Record<string, unknown>;
  const cursor = rec['next_cursor'];
  const total = rec['total'];
  return { items, next_cursor: typeof cursor === 'string' ? cursor : null, total: typeof total === 'number' ? total : items.length };
}

export interface PageQuery {
  limit?: number;
  cursor?: string | null;
}

export const api = {
  /** GET /api/health: public and unversioned (SPEC §6.5). */
  async health(): Promise<Health> {
    return expectRecord<Health>(await request('GET', '/api/health'), 'health', 'ok');
  },
  /** POST /api/v1/session: trade the launch nonce for the session cookie (SPEC §6.5). */
  async startSession(nonce: string): Promise<void> {
    await request('POST', `${API_BASE}/session`, { nonce });
  },

  // --- state and settings (§6.7) ---
  async state(): Promise<StateView> {
    return pick<StateView>(await request('GET', `${API_BASE}/state`), 'state', 'state');
  },
  async settings(): Promise<Settings> {
    return pick<Settings>(await request('GET', `${API_BASE}/settings`), 'settings', 'settings');
  },
  /** All or none (SPEC §6.7); answers the validated settings. */
  async patchSettings(patch: Record<string, unknown>): Promise<Settings> {
    return pick<Settings>(await request('PATCH', `${API_BASE}/settings`, patch), 'settings', 'settings');
  },

  // --- engines (§6.8) ---
  async engines(): Promise<EngineView[]> {
    return pick<EngineView[]>(await request('GET', `${API_BASE}/engines`), 'engines', 'engines', 'array');
  },
  async engine(key: string): Promise<EngineView> {
    return pick<EngineView>(await request('GET', `${API_BASE}/engines/${enc(key)}`), 'engine', 'engine');
  },
  /** 202: the result arrives as an `engine` event. */
  async checkEngine(key: string): Promise<EngineView> {
    return pick<EngineView>(await request('POST', `${API_BASE}/engines/${enc(key)}/check`, {}), 'engine', 'engine check');
  },

  // --- the Booth (§6.9, §6.10) ---
  /** 202: the new line and its `generate` work item. */
  async perform(body: PerformBody): Promise<{ segment: SegmentView; work_item: WorkItemView }> {
    const payload = await request('POST', `${API_BASE}/booth/segments`, body);
    return { segment: pick<SegmentView>(payload, 'segment', 'perform'), work_item: pick<WorkItemView>(payload, 'work_item', 'perform') };
  },
  async boothSegments(q: PageQuery = {}): Promise<Page<SegmentView>> {
    return toPage<SegmentView>(await request('GET', `${API_BASE}/booth/segments${query({ ...q })}`), 'segments', 'booth lines');
  },
  async segment(id: string): Promise<SegmentView> {
    return pick<SegmentView>(await request('GET', `${API_BASE}/segments/${enc(id)}`), 'segment', 'segment');
  },
  async segmentTakes(id: string, q: PageQuery = {}): Promise<Page<TakeView>> {
    return toPage<TakeView>(await request('GET', `${API_BASE}/segments/${enc(id)}/takes${query({ ...q })}`), 'takes', 'takes');
  },
  async take(id: string): Promise<TakeView> {
    return pick<TakeView>(await request('GET', `${API_BASE}/takes/${enc(id)}`), 'take', 'take');
  },
  /** The URL the player streams (GET /api/v1/takes/{id}/audio, FLAC with Range). */
  takeAudioUrl(id: string): string {
    return `${API_BASE}/takes/${enc(id)}/audio`;
  },

  // --- the queue and work items (§6.9) ---
  async queue(): Promise<WorkSummary> {
    return pick<WorkSummary>(await request('GET', `${API_BASE}/queue`), 'work', 'queue');
  },
  async pauseQueue(): Promise<WorkSummary> {
    return pick<WorkSummary>(await request('POST', `${API_BASE}/queue/pause`, {}), 'work', 'queue pause');
  },
  async resumeQueue(): Promise<WorkSummary> {
    return pick<WorkSummary>(await request('POST', `${API_BASE}/queue/resume`, {}), 'work', 'queue resume');
  },
  async workItem(id: string): Promise<WorkItemView> {
    return pick<WorkItemView>(await request('GET', `${API_BASE}/work-items/${enc(id)}`), 'work_item', 'work item');
  },
  /** 202; 409 `conflict` when the item already finished. */
  async cancelWorkItem(id: string): Promise<WorkItemView> {
    return pick<WorkItemView>(await request('POST', `${API_BASE}/work-items/${enc(id)}/cancel`, {}), 'work_item', 'cancel');
  },

  // --- the GPU, hosts, the guard and incidents (§6.11) ---
  async gpu(): Promise<GpuStatus> {
    return pick<GpuStatus>(await request('GET', `${API_BASE}/gpu`), 'gpu', 'gpu');
  },
  async unloadGpu(): Promise<GpuStatus> {
    return pick<GpuStatus>(await request('POST', `${API_BASE}/gpu/unload`, {}), 'gpu', 'gpu unload');
  },
  async resumeGpuLane(): Promise<GpuStatus> {
    return pick<GpuStatus>(await request('POST', `${API_BASE}/gpu/lane/resume`, {}), 'gpu', 'lane resume');
  },
  async checkGuard(): Promise<GpuStatus> {
    return pick<GpuStatus>(await request('POST', `${API_BASE}/gpu/guard/check`, {}), 'gpu', 'guard check');
  },
  async decideGuard(app: string, decision: 'wait' | 'proceed_unproven'): Promise<GpuStatus> {
    return pick<GpuStatus>(await request('POST', `${API_BASE}/gpu/guard/decisions`, { app, decision }), 'gpu', 'guard decision');
  },
  async decideHost(hostKey: string, decision: 'keep_waiting' | 'stop'): Promise<GpuStatus> {
    return pick<GpuStatus>(await request('POST', `${API_BASE}/hosts/${enc(hostKey)}/decision`, { decision }), 'gpu', 'host decision');
  },
  async incidents(q: PageQuery & { state?: 'open' | 'closed' } = {}): Promise<Page<IncidentView>> {
    return toPage<IncidentView>(await request('GET', `${API_BASE}/incidents${query({ ...q })}`), 'incidents', 'incidents');
  },
  async incident(id: string): Promise<IncidentView> {
    return pick<IncidentView>(await request('GET', `${API_BASE}/incidents/${enc(id)}`), 'incident', 'incident');
  },
  async revealIncident(id: string): Promise<string> {
    const payload = await request('POST', `${API_BASE}/incidents/${enc(id)}/reveal`, {});
    return pick<string>(payload, 'path_win', 'reveal', 'any');
  },

  // --- live link (§7.2) ---
  /** Replace the stream's topics; answers the topics now in force. */
  async setTopics(streamId: string, topics: string[]): Promise<string[]> {
    const payload = await request('PUT', `${API_BASE}/events/streams/${enc(streamId)}/topics`, { topics });
    return pick<string[]>(pick<Record<string, unknown>>(payload, 'stream', 'topics'), 'topics', 'topics', 'array');
  },
};

// ---------------------------------------------------------------------------
// Server-Sent Events
// ---------------------------------------------------------------------------

const EVENT_NAMES: readonly EventName[] = ['hello', 'bye', 'settings', 'work.summary', 'gpu', 'chip', 'work_item', 'work_item.progress', 'segments.delta', 'take', 'engine', 'incident', 'notice'];

/** Minimal structural checks so a malformed frame is reported, not half-applied. */
function validEvent(name: EventName, data: unknown): boolean {
  if (!isRecord(data)) return false;
  switch (name) {
    case 'hello':
      return isRecord(data['stream']) && typeof data['stream']['id'] === 'string' && isRecord(data['state']);
    case 'bye':
      return typeof data['reason'] === 'string';
    case 'settings':
      return isRecord(data['settings']);
    case 'work.summary':
      return isRecord(data['work']);
    case 'gpu':
      return isRecord(data['gpu']);
    case 'chip':
      return isRecord(data['chip']);
    case 'work_item':
      return isRecord(data['work_item']) && typeof data['work_item']['id'] === 'string';
    case 'work_item.progress':
      return typeof data['id'] === 'string' && typeof data['state'] === 'string';
    case 'segments.delta':
      return typeof data['topic'] === 'string' && Array.isArray(data['changes']);
    case 'take':
      return isRecord(data['take']) && typeof data['take']['id'] === 'string';
    case 'engine':
      return isRecord(data['engine']);
    case 'incident':
      return isRecord(data['incident']);
    case 'notice':
      return typeof data['message'] === 'string' && typeof data['level'] === 'string';
  }
}

export interface EventStreamHandlers {
  onEvent(event: LiveEvent): void;
  /** `closed` = the browser gave up (HTTP error such as 401); else it is retrying. */
  onError(closed: boolean): void;
  onBadEvent(name: string, detail: string): void;
}

/** Opens GET /api/v1/events (with `?topics=` when given, SPEC §7.2); returns a function that closes the stream. */
export function openEventStream(handlers: EventStreamHandlers, topics: readonly string[] = []): () => void {
  const source = new EventSource(`${API_BASE}/events${topics.length ? `?topics=${topics.map(enc).join(',')}` : ''}`, { withCredentials: true });
  for (const name of EVENT_NAMES) {
    source.addEventListener(name, (ev: MessageEvent<string>) => {
      let data: unknown;
      try {
        data = JSON.parse(ev.data);
      } catch {
        handlers.onBadEvent(name, 'not valid JSON');
        return;
      }
      if (!validEvent(name, data)) {
        handlers.onBadEvent(name, 'unexpected shape');
        return;
      }
      // validEvent has checked the discriminating fields of this payload.
      handlers.onEvent({
        type: name,
        data: data as EventPayloads[typeof name],
      } as LiveEvent);
    });
  }
  source.onerror = () => handlers.onError(source.readyState === EventSource.CLOSED);
  return () => source.close();
}


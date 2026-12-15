import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { afterEach, describe, it } from 'node:test';
import { api, ApiError, enc, openEventStream, optionalRecord, pick, query, request, setUnauthorizedHandler } from '../src/api/client.ts';
import type { LiveEvent } from '../src/api/types.ts';

type FetchCall = { url: string; init: RequestInit };
const realFetch = globalThis.fetch;
let calls: FetchCall[] = [];

function stubFetch(respond: (url: string, init: RequestInit) => Response | Promise<Response>): void {
  calls = [];
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init: init ?? {} });
    return respond(url, init ?? {});
  }) as typeof fetch;
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

afterEach(() => {
  globalThis.fetch = realFetch;
  setUnauthorizedHandler(() => undefined);
});

describe('api client requests', () => {
  it('sends JSON bodies under /api/v1 and reads the unversioned health route', async () => {
    stubFetch(() => json(200, { ok: true }));
    await api.startSession('nonce-1');
    const call = calls[0];
    assert.ok(call);
    assert.equal(call.url, '/api/v1/session');
    assert.equal(call.init.method, 'POST');
    assert.deepEqual(JSON.parse(String(call.init.body)), { nonce: 'nonce-1' });
    stubFetch(() => json(200, { ok: true, app: 'voxpop', version: '0.0.1', state: 'ready', api: [], launch_token: null }));
    const health = await api.health();
    assert.equal(health.app, 'voxpop');
    assert.equal(calls[0]?.url, '/api/health');
  });

  it('turns engine errors into readable ApiErrors', async () => {
    stubFetch(() => json(409, { error: 'engine_unavailable', message: 'That engine is not installed.' }));
    await assert.rejects(request('POST', '/api/v1/x', {}), (err: unknown) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.status, 409);
      assert.equal(err.code, 'engine_unavailable');
      assert.equal(err.message, 'That engine is not installed.');
      return true;
    });
  });

  it('falls back to a plain message for non-JSON errors and reports network failures', async () => {
    stubFetch(() => new Response('<html>Bad gateway</html>', { status: 500 }));
    await assert.rejects(request('GET', '/api/v1/x'), /internal error/);
    stubFetch(() => Promise.reject(new TypeError('fetch failed')));
    await assert.rejects(
      request('GET', '/api/v1/x'),
      (err: unknown) => err instanceof ApiError && err.status === 0 && err.code === 'network' && /VoxPop/.test(err.message),
    );
  });

  it('calls the unauthorized handler on every 401', async () => {
    let hits = 0;
    setUnauthorizedHandler(() => {
      hits += 1;
    });
    stubFetch(() => json(401, { error: 'unauthorized' }));
    await assert.rejects(request('GET', '/api/v1/a'));
    await assert.rejects(request('GET', '/api/v1/b'));
    assert.equal(hits, 2);
  });

  it('rejects replies missing their documented keys instead of passing undefined on', async () => {
    stubFetch(() => json(200, { jobz: [] }));
    await assert.rejects(api.health(), (err: unknown) => err instanceof ApiError && err.code === 'bad_response');
    assert.throws(() => pick({ takes: 3 }, 'takes', 'takes', 'array'), /"takes" is not a list/);
    assert.throws(() => pick({}, 'take', 'take'), /missing "take"/);
    assert.equal(optionalRecord({ take: 1 }, 'take'), null);
  });

  it('builds query strings without empty filters', () => {
    assert.equal(query({ q: 'door', kind: 'sfx', favourite: true, min: undefined, empty: '', limit: 50, offset: 0 }), '?q=door&kind=sfx&favourite=true&limit=50&offset=0');
    assert.equal(query({}), '');
    assert.equal(enc('a b/c'), 'a%20b%2Fc');
  });

  it('treats an empty or 204 reply as null', async () => {
    stubFetch(() => new Response(null, { status: 204 }));
    assert.equal(await request('POST', '/api/v1/x'), null);
  });
});

/** Minimal EventSource stand-in: tests push named frames into it. */
class FakeEventSource {
  static last: FakeEventSource | null = null;
  static readonly CLOSED = 2;
  readyState = 1;
  onerror: (() => void) | null = null;
  readonly listeners = new Map<string, (ev: { data: string }) => void>();
  closed = false;
  readonly url: string;
  constructor(url: string) {
    this.url = url;
    FakeEventSource.last = this;
  }
  addEventListener(name: string, fn: (ev: { data: string }) => void): void {
    this.listeners.set(name, fn);
  }
  close(): void {
    this.closed = true;
  }
  emit(name: string, data: string): void {
    this.listeners.get(name)?.({ data });
  }
}

describe('event stream decoding', () => {
  it('delivers well-formed frames and reports malformed ones', () => {
    const g = globalThis as unknown as { EventSource?: unknown };
    g.EventSource = FakeEventSource;
    const events: LiveEvent[] = [];
    const bad: string[] = [];
    const errors: boolean[] = [];
    const close = openEventStream({
      onEvent: (e) => events.push(e),
      onBadEvent: (name, detail) => bad.push(`${name}: ${detail}`),
      onError: (closed) => errors.push(closed),
    });
    const es = FakeEventSource.last;
    assert.ok(es);
    assert.equal(es.url, '/api/v1/events');
    es.emit('work_item.progress', JSON.stringify({ id: 'wi_1', state: 'running', progress: 0.5, eta_s: 3, wait: null }));
    es.emit('work.summary', JSON.stringify({ work: { paused: false } }));
    es.emit('take', JSON.stringify({ take: { nope: true } }));
    es.emit('gpu', '{not json');
    es.readyState = FakeEventSource.CLOSED;
    es.onerror?.();
    assert.deepEqual(
      events.map((e) => e.type),
      ['work_item.progress', 'work.summary'],
    );
    assert.deepEqual(bad, ['take: unexpected shape', 'gpu: not valid JSON']);
    assert.deepEqual(errors, [true]);
    close();
    assert.equal(es.closed, true);
  });
});

// ---------------------------------------------------------------------------
// Every M0 route the UI uses: recorded-shape replies (SPEC §6), and a check
// that each call (method + path) exists in docs/api/openapi-v1.json.
// ---------------------------------------------------------------------------

const OPENAPI = JSON.parse(readFileSync(new URL('../../docs/api/openapi-v1.json', import.meta.url), 'utf8')) as { paths: Record<string, Record<string, unknown>> };

function inOpenapi(method: string, rawPath: string): boolean {
  const path = rawPath.split('?')[0]!;
  return Object.entries(OPENAPI.paths).some(([tpl, ops]) => {
    const re = new RegExp(`^${tpl.replace(/\{[^}]+\}/g, '[^/]+')}$`);
    return re.test(path) && method.toLowerCase() in ops;
  });
}

const SEG = { id: 's_0123456789abcdef', space: 'booth', text: 'Hello', state: 'queued', engine_key: 'chatterbox', model_key: 'chatterbox-en', voice: { preset: 'default' }, circled_take_id: null, take_count: 0, attempts: 0, nq_verdict: 'not_run', last_error: null, text_rev: 1, created_at: '2026-12-10T10:00:00Z', updated_at: '2026-12-10T10:00:00Z' };
const WI = { id: 'w_0123456789abcdef', kind: 'generate', lane: 'gpu', priority: 'interactive', state: 'queued', segment_id: SEG.id, take_id: null, progress: null, eta_s: null, wait: null, error: null };
const TAKE = { id: 't_0123456789abcdef', segment_id: SEG.id, nq: { verdict: 'not_run', check_state: 'queued' }, fake: true, created_at: '2026-12-10T10:00:05Z' };
const WORK = { paused: false, paused_reason: null, lanes: [], counts: { queued: 0, running: 0, waiting: 0, attention: 0 }, eta_s: null, updated_at: '2026-12-10T10:00:00Z' };
const GPU = { device: null, lane: { lane: 'gpu' }, hosts: [], tier: 'tier1' };
const ENGINE = { key: 'chatterbox', label: 'Chatterbox', installed: true, models: [], presets: [] };
const INCIDENT = { id: 'i_0123456789abcdef', state: 'open' };

describe('M0 routes the UI uses', () => {
  it('reads every documented reply and calls only routes that exist in the OpenAPI file', async () => {
    const replies: Record<string, unknown> = {
      'GET /api/v1/state': { state: { version: '0.1.0', settings: {}, work: WORK, gpu: GPU, engines: [ENGINE] } },
      'GET /api/v1/settings': { settings: { idle_unload_s: 600 } },
      'PATCH /api/v1/settings': { settings: { idle_unload_s: 900 } },
      'GET /api/v1/engines': { engines: [ENGINE] },
      'GET /api/v1/engines/chatterbox': { engine: ENGINE },
      'POST /api/v1/engines/chatterbox/check': { engine: ENGINE },
      'POST /api/v1/booth/segments': { segment: SEG, work_item: WI },
      'GET /api/v1/booth/segments': { segments: [SEG], next_cursor: 'c1', total: 3 },
      [`GET /api/v1/segments/${SEG.id}`]: { segment: SEG },
      [`GET /api/v1/segments/${SEG.id}/takes`]: { takes: [TAKE], next_cursor: null, total: 1 },
      [`GET /api/v1/takes/${TAKE.id}`]: { take: TAKE },
      'GET /api/v1/queue': { work: WORK },
      'POST /api/v1/queue/pause': { work: { ...WORK, paused: true } },
      'POST /api/v1/queue/resume': { work: WORK },
      [`GET /api/v1/work-items/${WI.id}`]: { work_item: WI },
      [`POST /api/v1/work-items/${WI.id}/cancel`]: { work_item: WI },
      'GET /api/v1/gpu': { gpu: GPU },
      'POST /api/v1/gpu/unload': { gpu: GPU },
      'POST /api/v1/gpu/lane/resume': { gpu: GPU },
      'POST /api/v1/gpu/guard/check': { gpu: GPU },
      'POST /api/v1/gpu/guard/decisions': { gpu: GPU },
      'POST /api/v1/hosts/chatterbox/decision': { gpu: GPU },
      'GET /api/v1/incidents': { incidents: [INCIDENT], next_cursor: null, total: 1 },
      [`GET /api/v1/incidents/${INCIDENT.id}`]: { incident: INCIDENT },
      [`POST /api/v1/incidents/${INCIDENT.id}/reveal`]: { ok: true, path_win: '\\\\wsl.localhost\\Ubuntu\\x' },
      'PUT /api/v1/events/streams/abc/topics': { stream: { id: 'abc', topics: ['booth'] } },
    };
    stubFetch((url, init) => {
      const key = `${init.method} ${url.split('?')[0]}`;
      const body = replies[key];
      return body === undefined ? json(404, { error: 'not_found', message: key }) : json(200, body);
    });

    assert.equal((await api.state()).engines[0]?.key, 'chatterbox');
    assert.equal((await api.settings()).idle_unload_s, 600);
    assert.equal((await api.patchSettings({ idle_unload_s: 900 })).idle_unload_s, 900);
    assert.equal((await api.engines()).length, 1);
    assert.equal((await api.engine('chatterbox')).label, 'Chatterbox');
    assert.equal((await api.checkEngine('chatterbox')).key, 'chatterbox');
    const performed = await api.perform({ text: 'Hello', engine_key: 'chatterbox', voice: { preset: 'default' } });
    assert.equal(performed.segment.id, SEG.id);
    assert.equal(performed.work_item.id, WI.id);
    const page = await api.boothSegments({ limit: 50, cursor: null });
    assert.deepEqual([page.items.length, page.next_cursor, page.total], [1, 'c1', 3]);
    assert.equal((await api.segment(SEG.id)).id, SEG.id);
    assert.equal((await api.segmentTakes(SEG.id, { limit: 10 })).items[0]?.id, TAKE.id);
    assert.equal((await api.take(TAKE.id)).id, TAKE.id);
    assert.equal(api.takeAudioUrl(TAKE.id), `/api/v1/takes/${TAKE.id}/audio`);
    assert.equal((await api.queue()).paused, false);
    assert.equal((await api.pauseQueue()).paused, true);
    assert.equal((await api.resumeQueue()).paused, false);
    assert.equal((await api.workItem(WI.id)).id, WI.id);
    assert.equal((await api.cancelWorkItem(WI.id)).id, WI.id);
    assert.equal((await api.gpu()).tier, 'tier1');
    await api.unloadGpu();
    await api.resumeGpuLane();
    await api.checkGuard();
    await api.decideGuard('chapterstream', 'wait');
    await api.decideHost('chatterbox', 'stop');
    assert.equal((await api.incidents({ state: 'open' })).items[0]?.id, INCIDENT.id);
    assert.equal((await api.incident(INCIDENT.id)).id, INCIDENT.id);
    assert.match(await api.revealIncident(INCIDENT.id), /wsl\.localhost/);
    assert.deepEqual(await api.setTopics('abc', ['booth']), ['booth']);

    assert.equal(calls.length, Object.keys(replies).length);
    for (const c of calls) {
      const path = c.url.split('?')[0]!;
      assert.ok(inOpenapi(String(c.init.method), path), `${c.init.method} ${path} is not in docs/api/openapi-v1.json`);
    }
    // Bodies and queries match the contract.
    const byKey = (m: string, p: string) => calls.find((c) => c.init.method === m && c.url.startsWith(p))!;
    assert.deepEqual(JSON.parse(String(byKey('POST', '/api/v1/gpu/guard/decisions').init.body)), { app: 'chapterstream', decision: 'wait' });
    assert.deepEqual(JSON.parse(String(byKey('PUT', '/api/v1/events/streams/abc/topics').init.body)), { topics: ['booth'] });
    assert.equal(byKey('GET', '/api/v1/booth/segments').url, '/api/v1/booth/segments?limit=50');
    assert.equal(byKey('GET', '/api/v1/incidents').url, '/api/v1/incidents?state=open');
  });

  it('turns an error body into an ApiError and reports a missing wrapper key', async () => {
    stubFetch(() => json(409, { error: 'engine_unavailable', message: 'Chatterbox is not installed.' }));
    await assert.rejects(api.perform({ text: 'x', engine_key: 'e', voice: { preset: 'p' } }), (e: unknown) => e instanceof ApiError && e.status === 409 && e.code === 'engine_unavailable');
    stubFetch(() => json(200, { segment: SEG }));
    await assert.rejects(api.perform({ text: 'x', engine_key: 'e', voice: { preset: 'p' } }), (e: unknown) => e instanceof ApiError && e.code === 'bad_response');
    stubFetch(() => json(200, { takes: 'nope' }));
    await assert.rejects(api.segmentTakes(SEG.id), (e: unknown) => e instanceof ApiError && e.code === 'bad_response');
  });

  it('puts the wanted topics on the stream URL', () => {
    const g = globalThis as unknown as { EventSource?: unknown };
    let url = '';
    g.EventSource = class {
      static readonly CLOSED = 2;
      constructor(u: string) {
        url = u;
      }
      addEventListener(): void {}
      close(): void {}
    };
    openEventStream({ onEvent() {}, onError() {}, onBadEvent() {} }, ['booth', 'segment:s_0123456789abcdef'])();
    assert.equal(url, '/api/v1/events?topics=booth,segment%3As_0123456789abcdef');
  });
});

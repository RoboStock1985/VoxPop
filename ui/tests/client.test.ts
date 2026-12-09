import assert from 'node:assert/strict';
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

import assert from 'node:assert/strict';
import { afterEach, describe, it, mock } from 'node:test';
import { ApiError } from '../src/api/client.ts';
import { useServer } from '../src/state/server.ts';
import { useSession } from '../src/state/session.ts';
import { reportError, toast, useToasts } from '../src/state/toasts.ts';
import { applyMotion, useUi } from '../src/state/ui.ts';
import { onLiveEvent, onResync, setTopics, startLive, stopLive, useLink } from '../src/state/live.ts';
import { initBooth, liveMark, loadBooth, performLine, useBooth } from '../src/state/booth.ts';
import type { SegmentView, TakeView, WorkItemView } from '../src/api/types.ts';

afterEach(() => {
  mock.timers.reset();
  useToasts.setState({ toasts: [], log: [], unseenErrors: 0 });
});

describe('toast store', () => {
  it('keeps at most 5 visible, logs newest first and counts unseen errors', () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    for (let i = 0; i < 7; i++) toast(i === 6 ? 'error' : 'info', `m${i}`);
    const s = useToasts.getState();
    assert.deepEqual(s.toasts.map((t) => t.message), ['m2', 'm3', 'm4', 'm5', 'm6']);
    assert.equal(s.log[0]?.message, 'm6');
    assert.equal(s.unseenErrors, 1);
    s.markLogSeen();
    assert.equal(useToasts.getState().unseenErrors, 0);
  });

  it('expires toasts by level but keeps them in the log', () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    toast('info', 'quick');
    toast('error', 'slow');
    mock.timers.tick(5_000);
    assert.deepEqual(useToasts.getState().toasts.map((t) => t.message), ['slow']);
    mock.timers.tick(9_000);
    assert.equal(useToasts.getState().toasts.length, 0);
    assert.equal(useToasts.getState().log.length, 2);
  });

  it('reports errors readably but stays silent on 401', () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    mock.method(console, 'error', () => {});
    reportError(new ApiError(401, 'unauthorized', 'no'), 'Ctx');
    assert.equal(useToasts.getState().toasts.length, 0);
    reportError(new Error('boom'), 'Ctx');
    assert.equal(useToasts.getState().toasts[0]?.message, 'Ctx: boom');
    reportError(42);
    assert.equal(useToasts.getState().toasts[1]?.message, 'Something went wrong.');
  });
});

describe('session store', () => {
  it('starts booting and carries a detail', () => {
    assert.equal(useSession.getState().status, 'booting');
    useSession.getState().set('no-session', 'why');
    assert.equal(useSession.getState().detail, 'why');
    useSession.getState().set('ready');
    assert.equal(useSession.getState().detail, null);
  });
});

describe('server store', () => {
  it('adopts a StateView and upserts engines by key', () => {
    useServer.getState().applyState({ version: '0.1.0', fake: true, auth: 'dev_no_auth', settings: { a: 1 }, gpu: { g: 1 }, engines: [{ key: 'x', v: 1 }] });
    assert.equal(useServer.getState().fake, true);
    assert.equal(useServer.getState().work, null);
    useServer.getState().upsertEngine({ key: 'x', v: 2 } as never);
    useServer.getState().upsertEngine({ key: 'y', v: 1 } as never);
    assert.deepEqual(useServer.getState().engines.map((e) => e['v' as keyof typeof e]), [2, 1]);
  });
});

describe('ui store', () => {
  it('mirrors reduce motion onto the document element when there is one', () => {
    const attrs = new Map<string, string>();
    const g = globalThis as unknown as { document?: unknown };
    g.document = { documentElement: { setAttribute: (k: string, v: string) => attrs.set(k, v), removeAttribute: (k: string) => attrs.delete(k) } };
    try {
      useUi.getState().setReduceMotion(true);
      assert.equal(attrs.get('data-motion'), 'reduce');
      applyMotion(false);
      assert.equal(attrs.has('data-motion'), false);
    } finally {
      delete g.document;
    }
  });
});

describe('live link', () => {
  it('starts connecting and registers listeners that can be removed', () => {
    assert.equal(useLink.getState().status, 'connecting');
    const off = onLiveEvent('gpu', () => {});
    const offResync = onResync(() => {});
    off();
    offResync();
  });
});

// ---------------------------------------------------------------------------
// Booth store and the live link, driven by recorded-shape frames and replies.
// ---------------------------------------------------------------------------

class FakeES {
  static all: FakeES[] = [];
  static readonly CLOSED = 2;
  readyState = 1;
  onerror: (() => void) | null = null;
  closed = false;
  readonly handlers = new Map<string, (ev: { data: string }) => void>();
  readonly url: string;
  constructor(url: string) {
    this.url = url;
    FakeES.all.push(this);
  }
  addEventListener(n: string, f: (ev: { data: string }) => void): void {
    this.handlers.set(n, f);
  }
  close(): void {
    this.closed = true;
  }
  emit(n: string, data: unknown): void {
    this.handlers.get(n)?.({ data: JSON.stringify(data) });
  }
}

const seg = (over: Partial<SegmentView> = {}): SegmentView =>
  ({ id: 's_1', space: 'booth', text: 'Hi', state: 'queued', engine_key: 'e', model_key: null, voice: { preset: 'default' }, circled_take_id: null, take_count: 0, attempts: 0, nq_verdict: 'not_run', last_error: null, text_rev: 1, created_at: '2026-12-10T10:00:00Z', updated_at: '2026-12-10T10:00:00Z', ...over }) as SegmentView;
const wi = (over: Partial<WorkItemView> = {}): WorkItemView =>
  ({ id: 'w_1', kind: 'generate', state: 'queued', segment_id: 's_1', progress: null, eta_s: null, wait: null, finished_at: null, ...over }) as WorkItemView;
const take = (over: Partial<TakeView> = {}): TakeView =>
  ({ id: 't_1', segment_id: 's_1', created_at: '2026-12-10T10:00:05Z', nq: { verdict: 'not_run' }, ...over }) as TakeView;
const delta = (over: Record<string, unknown> = {}) => ({ id: 's_1', state: 'done', circled_take_id: null, nq_verdict: 'not_run', attempts: 1, take_count: 1, last_error: null, text_rev: 1, updated_at: '2026-12-10T10:00:09Z', ...over });

const realFetch = globalThis.fetch;
const reset = () => useBooth.setState({ byId: {}, order: [], takes: {}, workItems: {}, loaded: false, loadError: null, nextCursor: null, total: 0 });

describe('booth store', () => {
  afterEach(() => {
    globalThis.fetch = realFetch;
    reset();
  });

  it('keeps an event that overtook the POST reply (liveMark guard)', () => {
    const mark = liveMark();
    useBooth.getState().fromReply(seg({ state: 'queued' }), wi(), mark - 0); // the line is not known yet: reply adds it
    const mark2 = liveMark();
    useBooth.getState().applyDelta(delta()); // event after the request was sent
    useBooth.getState().upsertWorkItem(wi({ state: 'done', finished_at: '2026-12-10T10:00:09Z' }));
    useBooth.getState().fromReply(seg({ state: 'queued' }), wi({ state: 'queued' }), mark2); // stale reply
    assert.equal(useBooth.getState().byId['s_1']?.state, 'done');
    assert.equal(useBooth.getState().workItems['w_1']?.state, 'done');
    // A reply taken after the event applies.
    useBooth.getState().fromReply(seg({ state: 'queued', text: 'Edited' }), null, liveMark());
    assert.equal(useBooth.getState().byId['s_1']?.text, 'Edited');
  });

  it('ignores deltas older than what it holds and reports unknown lines', () => {
    useBooth.getState().fromReply(seg({ updated_at: '2026-12-10T10:00:20Z', state: 'done' }), null, liveMark());
    assert.equal(useBooth.getState().applyDelta(delta({ state: 'queued' })), true);
    assert.equal(useBooth.getState().byId['s_1']?.state, 'done');
    assert.equal(useBooth.getState().applyDelta(delta({ id: 's_other' })), false);
  });

  it('upserts takes newest first and applies progress only to running items', () => {
    const b = useBooth.getState();
    b.upsertTake(take({ id: 't_1' }));
    b.upsertTake(take({ id: 't_2', created_at: '2026-12-10T10:01:00Z' }));
    b.upsertTake(take({ id: 't_1', nq: { verdict: 'pass' } as TakeView['nq'] }));
    assert.deepEqual(useBooth.getState().takes['s_1']?.map((t) => t.id), ['t_2', 't_1']);
    assert.equal(useBooth.getState().takes['s_1']?.[1]?.nq.verdict, 'pass');
    b.applyProgress({ id: 'w_1', state: 'running', progress: 0.5, eta_s: 1, wait: null }); // unknown item: ignored
    assert.equal(useBooth.getState().workItems['w_1'], undefined);
    b.upsertWorkItem(wi());
    b.applyProgress({ id: 'w_1', state: 'running', progress: 0.5, eta_s: 1, wait: null });
    assert.equal(useBooth.getState().workItems['w_1']?.progress, 0.5);
    b.upsertWorkItem(wi({ state: 'done', finished_at: 'x' }));
    b.applyProgress({ id: 'w_1', state: 'running', progress: 0.9, eta_s: 1, wait: null });
    assert.equal(useBooth.getState().workItems['w_1']?.state, 'done');
  });

  it('loads the newest page newest first and performs a line through the guard', async () => {
    const older = seg({ id: 's_0', created_at: '2026-12-10T09:00:00Z' });
    globalThis.fetch = (async (url: unknown, init?: RequestInit) => {
      const u = String(url);
      const ok = (b: unknown) => new Response(JSON.stringify(b), { status: 200 });
      if (u.startsWith('/api/v1/booth/segments') && init?.method === 'POST') return ok({ segment: seg(), work_item: wi() });
      if (u.startsWith('/api/v1/booth/segments')) return ok({ segments: [older], next_cursor: null, total: 1 });
      return new Response('{}', { status: 404 });
    }) as typeof fetch;
    await loadBooth();
    assert.deepEqual(useBooth.getState().order, ['s_0']);
    assert.equal(useBooth.getState().loaded, true);
    await performLine({ text: 'Hi', engine_key: 'e', voice: { preset: 'default' } });
    assert.deepEqual(useBooth.getState().order, ['s_1', 's_0']);
    assert.equal(useBooth.getState().workItems['w_1']?.state, 'queued');
  });

  it('records a load failure for the retry card', async () => {
    globalThis.fetch = (async () => new Response(JSON.stringify({ error: 'x', message: 'down' }), { status: 503 })) as typeof fetch;
    await assert.rejects(loadBooth());
    assert.equal(useBooth.getState().loadError, 'down');
  });
});

describe('live link and booth events', () => {
  afterEach(() => {
    stopLive();
    globalThis.fetch = realFetch;
    reset();
    delete (globalThis as { EventSource?: unknown }).EventSource;
    FakeES.all = [];
  });

  const hello = (id: string, topics: string[], resync: string | null = null) => ({ stream: { id, topics, resync }, state: { version: '0.1.0', fake: true, auth: 'dev_no_auth', settings: {}, engines: [] } });

  it('opens with topics, re-sends them after a later hello, and resyncs once', async () => {
    (globalThis as { EventSource?: unknown }).EventSource = FakeES;
    const puts: string[] = [];
    globalThis.fetch = (async (url: unknown, init?: RequestInit) => {
      puts.push(`${init?.method} ${String(url)} ${String(init?.body ?? '')}`);
      return new Response(JSON.stringify({ stream: { id: 'x', topics: ['booth'] }, segments: [], total: 0, next_cursor: null }), { status: 200 });
    }) as typeof fetch;
    setTopics(['booth']);
    const off = initBooth();
    assert.equal(initBooth(), off, 'idempotent');
    let resyncs = 0;
    const offResync = onResync(() => {
      resyncs += 1;
    });
    startLive();
    const es = FakeES.all[0]!;
    assert.equal(es.url, '/api/v1/events?topics=booth');
    es.emit('hello', hello('a', ['booth']));
    await new Promise((r) => setImmediate(r));
    assert.equal(useLink.getState().status, 'open');
    assert.equal(puts.length, 0, 'first hello with matching topics needs no PUT');
    assert.equal(resyncs, 0);
    es.emit('hello', hello('b', ['booth']));
    await new Promise((r) => setTimeout(r, 10));
    assert.equal(puts[0], 'PUT /api/v1/events/streams/b/topics {"topics":["booth"]}');
    assert.equal(resyncs, 1);
    es.emit('hello', hello('b', ['booth'], 'overflow'));
    await new Promise((r) => setTimeout(r, 10));
    assert.equal(resyncs, 2);
    offResync();
    off();
  });

  it('applies segment, take and work item frames to the booth store; unknown event types are ignored', () => {
    (globalThis as { EventSource?: unknown }).EventSource = FakeES;
    const off = initBooth();
    startLive();
    const es = FakeES.all[0]!;
    useBooth.getState().fromReply(seg(), null, liveMark());
    es.emit('segments.delta', { topic: 'booth', changes: [delta({ nq_verdict: 'pass' })] });
    es.emit('take', { take: take() });
    es.emit('work_item', { work_item: wi() });
    es.emit('work_item.progress', { id: 'w_1', state: 'running', progress: 0.25, eta_s: 2, wait: null });
    assert.equal(useBooth.getState().byId['s_1']?.nq_verdict, 'pass');
    assert.equal(useBooth.getState().takes['s_1']?.length, 1);
    assert.equal(useBooth.getState().workItems['w_1']?.progress, 0.25);
    assert.equal(es.handlers.has('future.event'), false);
    off();
  });

  it('reopens the stream when no frame arrives for 45 s (watchdog)', async () => {
    (globalThis as { EventSource?: unknown }).EventSource = FakeES;
    globalThis.fetch = (async () => new Response(JSON.stringify({ state: {} }), { status: 200 })) as typeof fetch;
    mock.timers.enable({ apis: ['setInterval', 'setTimeout', 'Date'] });
    startLive();
    const first = FakeES.all[0]!;
    mock.timers.tick(50_000);
    assert.equal(first.closed, true);
    await new Promise((r) => setImmediate(r)); // the state probe settles
    mock.timers.tick(2_000);
    assert.ok(FakeES.all.length >= 2, 'a new stream was opened');
  });
});

import assert from 'node:assert/strict';
import { afterEach, describe, it, mock } from 'node:test';
import { ApiError } from '../src/api/client.ts';
import { useServer } from '../src/state/server.ts';
import { useSession } from '../src/state/session.ts';
import { reportError, toast, useToasts } from '../src/state/toasts.ts';
import { applyMotion, useUi } from '../src/state/ui.ts';
import { onLiveEvent, onResync, useLink } from '../src/state/live.ts';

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
    useServer.getState().upsertEngine({ key: 'x', v: 2 });
    useServer.getState().upsertEngine({ key: 'y', v: 1 });
    assert.deepEqual(useServer.getState().engines.map((e) => e['v']), [2, 1]);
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

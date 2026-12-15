/**
 * The auth path of SPEC §5, end to end: an engine started the way the launcher starts it
 * (--launcher-stdin, the secret as the first stdin line), a one-time nonce registered through
 * POST /api/admin/nonce, and Chrome opening /#k=<nonce>. Also the refusals: no session, a used
 * nonce, foreign Host and Origin headers, launcher-only admin routes. The engine is stopped by
 * closing its stdin, the launcher's lifeline.
 *
 *   npm run build && npm run e2e
 */
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { after, before, describe, it } from 'node:test';
import type { Browser } from 'playwright-core';
import { ApiFailure, Engine, e2ePort, launchChrome, openPage, rawRequest, until, untrackedInRepo } from './harness.ts';

const PORT = e2ePort('VOXPOP_E2E_AUTH_PORT');

let engine: Engine;
let browser: Browser;

interface AdminStatus {
  ui_clients: number;
  busy: boolean;
  close_behaviour: string;
  work: { paused: boolean; paused_reason: string | null; left: number };
  gpu: { lane_state: string };
  drain: { leased_sections: number };
}

async function adminStatus(): Promise<AdminStatus> {
  return (await engine.api<{ status: AdminStatus }>('GET', '/api/v1/admin/status')).status;
}

async function newNonce(): Promise<string> {
  const nonce = randomBytes(16).toString('hex');
  const reg = await engine.api<{ ok: boolean }>('POST', '/api/v1/admin/nonces', { nonce });
  assert.equal(reg.ok, true);
  return nonce;
}

describe('auth: launcher secret, nonce -> cookie, Host/Origin checks', () => {
  before(async () => {
    engine = await Engine.start({ port: PORT, auth: 'launcher' });
    browser = await launchChrome();
  });

  after(async () => {
    await browser?.close().catch((err: unknown) => console.warn(`[e2e] closing Chrome: ${String(err)}`));
    if (engine) {
      const stopped = await engine.stop('stdin');
      assert.deepEqual(stopped.leftovers, [], 'no engine or GPU worker process may outlive the engine');
      assert.ok(stopped.graceful, `stdin EOF must shut the engine down cleanly (exit ${engine.exitCode})`);
      assert.equal(engine.exitReason, 'stdin_eof');
    }
  });

  it('only /api/health and /api/session are public; /api/admin needs the launcher secret', async () => {
    const health = await rawRequest(PORT, 'GET', '/api/health', { host: `127.0.0.1:${PORT}` });
    assert.equal(health.status, 200);
    assert.equal((JSON.parse(health.body) as { app: string }).app, 'voxpop');

    const state = await rawRequest(PORT, 'GET', '/api/v1/state', { host: `127.0.0.1:${PORT}` });
    assert.equal(state.status, 401);
    assert.equal((JSON.parse(state.body) as { error: string }).error, 'unauthorized');

    const anon = await rawRequest(PORT, 'POST', '/api/v1/admin/nonces', { host: `127.0.0.1:${PORT}`, 'content-type': 'application/json' }, '{"nonce":"abcdefabcdefabcdef"}');
    assert.equal(anon.status, 401, 'registering a nonce needs the launcher secret');
    const wrong = await rawRequest(PORT, 'GET', '/api/v1/admin/status', { host: `127.0.0.1:${PORT}`, 'x-vp-launcher': 'not-the-secret' });
    assert.equal(wrong.status, 401);

    // The fields the launcher parses (SPEC §10, launcher notes).
    const status = await adminStatus();
    assert.equal(typeof status.ui_clients, 'number');
    assert.equal(typeof status.busy, 'boolean');
    assert.ok(['keep_running', 'pause_quit', 'ask'].includes(status.close_behaviour));
    assert.equal(typeof status.work.left, 'number');
    assert.equal(typeof status.work.paused, 'boolean');
    assert.equal(typeof status.drain.leased_sections, 'number');
    assert.deepEqual(await engine.api('POST', '/api/v1/admin/host', { win_free_ram_mb: 40_000, win_total_ram_mb: 65_000 }), { ok: true });
    await assert.rejects(engine.api('POST', '/api/v1/admin/nonces', { nonce: 'short' }), (err: unknown) => err instanceof ApiFailure && err.status === 400);
  });

  it('a nonce link signs Chrome in, drops the fragment and the cookie survives a reload', async () => {
    const nonce = await newNonce();
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    try {
      const { page, problems } = await openPage(context, `${engine.url}/#k=${nonce}`);
      await page.getByRole('tablist', { name: 'Rooms' }).waitFor();
      assert.ok(!page.url().includes('k='), `the nonce left the URL: ${page.url()}`);
      assert.ok(!(await page.evaluate(() => window.location.hash)).includes('k='));
      const cookie = (await context.cookies()).find((c) => c.name === 'vp_session');
      assert.ok(cookie, 'the engine set the session cookie');
      assert.equal(cookie.httpOnly, true);
      assert.equal(cookie.sameSite, 'Strict');
      assert.equal(cookie.path, '/');
      assert.equal(await page.evaluate(() => document.cookie), '', 'HttpOnly: page scripts cannot read it');

      // The SSE stream counts as a UI client (the launcher's window-closed detection).
      await until('one UI client', async () => (await adminStatus()).ui_clients === 1);

      await page.reload();
      await page.getByRole('tablist', { name: 'Rooms' }).waitFor();
      assert.equal(await page.getByRole('heading', { name: 'Open VoxPop from its desktop icon' }).count(), 0);
      // Cookies authenticate fetch, <audio> and EventSource alike: the live stream reconnects.
      await until('one UI client again after the reload', async () => (await adminStatus()).ui_clients === 1);
      assert.deepEqual(problems.filter((p) => p.startsWith('uncaught:')), []);

      // The nonce was single use: a second window with the same link is refused.
      const other = await browser.newContext();
      try {
        const second = await openPage(other, `${engine.url}/#k=${nonce}`);
        await second.page.getByRole('heading', { name: 'Open VoxPop from its desktop icon' }).waitFor();
        await second.page.getByText(/sign-in link was not accepted/i).waitFor();
        assert.equal(await second.page.getByRole('tablist', { name: 'Rooms' }).count(), 0);
      } finally {
        await other.close();
      }
    } finally {
      await context.close();
    }
    await until('no UI clients once the window closed', async () => (await adminStatus()).ui_clients === 0, 15_000);
  });

  it('a fresh profile without a nonce shows the sign-in screen', async () => {
    const context = await browser.newContext();
    try {
      const { page } = await openPage(context, `${engine.url}/`);
      await page.getByRole('heading', { name: 'Open VoxPop from its desktop icon' }).waitFor();
      assert.equal(await page.getByRole('tablist', { name: 'Rooms' }).count(), 0);
      assert.equal((await context.cookies()).length, 0);
    } finally {
      await context.close();
    }
  });

  it('Host and Origin must be this engine on 127.0.0.1 or localhost; no CORS headers', async () => {
    const get = (headers: Record<string, string>) => rawRequest(PORT, 'GET', '/api/v1/admin/status', { 'x-vp-launcher': engine.secret ?? '', ...headers });
    const good = [`127.0.0.1:${PORT}`, `localhost:${PORT}`];
    for (const host of good) assert.equal((await get({ host })).status, 200, host);
    for (const host of ['evil.example', `evil.example:${PORT}`, `127.0.0.1:${PORT + 1}`, `192.168.1.10:${PORT}`]) {
      const res = await get({ host });
      assert.equal(res.status, 403, `Host ${host}`);
      assert.equal((JSON.parse(res.body) as { error: string }).error, 'forbidden');
    }
    for (const origin of [`http://127.0.0.1:${PORT}`, `http://localhost:${PORT}`]) {
      assert.equal((await get({ host: `127.0.0.1:${PORT}`, origin })).status, 200, origin);
    }
    for (const origin of ['http://evil.example', `https://127.0.0.1:${PORT}`, `http://127.0.0.1:${PORT + 1}`, 'null']) {
      assert.equal((await get({ host: `127.0.0.1:${PORT}`, origin })).status, 403, `Origin ${origin}`);
    }
    // Even the public health route refuses a foreign Host (DNS rebinding).
    assert.equal((await rawRequest(PORT, 'GET', '/api/health', { host: 'evil.example' })).status, 403);
    const res = await get({ host: `127.0.0.1:${PORT}`, origin: `http://localhost:${PORT}` });
    assert.equal(res.headers['access-control-allow-origin'], undefined, 'no CORS headers');
  });
});

describe('auth: --dev-no-auth keeps the Host and Origin checks', () => {
  let dev: Engine;
  let before_: string[];

  before(async () => {
    before_ = await untrackedInRepo();
    dev = await Engine.start({ port: PORT, auth: 'dev' });
  });

  after(async () => {
    if (!dev) return;
    const stopped = await dev.stop('admin');
    assert.deepEqual(stopped.leftovers, []);
    assert.ok(stopped.graceful);
    assert.deepEqual(await untrackedInRepo(), before_, 'nothing was written into the repo (SPEC §2.6)');
  });

  it('answers without a session, but still refuses a foreign Host or Origin', async () => {
    const own = { host: `127.0.0.1:${PORT}` };
    assert.equal((await rawRequest(PORT, 'GET', '/api/v1/state', own)).status, 200);
    assert.equal((await rawRequest(PORT, 'GET', '/api/v1/state', { host: 'evil.example' })).status, 403);
    assert.equal((await rawRequest(PORT, 'GET', '/api/v1/state', { ...own, origin: 'http://evil.example' })).status, 403);
    assert.equal((await rawRequest(PORT, 'GET', '/api/health', { host: 'evil.example' })).status, 403);
  });
});

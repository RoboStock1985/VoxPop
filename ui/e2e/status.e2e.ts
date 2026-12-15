/**
 * The status chip against another app on the GPU lease (SPEC §9.9.2, §18.8, §7.8 test 10):
 * `tests/helpers/lease_holder.py` plays `otherapp` on the engine's test lease while a line waits.
 * The chip names the holder and its pid, the popover says the same, and the chip clears when the
 * holder lets go and the line is made. Fake workers only; the lease is the test lease.
 *
 *   npm run build && npm run e2e
 */
import assert from 'node:assert/strict';
import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { createInterface } from 'node:readline';
import { after, before, describe, it } from 'node:test';
import type { Browser, BrowserContext, Page } from 'playwright-core';
import { DISTRO, Engine, REPO_WSL, e2ePort, launchChrome, openPage, runWsl, until, untrackedInRepo } from './harness.ts';

const LINE = 'The clocks were striking thirteen.';
const HOLD_S = 12;

let engine: Engine;
let browser: Browser;
let context: BrowserContext;
let page: Page;
let problems: string[] = [];
let holder: ChildProcessWithoutNullStreams | null = null;
let untrackedBefore: string[] = [];

interface HolderEvent {
  ev: string;
  pid: number;
}

/** Starts lease_holder on the engine's test lease; resolves with its `held` line once it holds. */
function startHolder(): Promise<HolderEvent> {
  const lease = `${engine.homeWsl.replace(/\/home$/, '')}/lease`;
  const args = ['-d', DISTRO, '--exec', '/bin/bash', `${REPO_WSL}/engine/py.sh`, '-m', 'tests.helpers.lease_holder',
    '--lease-dir', lease, '--home', engine.homeWsl, '--hold-s', String(HOLD_S), '--gap-s', '0.2', '--times', '1'];
  const child = spawn('wsl.exe', args, { windowsHide: true });
  holder = child;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('lease_holder did not take the lease in 30 s')), 30_000);
    createInterface({ input: child.stdout }).on('line', (line) => {
      const event = JSON.parse(line) as HolderEvent;
      if (event.ev === 'held') {
        clearTimeout(timer);
        resolve(event);
      }
    });
    child.on('error', reject);
    child.on('exit', (code) => {
      clearTimeout(timer);
      reject(new Error(`lease_holder exited (${code}) before it held the lease`));
    });
  });
}

describe('status chip: another app holds the GPU lease', () => {
  before(async () => {
    untrackedBefore = await untrackedInRepo();
    engine = await Engine.start({ port: e2ePort(), auth: 'launcher' });
    browser = await launchChrome();
    context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const nonce = randomBytes(16).toString('hex');
    await engine.api('POST', '/api/v1/admin/nonces', { nonce });
    const watched = await openPage(context, `${engine.url}/#k=${nonce}`);
    page = watched.page;
    problems = watched.problems;
    await page.getByRole('tablist', { name: 'Rooms' }).waitFor();
  });

  after(async () => {
    // lease_holder is ours: let it go (SIGTERM releases and exits 0) before the engine stops.
    if (holder && holder.exitCode === null) await runWsl(['pkill', '-TERM', '-f', `tests.helpers.lease_holder --lease-dir ${engine.homeWsl.replace(/\/home$/, '')}/lease`]).catch(() => undefined);
    await context?.close().catch(() => undefined);
    await browser?.close().catch((err: unknown) => console.warn(`[e2e] closing Chrome: ${String(err)}`));
    if (engine) {
      const stopped = await engine.stop('admin');
      assert.deepEqual(stopped.leftovers, [], 'no engine, GPU worker or lease_holder process of this home may be left');
      assert.ok(stopped.graceful);
      // Source files other units add meanwhile are not ours; data files an engine wrote would be.
      const added = (await untrackedInRepo()).filter((f) => !untrackedBefore.includes(f) && !/\.(tsx?|py|json|sh|md|tsbuildinfo)$/.test(f));
      assert.deepEqual(added, [], 'a run must write nothing into the repo');
    }
  });

  it('names otherapp and its pid while it holds the lease, and clears when it lets go', async () => {
    const chip = page.locator('[data-chip-state]');
    // The queue starts paused (§4): the chip says so; Resume from the popover.
    await until('the paused chip', async () => (await chip.getAttribute('data-chip-state')) === 'paused');
    await chip.click();
    await page.getByRole('button', { name: 'Resume' }).click();
    await until('the chip to leave "paused"', async () => (await chip.getAttribute('data-chip-state')) !== 'paused');
    await page.keyboard.press('Escape');
    assert.equal(await chip.getAttribute('data-chip-state'), 'idle');

    // Another app takes the GPU, then a line is performed: VoxPop has to wait for it.
    const held = await startHolder();
    await page.getByRole('textbox', { name: 'Line' }).fill(LINE);
    await page.getByRole('button', { name: 'Perform' }).click();

    await until('the chip to say it is waiting for the lease', async () => (await chip.getAttribute('data-chip-reason')) === 'lease', 30_000);
    assert.equal(await chip.getAttribute('data-chip-state'), 'waiting');
    assert.match((await chip.textContent()) ?? '', /Waiting for the GPU: otherapp is using it/);
    assert.match((await chip.getAttribute('aria-label')) ?? '', /otherapp/);
    await chip.click();
    const popover = page.locator('.vp-popover:popover-open');
    const said = await until('the popover to name the holder', async () => {
      const text = (await popover.textContent().catch(() => null)) ?? '';
      return /pid \d+/.test(text) ? text : null;
    }, 10_000);
    assert.match(said, /otherapp/);
    assert.match(said, new RegExp(`pid ${held.pid}\\b`), `the popover names the holder's pid: ${said}`);
    // The admin status counts the waiting line as work, and the engine says the same in words.
    const admin = (await engine.api<{ status: { busy: boolean; tooltip: string } }>('GET', '/api/v1/admin/status')).status;
    assert.equal(admin.busy, true);
    await page.keyboard.press('Escape');

    // The holder lets go (after HOLD_S): the line is made and the chip is quiet again.
    await until('the chip to stop waiting for the lease', async () => (await chip.getAttribute('data-chip-reason')) !== 'lease', 60_000);
    await until('the take row', async () => (await page.locator('li[data-take-id]:not([data-take-id=""])').count()) === 1, 60_000);
    await until('an idle chip', async () => (await chip.getAttribute('data-chip-state')) === 'idle', 30_000);
    assert.match((await chip.textContent()) ?? '', /Ready/);

    // Turn-taking left no overlap in the section ledger: the other app's section and ours never cross.
    const entries = await engine.ledger();
    let open = 0;
    for (const e of entries) {
      open += e.kind === 'enter' ? 1 : -1;
      assert.ok(open >= 0 && open <= 1, 'two sections were open at once');
    }
    assert.equal(open, 0);
    assert.ok(entries.some((e) => e.host === 'otherapp'), 'the other app made its section');
    assert.deepEqual(problems.filter((p) => p.startsWith('uncaught:')), []);
  });
});

describe('status: an incident raises an alert in the admin status and a toast in the open window', () => {
  let incidentEngine: Engine;
  let incidentBrowser: Browser;

  before(async () => {
    // Time scale 0.1 shortens the engine's back-offs (§9.6.5); the host crash itself is the
    // `{{fault:cuda}}` line (§9.7).
    incidentEngine = await Engine.start({ port: e2ePort(), auth: 'launcher', timeScale: 0.1 });
    incidentBrowser = await launchChrome();
  });

  after(async () => {
    await incidentBrowser?.close().catch(() => undefined);
    if (incidentEngine) {
      const stopped = await incidentEngine.stop('admin');
      assert.deepEqual(stopped.leftovers, []);
    }
  });

  it('shows the incident as an alert in GET /admin/status and as a toast', async () => {
    const nonce = randomBytes(16).toString('hex');
    await incidentEngine.api('POST', '/api/v1/admin/nonces', { nonce });
    const ctx = await incidentBrowser.newContext({ viewport: { width: 1280, height: 800 } });
    try {
      const { page: win, problems: seen } = await openPage(ctx, `${incidentEngine.url}/#k=${nonce}`);
      await win.getByRole('tablist', { name: 'Rooms' }).waitFor();
      await incidentEngine.api('POST', '/api/v1/queue/resume', {});
      await win.getByRole('textbox', { name: 'Line' }).fill(`${LINE} {{fault:cuda}}`);
      await win.getByRole('button', { name: 'Perform' }).click();

      const alert = await until('an incident alert in the admin status', async () => {
        const status = (await incidentEngine.api<{ status: { alerts: { key: string; level: string; text: string }[] } }>('GET', '/api/v1/admin/status')).status;
        return status.alerts.find((a) => a.key.startsWith('incident:'));
      }, 60_000);
      assert.equal(alert.level, 'error');
      assert.match(alert.text, /CUDA error/);
      // The same words reach the open window as a toast.
      await until('the incident toast in the window', async () => {
        const toasts = await win.locator('[role="alert"]').allInnerTexts();
        return toasts.some((t) => t.includes('A CUDA error stopped the chatterbox host'));
      }, 30_000);
      assert.deepEqual(seen.filter((p) => p.startsWith('uncaught:')), []);
    } finally {
      await ctx.close();
    }
  });
});

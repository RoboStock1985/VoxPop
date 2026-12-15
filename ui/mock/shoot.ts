/**
 * The shooter and the sign-off pack (SPEC 18.11.3). Starts the UI mock on 8696,
 * drives the installed Chrome (headless, fresh profile) over the DevTools
 * protocol, and writes the gallery, app and session shots, the icons, the
 * splash and a manifest.json into one folder. Needs `npm run build` first.
 * Everything it starts is stopped again, even on failure.
 *
 *   node mock/shoot.ts [--out DIR] [--sizes 1440x900,1280x800] [--chrome PATH] [--only gallery,app,session]
 *
 * Exit 0 when nothing is missing, 1 when something is missing or a step
 * failed (the pack is still written), 2 on a usage error.
 */
import { spawn, execFileSync, type ChildProcess } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync } from 'node:fs';
import { copyFile, mkdir, readFile, readdir, rm, stat, writeFile } from 'node:fs/promises';
import { homedir } from 'node:os';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const UI_DIR = fileURLToPath(new URL('..', import.meta.url));
const REPO_DIR = join(UI_DIR, '..');
const MOCK_PORT = 8696;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function usage(msg: string): never {
  console.error(`${msg}\nUsage: node mock/shoot.ts [--out DIR] [--sizes 1440x900,1280x800] [--chrome PATH] [--only gallery,app,session]`);
  process.exit(2);
}

let parsed;
try {
  parsed = parseArgs({
    options: {
      out: { type: 'string' },
      sizes: { type: 'string', default: '1440x900,1280x800' },
      chrome: { type: 'string' },
      only: { type: 'string', default: 'gallery,app,session' },
    },
  });
} catch (e) {
  usage((e as Error).message);
}
const opts = parsed.values;
const SIZES = (opts.sizes ?? '').split(',').map((s) => {
  const m = /^(\d+)x(\d+)$/.exec(s.trim());
  if (!m) usage(`Bad size "${s}".`);
  return { w: Number(m[1]), h: Number(m[2]), tag: `${m[1]}x${m[2]}` };
});
const PARTS = new Set((opts.only ?? '').split(',').map((s) => s.trim()));
for (const p of PARTS) if (!['gallery', 'app', 'session'].includes(p)) usage(`Bad --only part "${p}".`);

function stamp(): string {
  return new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z').replace('T', '-');
}
const LOCAL = process.env['LOCALAPPDATA'] ?? join(homedir(), 'AppData', 'Local');
const OUT = opts.out ?? join(LOCAL, 'VoxPop', 'shots', stamp());

function findChrome(): string {
  if (opts.chrome) {
    if (/msedge\.exe$/i.test(opts.chrome)) usage('msedge.exe is refused: VoxPop is shot in Chrome only.');
    return opts.chrome;
  }
  for (const root of ['HKLM', 'HKCU']) {
    try {
      const out = execFileSync('reg', ['query', `${root}\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\chrome.exe`, '/ve'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
      const m = /REG_SZ\s+(.+)\s*$/m.exec(out);
      if (m?.[1] && existsSync(m[1].trim())) return m[1].trim();
    } catch {
      // Not registered under this root.
    }
  }
  for (const base of [process.env['ProgramFiles'], process.env['ProgramFiles(x86)'], join(LOCAL, 'Google', 'Chrome')]) {
    if (!base) continue;
    const p = base.endsWith('Chrome') ? join(base, 'Application', 'chrome.exe') : join(base, 'Google', 'Chrome', 'Application', 'chrome.exe');
    if (existsSync(p)) return p;
  }
  usage('Could not find the installed Chrome; pass --chrome PATH.');
}

if (!existsSync(join(UI_DIR, 'dist', 'index.html'))) {
  console.error('Run npm run build first.');
  process.exit(2);
}
const CHROME = findChrome();

// ---- the mock ----------------------------------------------------------------

let mock: ChildProcess | null = null;

function startMock(extra: string[]): Promise<void> {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, ['mock/server.ts', '--port', String(MOCK_PORT), ...extra], { cwd: UI_DIR, stdio: ['ignore', 'pipe', 'pipe'] });
    mock = child;
    const timer = setTimeout(() => reject(new Error(`mock on ${MOCK_PORT} did not start`)), 15_000);
    child.stdout?.on('data', (d: Buffer) => {
      if (d.toString().includes('VP_MOCK_READY')) {
        clearTimeout(timer);
        resolve();
      }
    });
    child.stderr?.on('data', (d: Buffer) => process.stderr.write(`[mock] ${d.toString()}`));
    child.on('exit', (code) => {
      clearTimeout(timer);
      reject(new Error(`mock on ${MOCK_PORT} exited with ${code}`));
    });
  });
}

async function stopMock(): Promise<void> {
  const m = mock;
  mock = null;
  if (!m || m.exitCode !== null) return;
  m.removeAllListeners('exit');
  m.kill();
  for (let i = 0; i < 40 && m.exitCode === null; i++) await sleep(100);
}

// ---- Chrome ------------------------------------------------------------------

function run(cmd: string, args: string[]): Promise<void> {
  return new Promise((resolve) => {
    const p = spawn(cmd, args, { stdio: 'ignore' });
    p.on('exit', () => resolve());
    p.on('error', () => resolve());
  });
}

/** End the tree by pid, then only Chrome processes whose command line holds this run's unique profile path. */
async function stopChrome(chrome: ChildProcess | null, profile: string): Promise<void> {
  if (chrome?.pid !== undefined && chrome.exitCode === null) await run('taskkill', ['/PID', String(chrome.pid), '/T', '/F']);
  const filter = profile.replace(/'/g, "''");
  await run('powershell.exe', [
    '-NoProfile',
    '-Command',
    `Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object { $_.CommandLine -like '*${filter}*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }`,
  ]);
}

let chromeProcess: ChildProcess | null = null;

async function startChrome(profile: string): Promise<{ wsUrl: string; version: string }> {
  chromeProcess = spawn(
    CHROME,
    [
      '--headless=new',
      '--remote-debugging-port=0',
      `--user-data-dir=${profile}`,
      '--no-first-run',
      '--no-default-browser-check',
      '--disable-extensions',
      '--autoplay-policy=no-user-gesture-required',
      '--window-size=1440,900',
      'about:blank',
    ],
    { stdio: 'ignore' },
  );
  for (let i = 0; i < 100; i++) {
    try {
      const [port] = (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n');
      const list = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()) as { type: string; webSocketDebuggerUrl: string }[];
      const page = list.find((t) => t.type === 'page');
      if (page) {
        const v = (await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()) as { Browser?: string };
        return { wsUrl: page.webSocketDebuggerUrl, version: v.Browser ?? 'unknown' };
      }
    } catch {
      // Chrome is still starting.
    }
    await sleep(150);
  }
  throw new Error('Chrome did not expose a DevTools page');
}

class Cdp {
  private ws: WebSocket;
  private seq = 0;
  private pending = new Map<number, { resolve: (v: unknown) => void; reject: (e: Error) => void }>();
  private listeners = new Map<string, ((params: Record<string, unknown>) => void)[]>();

  private constructor(ws: WebSocket) {
    this.ws = ws;
    ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(String(ev.data)) as { id?: number; method?: string; params?: Record<string, unknown>; result?: unknown; error?: { message: string } };
      if (msg.id === undefined) {
        if (msg.method) for (const l of this.listeners.get(msg.method) ?? []) l(msg.params ?? {});
        return;
      }
      const p = this.pending.get(msg.id);
      if (!p) return;
      this.pending.delete(msg.id);
      if (msg.error) p.reject(new Error(msg.error.message));
      else p.resolve(msg.result);
    });
  }

  static open(url: string): Promise<Cdp> {
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(url);
      ws.addEventListener('open', () => resolve(new Cdp(ws)));
      ws.addEventListener('error', () => reject(new Error('DevTools WebSocket failed')));
    });
  }

  on(method: string, fn: (params: Record<string, unknown>) => void): void {
    this.listeners.set(method, [...(this.listeners.get(method) ?? []), fn]);
  }

  off(method: string): void {
    this.listeners.delete(method);
  }

  send<T = unknown>(method: string, params: Record<string, unknown> = {}): Promise<T> {
    const id = ++this.seq;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise<T>((resolve, reject) => this.pending.set(id, { resolve: resolve as (v: unknown) => void, reject }));
  }

  async eval<T = unknown>(expression: string): Promise<T> {
    const r = await this.send<{ result: { value?: T }; exceptionDetails?: { text: string; exception?: { description?: string } } }>('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result.value as T;
  }

  async waitFor(expression: string, timeoutMs = 10_000): Promise<void> {
    const end = Date.now() + timeoutMs;
    while (Date.now() < end) {
      if (await this.eval<boolean>(`Boolean(${expression})`).catch(() => false)) return;
      await sleep(120);
    }
    throw new Error(`Timed out waiting for: ${expression}`);
  }

  close(): void {
    this.ws.close();
  }
}

const HELPERS = `
  window.__btn = (text, root = document) => [...root.querySelectorAll('button, a')].find(
    (b) => b.offsetParent !== null && b.textContent.trim().toLowerCase().startsWith(text.toLowerCase()));
  window.__click = (text, root) => { const b = window.__btn(text, root); if (!b) throw new Error('no button ' + text); b.click(); return true; };
`;

// ---- the pack ----------------------------------------------------------------

const files: string[] = [];
const missing: { item: string; reason: string }[] = [];
/** Steps whose screen is not wired into the app yet: reported, but not a failure. */
const pending: { item: string; reason: string }[] = [];

function fail(item: string, err: unknown): void {
  const reason = err instanceof Error ? err.message.split('\n')[0] ?? String(err) : String(err);
  console.error(`MISSING ${item}: ${reason}`);
  missing.push({ item, reason });
}

async function savePng(cdp: Cdp, name: string, clip?: { x: number; y: number; width: number; height: number }): Promise<void> {
  await sleep(300);
  const { data } = await cdp.send<{ data: string }>('Page.captureScreenshot', {
    format: 'png',
    ...(clip ? { clip: { ...clip, scale: 1 }, captureBeyondViewport: true } : {}),
  });
  await writeFile(join(OUT, name), Buffer.from(data, 'base64'));
  files.push(name);
  console.log(`saved ${name}`);
}

async function go(cdp: Cdp, url: string): Promise<void> {
  await cdp.send('Page.navigate', { url });
  await cdp.waitFor(`document.readyState === 'complete'`);
  await cdp.eval(HELPERS);
}

async function setSize(cdp: Cdp, w: number, h: number): Promise<void> {
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
}

async function setMotion(cdp: Cdp, motion: 'full' | 'reduced'): Promise<void> {
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: motion === 'reduced' ? 'reduce' : 'no-preference' }] });
}

const FORCED: Record<string, string[]> = { hover: ['hover'], focus: ['focus', 'focus-visible'], pressed: ['active'] };

async function forceDemoStates(cdp: Cdp): Promise<void> {
  await cdp.send('DOM.enable');
  await cdp.send('CSS.enable');
  const { root } = await cdp.send<{ root: { nodeId: number } }>('DOM.getDocument', { depth: 0 });
  const { nodeIds } = await cdp.send<{ nodeIds: number[] }>('DOM.querySelectorAll', { nodeId: root.nodeId, selector: '[data-demo-state]' });
  for (const nodeId of nodeIds) {
    const { attributes } = await cdp.send<{ attributes: string[] }>('DOM.getAttributes', { nodeId });
    const i = attributes.indexOf('data-demo-state');
    const classes = FORCED[attributes[i + 1] ?? ''];
    if (classes) await cdp.send('CSS.forcePseudoState', { nodeId, forcedPseudoClasses: classes });
  }
}

async function shootGallery(cdp: Cdp): Promise<void> {
  for (const { w, h, tag } of SIZES) {
    await setSize(cdp, w, h);
    for (const motion of ['full', 'reduced'] as const) {
      const item = `gallery ${tag} ${motion}`;
      try {
        await setMotion(cdp, motion);
        await go(cdp, `http://127.0.0.1:${MOCK_PORT}/gallery.html?shoot=${tag}-${motion}`);
        // The gallery marks itself with data-gallery-ready when it does; else its sections are the signal.
        await cdp.waitFor(`document.querySelector('[data-gallery-ready]') || document.querySelectorAll('main section[id], section[id]').length >= 10`, 20_000);
        await cdp.eval(`document.fonts.ready.then(() => true)`);
        await forceDemoStates(cdp);
        if (motion === 'full') {
          await cdp.eval(`document.getAnimations().forEach((a) => { a.pause(); a.currentTime = 400; }), true`);
        }
        const ids = await cdp.eval<string[]>(`[...document.querySelectorAll('section[id]')].map((s) => s.id)`);
        for (const [i, id] of ids.entries()) {
          const r = await cdp.eval<{ x: number; y: number; width: number; height: number }>(
            `(() => { const r = document.getElementById(${JSON.stringify(id)}).getBoundingClientRect(); return { x: r.left + scrollX, y: r.top + scrollY, width: Math.ceil(r.width), height: Math.min(Math.ceil(r.height), 8000) }; })()`,
          );
          await savePng(cdp, `${tag}-${motion}-${String(i + 1).padStart(2, '0')}-${id}.png`, r);
        }
        if (ids.length === 0) throw new Error('no gallery sections found');
      } catch (err) {
        fail(item, err);
      }
    }
  }
  await setMotion(cdp, 'full');
}

/** Run an app step that needs a screen the shell may not have yet; a missing control is "pending". */
async function appStep(cdp: Cdp, tag: string, n: string, name: string, act: string, ready: string, needs: string): Promise<boolean> {
  const item = `app ${tag} ${name}`;
  const present = await cdp.eval<boolean>(`Boolean(${needs})`).catch(() => false);
  if (!present) {
    const reason = `not wired into the app shell yet (no ${needs})`;
    console.warn(`PENDING ${item}: ${reason}`);
    pending.push({ item, reason });
    return false;
  }
  try {
    await cdp.eval(`${act}, true`);
    await cdp.waitFor(ready, 8000);
    await savePng(cdp, `${tag}-app-${n}-${name}.png`);
    return true;
  } catch (err) {
    fail(item, err);
    return false;
  }
}

async function shootApp(cdp: Cdp): Promise<void> {
  for (const { w, h, tag } of SIZES) {
    await setSize(cdp, w, h);
    const base = `http://127.0.0.1:${MOCK_PORT}/`;
    try {
      await go(cdp, `${base}?fresh=${tag}#/booth`);
      await cdp.eval(`localStorage.clear(), true`);
      await go(cdp, `${base}?fresh2=${tag}#/booth`);
      await cdp.waitFor(`document.querySelector('[role=tablist]')`, 15_000);
      await savePng(cdp, `${tag}-app-01-booth-empty.png`);
    } catch (err) {
      fail(`app ${tag} booth-empty`, err);
      continue;
    }
    await appStep(cdp, tag, '02', 'line-performed', `__click('Perform')`, `document.querySelector('[data-take-card], [data-take-row]')`, `window.__btn('Perform')`);
    await appStep(cdp, tag, '03', 'take-playing', `document.querySelector('button[aria-label^="Play"]').click()`, `document.querySelector('[aria-label^="Pause"], [data-playing]')`, `document.querySelector('button[aria-label^="Play"]')`);
    if (await appStep(cdp, tag, '04', 'chip-popover', `document.querySelector('button[popovertarget]').click()`, `document.querySelector('.vp-popover:popover-open')`, `document.querySelector('button[popovertarget]')`)) {
      await cdp.eval(`document.querySelector('.vp-popover:popover-open')?.hidePopover(), true`);
    }
    if (await appStep(cdp, tag, '05', 'settings-drawer', `document.querySelector('[aria-label^="Settings"]').click()`, `document.querySelector('aside[role=dialog]')`, `document.querySelector('[aria-label^="Settings"]')`)) {
      await cdp.eval(`document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })), true`);
      await sleep(300);
    }
    await appStep(cdp, tag, '06', 'message-log', `document.querySelector('button[aria-label^="Messages"]').click()`, `document.querySelector('[aria-label="Message log"]')`, `document.querySelector('button[aria-label^="Messages"]')`);
  }
}

async function shootSession(cdp: Cdp): Promise<void> {
  const base = `http://127.0.0.1:${MOCK_PORT}/`;
  const shown = (status: string) => `document.querySelector('[data-status="${status}"]')`;
  for (const { w, h, tag } of SIZES) {
    await setSize(cdp, w, h);
    const name = (n: string) => `${tag}-session-${n}.png`;
    try {
      await stopMock();
      await startMock(['--auth']);
    } catch (err) {
      fail(`session ${tag} mock`, err);
      continue;
    }
    // no-session: no launcher nonce in the URL.
    try {
      await go(cdp, `${base}?s=${tag}-none`);
      await cdp.waitFor(shown('no-session'));
      await savePng(cdp, name('no-session'));
    } catch (err) {
      fail(`session ${tag} no-session`, err);
    }
    // booting: hold the sign-in request while the shot is taken.
    try {
      await cdp.send('Fetch.enable', { patterns: [{ urlPattern: '*/api/v1/session*' }] });
      let held: string | null = null;
      cdp.on('Fetch.requestPaused', (p) => {
        held = String(p['requestId']);
      });
      await cdp.send('Page.navigate', { url: `${base}?s=${tag}-boot#k=demo-nonce` });
      await cdp.waitFor(shown('booting'));
      await savePng(cdp, name('booting'));
      if (held) await cdp.send('Fetch.continueRequest', { requestId: held }).catch(() => undefined);
      cdp.off('Fetch.requestPaused');
      await cdp.send('Fetch.disable');
    } catch (err) {
      await cdp.send('Fetch.disable').catch(() => undefined);
      fail(`session ${tag} booting`, err);
    }
    // expired: signed in, then the mock's expiry route.
    try {
      await go(cdp, `${base}?s=${tag}-exp#k=demo-nonce`);
      await cdp.waitFor(`document.querySelector('[role=tablist]')`, 15_000);
      await cdp.eval(`fetch('/api/__mock/expire', { method: 'POST' }).then(() => true)`);
      await cdp.waitFor(shown('expired'), 20_000);
      await savePng(cdp, name('expired'));
    } catch (err) {
      fail(`session ${tag} expired`, err);
    }
    // unreachable: load the page, hold the sign-in, stop the mock, then let the request fail.
    try {
      await cdp.send('Fetch.enable', { patterns: [{ urlPattern: '*/api/v1/*' }] });
      const held: string[] = [];
      cdp.on('Fetch.requestPaused', (p) => {
        held.push(String(p['requestId']));
      });
      await cdp.send('Page.navigate', { url: `${base}?s=${tag}-down#k=demo-nonce` });
      await cdp.waitFor(`document.readyState === 'complete'`);
      for (let i = 0; i < 50 && held.length === 0; i++) await sleep(100);
      await stopMock();
      for (const requestId of held) await cdp.send('Fetch.failRequest', { requestId, errorReason: 'ConnectionRefused' }).catch(() => undefined);
      cdp.on('Fetch.requestPaused', (p) => {
        void cdp.send('Fetch.failRequest', { requestId: String(p['requestId']), errorReason: 'ConnectionRefused' }).catch(() => undefined);
      });
      await cdp.waitFor(shown('unreachable'), 20_000);
      await savePng(cdp, name('unreachable'));
    } catch (err) {
      fail(`session ${tag} unreachable`, err);
    } finally {
      cdp.off('Fetch.requestPaused');
      await cdp.send('Fetch.disable').catch(() => undefined);
    }
  }
}

async function addIconsAndSplash(): Promise<void> {
  const gen = join(REPO_DIR, 'assets', 'generated');
  const icons = existsSync(gen) ? (await readdir(gen)).filter((f) => /^voxpop-\d+\.png$/.test(f)) : [];
  if (icons.length === 0) missing.push({ item: 'icons', reason: `no voxpop-<size>.png in ${gen} (run setup/make_icon.py --frames)` });
  for (const f of icons) {
    const name = `icon-${f.slice('voxpop-'.length)}`;
    await copyFile(join(gen, f), join(OUT, name));
    files.push(name);
  }
  const exe = join(REPO_DIR, 'launcher', 'VoxPop.exe');
  if (!existsSync(exe)) {
    missing.push({ item: 'splash', reason: `${exe} is not built` });
    return;
  }
  const dir = join(OUT, 'splash');
  await mkdir(dir, { recursive: true });
  await new Promise<void>((resolve) => {
    const p = spawn(exe, ['--render-splash', dir], { stdio: 'ignore' });
    const t = setTimeout(() => p.kill(), 60_000);
    p.on('exit', (code) => {
      clearTimeout(t);
      if (code !== 0) missing.push({ item: 'splash', reason: `VoxPop.exe --render-splash exited with ${code}` });
      resolve();
    });
    p.on('error', (e) => {
      clearTimeout(t);
      missing.push({ item: 'splash', reason: e.message });
      resolve();
    });
  });
  const made = (await readdir(dir)).filter((f) => f.toLowerCase().endsWith('.png'));
  if (made.length === 0 && !missing.some((m) => m.item === 'splash')) missing.push({ item: 'splash', reason: 'render-splash wrote no PNGs' });
  for (const f of made) files.push(`splash/${f}`);
}

function git(args: string[]): string {
  try {
    return execFileSync('git', args, { cwd: REPO_DIR, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
  } catch {
    return '';
  }
}

async function writeManifest(chromeVersion: string): Promise<void> {
  const entries = [];
  for (const f of files) {
    const buf = await readFile(join(OUT, f));
    entries.push({ file: f, bytes: (await stat(join(OUT, f))).size, sha256: createHash('sha256').update(buf).digest('hex') });
  }
  const manifest = {
    schema: 1,
    created_at: new Date().toISOString(),
    git: { commit: git(['rev-parse', 'HEAD']) || null, dirty: git(['status', '--porcelain']) !== '' },
    chrome: { path: CHROME, version: chromeVersion },
    sizes: SIZES.map((s) => s.tag),
    parts: [...PARTS],
    files: entries,
    missing,
    pending,
  };
  await writeFile(join(OUT, 'manifest.json'), `${JSON.stringify(manifest, null, 2)}\n`);
  console.log(`manifest: ${entries.length} files, ${missing.length} missing, ${pending.length} pending -> ${relative(process.cwd(), join(OUT, 'manifest.json'))}`);
}

async function main(): Promise<number> {
  await mkdir(OUT, { recursive: true });
  const profile = join(OUT, 'chrome-profile');
  await mkdir(profile, { recursive: true });
  let cdp: Cdp | null = null;
  let version = 'unknown';
  try {
    await startMock([]);
    const chrome = await startChrome(profile);
    version = chrome.version;
    cdp = await Cdp.open(chrome.wsUrl);
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    if (PARTS.has('gallery')) await shootGallery(cdp);
    if (PARTS.has('app')) await shootApp(cdp);
    if (PARTS.has('session')) await shootSession(cdp);
  } catch (err) {
    fail('shooter', err);
  } finally {
    if (cdp) {
      await Promise.race([cdp.send('Browser.close').catch(() => undefined), sleep(3000)]);
      cdp.close();
    }
    await sleep(800);
    await stopChrome(chromeProcess, profile);
    await stopMock();
    for (let i = 0; i < 10; i++) {
      try {
        await rm(profile, { recursive: true, force: true });
        break;
      } catch (err) {
        if (i === 9) console.warn(`could not remove the profile ${profile}`, err);
        await sleep(500);
      }
    }
  }
  try {
    await addIconsAndSplash();
  } catch (err) {
    fail('icons/splash', err);
  }
  await writeManifest(version);
  console.log(`pack: ${OUT}`);
  return missing.length === 0 ? 0 : 1;
}

main().then(
  (code) => process.exit(code),
  (err: unknown) => {
    console.error(err);
    process.exit(1);
  },
);

/**
 * Screenshot driver for UI work: starts the mock engine (and a second one
 * with --auth for the session screens), launches the installed Chrome
 * headless with a throwaway profile, walks through every screen over the
 * DevTools protocol and saves PNGs. Needs `npm run build` first (the mock
 * serves ui/dist). Everything it starts is stopped again, even on failure.
 *
 *   node mock/shoot.ts [--out DIR] [--sizes 1440x900,1280x800] [--chrome PATH]
 */
import { spawn, type ChildProcess } from 'node:child_process';
import { mkdtemp, readFile, rm, mkdir, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const { values: opts } = parseArgs({
  options: {
    out: { type: 'string', default: join(tmpdir(), 'voxpop-shots') },
    sizes: { type: 'string', default: '1440x900' },
    chrome: { type: 'string', default: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe' },
    port: { type: 'string', default: '8696' },
  },
});

const UI_DIR = fileURLToPath(new URL('..', import.meta.url));
const MOCK_PORT = Number(opts.port);
const AUTH_PORT = MOCK_PORT + 1;
const children: ChildProcess[] = [];
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function startMock(port: number, extra: string[]): Promise<ChildProcess> {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, ['mock/server.ts', '--port', String(port), ...extra], { cwd: UI_DIR, stdio: ['ignore', 'pipe', 'pipe'] });
    children.push(child);
    const timer = setTimeout(() => reject(new Error(`mock on ${port} did not start`)), 15_000);
    child.stdout?.on('data', (d: Buffer) => {
      if (d.toString().includes('VP_MOCK_READY')) {
        clearTimeout(timer);
        resolve(child);
      }
    });
    child.stderr?.on('data', (d: Buffer) => process.stderr.write(`[mock ${port}] ${d.toString()}`));
    child.on('exit', (code) => {
      clearTimeout(timer);
      reject(new Error(`mock on ${port} exited with ${code}`));
    });
  });
}

/**
 * Chrome on Windows runs as a process tree that `ChildProcess.kill()` does not
 * end, so stop the tree, then sweep anything still using our temp profile
 * (only ever our own throwaway processes: the profile path is unique).
 */
function run(cmd: string, args: string[]): Promise<void> {
  return new Promise((resolve) => {
    const p = spawn(cmd, args, { stdio: 'ignore' });
    p.on('exit', () => resolve());
    p.on('error', () => resolve());
  });
}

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

async function startChrome(profile: string): Promise<{ wsUrl: string }> {
  const chrome = spawn(
    opts.chrome,
    [
      '--headless=new',
      '--remote-debugging-port=0',
      `--user-data-dir=${profile}`,
      '--no-first-run',
      '--no-default-browser-check',
      '--disable-extensions',
      // Scripted clicks are not user gestures; let the take player start anyway.
      '--autoplay-policy=no-user-gesture-required',
      '--window-size=1440,900',
      'about:blank',
    ],
    { stdio: 'ignore' },
  );
  chromeProcess = chrome;
  for (let i = 0; i < 100; i++) {
    try {
      const [port] = (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n');
      const list = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()) as { type: string; webSocketDebuggerUrl: string }[];
      const page = list.find((t) => t.type === 'page');
      if (page) return { wsUrl: page.webSocketDebuggerUrl };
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

  private constructor(ws: WebSocket) {
    this.ws = ws;
    ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(String(ev.data)) as { id?: number; result?: unknown; error?: { message: string } };
      if (msg.id === undefined) return;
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

/** In-page helpers: find a button by its visible text and click it. */
const HELPERS = `
  window.__btn = (text, root = document) => [...root.querySelectorAll('button, a.px-btn')].find(
    (b) => b.offsetParent !== null && b.textContent.trim().toLowerCase().startsWith(text.toLowerCase()));
  window.__click = (text, root) => { const b = window.__btn(text, root); if (!b) throw new Error('no button ' + text); b.click(); return true; };
`;

async function shot(cdp: Cdp, file: string): Promise<void> {
  await sleep(350); // let canvases and fonts settle
  const { data } = await cdp.send<{ data: string }>('Page.captureScreenshot', { format: 'png' });
  await writeFile(file, Buffer.from(data, 'base64'));
  console.log(`saved ${file}`);
}

async function go(cdp: Cdp, url: string): Promise<void> {
  await cdp.send('Page.navigate', { url });
  await cdp.waitFor(`document.readyState === 'complete'`);
  await cdp.eval(HELPERS);
}

const KEY_CODES: Record<string, [code: string, vk: number]> = {
  j: ['KeyJ', 74],
  f: ['KeyF', 70],
  '4': ['Digit4', 52],
  '/': ['Slash', 191],
};

/** A real key press (keyDown with text + keyUp), as the user would type it. */
async function press(cdp: Cdp, key: string): Promise<void> {
  const [code, vk] = KEY_CODES[key] ?? ['', 0];
  await cdp.send('Input.dispatchKeyEvent', { type: 'keyDown', key, code, text: key, windowsVirtualKeyCode: vk });
  await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key, code, windowsVirtualKeyCode: vk });
}

async function typeInto(cdp: Cdp, selector: string, text: string): Promise<void> {
  await cdp.eval(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); el.focus(); el.select?.(); return true; })()`);
  await cdp.send('Input.insertText', { text });
}

async function main(): Promise<void> {
  await mkdir(opts.out, { recursive: true });
  const profile = await mkdtemp(join(tmpdir(), 'lb-ui-shots-'));
  let cdp: Cdp | null = null;
  try {
    await startMock(MOCK_PORT, ['--speed', '0.6']);
    await startMock(AUTH_PORT, ['--auth']);
    const { wsUrl } = await startChrome(profile);
    cdp = await Cdp.open(wsUrl);
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    const base = `http://127.0.0.1:${MOCK_PORT}/`;
    const ready = `document.querySelector('[role=tablist]')`;

    for (const size of opts.sizes.split(',')) {
      const [w, h] = size.split('x').map(Number);
      await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
      const tag = `${w}x${h}`;

      // Studio: compose from the style builder, then generate and catch it mid-run.
      await go(cdp, `${base}#/studio`);
      await cdp.waitFor(ready);
      await cdp.eval(`localStorage.clear(), true`);
      // A different query string forces a real load (same URL + hash would not reload).
      await go(cdp, `${base}?fresh=${tag}#/studio`);
      await cdp.waitFor(ready);
      await shot(cdp, join(opts.out, `${tag}-01-studio-empty.png`));
      await cdp.eval(`__click('SFX')`);
      await cdp.waitFor(`__btn('Impacts')`);
      await cdp.eval(`__click('Impacts')`);
      await cdp.waitFor(`document.querySelector('#screen-studio button[title^="Use:"]')`);
      await cdp.eval(`document.querySelector('#screen-studio button[title^="Use:"]').click(), true`);
      await cdp.waitFor(`document.querySelector('#screen-studio textarea').value.length > 0`);
      await cdp.eval(`__click('Generate')`);
      await cdp.waitFor(`document.querySelectorAll('[data-take-card]').length >= 2`, 30_000);
      await shot(cdp, join(opts.out, `${tag}-02-studio-running.png`));
      await cdp.waitFor(`document.querySelectorAll('[data-take-card]').length >= 4`, 40_000);
      await cdp.eval(`document.querySelector('[data-take-card] button[aria-label^="Play"]').click(), true`);
      await sleep(900);
      await shot(cdp, join(opts.out, `${tag}-03-studio-takes.png`));

      // Queue: paste a list and preview it.
      await go(cdp, `${base}#/queue`);
      await cdp.waitFor(ready);
      await typeInto(
        cdp,
        '#screen-queue textarea',
        '@batch name="Episode 4 SFX" fmt=wav24\n@defaults kind=sfx duration=4s takes=3\nsfx: heavy oak door slam in a stone corridor | 3s | x4 | name=door01\nmusic: tense noir underscore, muted trumpet, upright bass | 30s | x2 | style=noir | mood=tension | fmt=ogg\nrain on a tin roof, steady looping texture | 20s\nmusic: no drums, just a quiet piano | 200s | foo=bar\n | 3s',
      );
      await cdp.eval(`__click('Preview')`);
      await cdp.waitFor(`document.querySelector('#screen-queue table')`);
      await shot(cdp, join(opts.out, `${tag}-04-queue.png`));

      // Library, then the drawer, then the export dialog.
      await go(cdp, `${base}#/library`);
      await cdp.waitFor(`document.querySelectorAll('[data-take-row]').length > 3`);
      await shot(cdp, join(opts.out, `${tag}-05-library.png`));

      // Keyboard shortcuts, end to end: J selects, 4 rates, F favourites, / focuses search.
      const current = `document.querySelector('[data-take-row][aria-current="true"]')`;
      await cdp.eval(`document.activeElement?.blur(), true`);
      await press(cdp, 'j');
      await cdp.waitFor(current, 3000);
      await press(cdp, '4');
      await cdp.waitFor(`${current}.querySelectorAll('[aria-label="Rating"] button[aria-pressed="true"]').length === 4`, 3000);
      await press(cdp, 'f');
      await cdp.waitFor(`${current}.querySelector('button[aria-label="Remove from favourites"]')`, 3000);
      await press(cdp, '/');
      await cdp.waitFor(`document.activeElement?.id === 'library-search'`, 3000);
      await cdp.eval(`document.activeElement?.blur(), true`);
      console.log('keyboard shortcuts OK (J, 4, F, /)');
      await cdp.eval(`document.querySelectorAll('[data-take-row]')[1].dispatchEvent(new MouseEvent('dblclick', { bubbles: true })), true`);
      await cdp.waitFor(`document.querySelector('aside[aria-label^="Details"]')`);
      await shot(cdp, join(opts.out, `${tag}-06-library-drawer.png`));
      await cdp.eval(`__click('Custom export', document.querySelector('aside[aria-label^="Details"]'))`);
      await cdp.waitFor(`document.querySelector('dialog[open]')`);
      await cdp.eval(`__click('Custom', document.querySelector('dialog[open]'))`);
      await shot(cdp, join(opts.out, `${tag}-07-export-dialog.png`));
      await cdp.eval(`__click('Cancel', document.querySelector('dialog[open]'))`);
      await cdp.waitFor(`!document.querySelector('dialog[open]')`);

      // Settings, then the message log over it.
      await go(cdp, `${base}#/settings`);
      await cdp.waitFor(ready);
      await shot(cdp, join(opts.out, `${tag}-08-settings.png`));
      await cdp.eval(`document.querySelector('footer button[aria-label^="Messages"]').click(), true`);
      await cdp.waitFor(`document.querySelector('aside[aria-label="Message log"]')`);
      await shot(cdp, join(opts.out, `${tag}-09-message-log.png`));
      await cdp.eval(`document.querySelector('footer button[aria-label^="Messages"]').click(), true`);

      // The optional CRT overlay (Settings › Look & sound), then back off.
      const crtSwitch = `[...document.querySelectorAll('[role=switch]')].find((b) => b.textContent.includes('CRT'))`;
      await cdp.eval(`${crtSwitch}.click(), true`);
      await cdp.waitFor(`document.querySelector('.crt-overlay')`);
      await go(cdp, `${base}#/library`);
      await cdp.waitFor(`document.querySelectorAll('[data-take-row]').length > 3`);
      await shot(cdp, join(opts.out, `${tag}-12-crt.png`));
      await go(cdp, `${base}#/settings`);
      await cdp.eval(`${crtSwitch}.click(), true`);
      await cdp.waitFor(`!document.querySelector('.crt-overlay')`);

      // Session screens (mock with --auth).
      const authBase = `http://127.0.0.1:${AUTH_PORT}/`;
      await go(cdp, authBase);
      await cdp.waitFor(`document.body.innerText.includes('desktop icon')`);
      await shot(cdp, join(opts.out, `${tag}-10-no-session.png`));
      // As the launcher does: a fresh load of /#k=<nonce>.
      await go(cdp, `${authBase}?signin=1#k=demo-nonce`);
      await cdp.waitFor(ready);
      await cdp.eval(`fetch('/api/__mock/expire', { method: 'POST' }).then(() => true)`);
      // innerText applies text-transform, so compare case-insensitively.
      await cdp.waitFor(`document.body.innerText.toLowerCase().includes('session ended')`, 20_000);
      await shot(cdp, join(opts.out, `${tag}-11-session-ended.png`));
    }
  } finally {
    if (cdp) {
      await Promise.race([cdp.send('Browser.close').catch(() => undefined), sleep(3000)]);
      cdp.close();
    }
    await sleep(800);
    await stopChrome(chromeProcess, profile);
    for (const c of children) if (c.exitCode === null) c.kill();
    // Chrome releases its profile files a moment after exiting.
    for (let i = 0; i < 10; i++) {
      try {
        await rm(profile, { recursive: true, force: true });
        break;
      } catch (err) {
        if (i === 9) console.warn(`could not remove the temp profile ${profile}`, err);
        await sleep(500);
      }
    }
  }
}

main().then(
  () => process.exit(0),
  (err: unknown) => {
    console.error(err);
    process.exit(1);
  },
);

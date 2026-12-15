/**
 * End-to-end harness (SPEC ยง9.9): a real VoxPop engine in fake-GPU mode inside WSL, the
 * installed Chrome driven headless by playwright-core, and the small helpers the suites share.
 *
 * Isolation: every engine gets its own app home under WSL /tmp (SQLite needs ext4) and its own
 * library under the Windows temp folder, so tests never touch the real app data, and the files
 * the engine writes (masters, exports) can be checked through ordinary Windows paths.
 *
 * Cleanup: everything started here is stopped again, even when a test fails. An engine is asked
 * to shut down (admin call or stdin EOF, the launcher's two paths), then signalled by the pid it
 * printed in VP_READY; afterwards no engine or GPU worker of its home may remain (checked with
 * wsl-procs.sh), and its temp folders are removed. Chrome runs with a throwaway profile that
 * playwright removes on close.
 *
 * Node runs these files with its built-in type stripping, so only erasable TypeScript is used
 * (no parameter properties, enums or namespaces).
 */
import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { mkdir, mkdtemp, open, rm, writeFile } from 'node:fs/promises';
import { request as httpRequest } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { chromium, type Browser, type BrowserContext, type Page } from 'playwright-core';

export const CHROME = process.env['VOXPOP_E2E_CHROME'] ?? 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
export const DISTRO = process.env['VOXPOP_E2E_DISTRO'] ?? 'Ubuntu';

/** The e2e port (ง9.8.2): 8694 by default, movable only to 8691-8693 (ง1.7). */
export function e2ePort(name: 'VOXPOP_E2E_PORT' | 'VOXPOP_E2E_AUTH_PORT' = 'VOXPOP_E2E_PORT'): number {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return 8694;
  const port = Number(raw);
  if (![8691, 8692, 8693, 8694].includes(port)) throw new Error(`${name}=${raw}: only 8691-8694 are allowed (SPEC ง1.7)`);
  return port;
}

/** 'C:\\x\\y' -> '/mnt/c/x/y' (the engine's config.win_to_wsl, for the paths we pass to WSL). */
export function winToWsl(path: string): string {
  const m = /^([A-Za-z]):[\\/]*(.*)$/.exec(path);
  if (!m?.[1]) throw new Error(`Not a Windows drive path: ${path}`);
  const rest = (m[2] ?? '').replace(/\\/g, '/').replace(/\/+$/, '');
  return `/mnt/${m[1].toLowerCase()}${rest ? `/${rest}` : ''}`;
}

/** c:\repos\VoxPop (this file lives in <repo>/ui/e2e). */
export const REPO_WIN = fileURLToPath(new URL('../../', import.meta.url)).replace(/[\\/]+$/, '');
export const REPO_WSL = winToWsl(REPO_WIN);

export const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Polls `check` until it returns a truthy value (which is returned) or the time runs out.
 * playwright-core has no `expect`, so every wait in the suites goes through here with a
 * description that ends up in the failure message.
 */
export async function until<T>(what: string, check: () => T | Promise<T>, timeoutMs = 15_000, everyMs = 150): Promise<NonNullable<T>> {
  const deadline = Date.now() + timeoutMs;
  let lastError: unknown = null;
  for (;;) {
    try {
      const value = await check();
      if (value) return value as NonNullable<T>;
      lastError = null;
    } catch (err) {
      lastError = err;
    }
    if (Date.now() > deadline) {
      const why = lastError instanceof Error ? ` (last error: ${lastError.message})` : '';
      throw new Error(`Timed out after ${timeoutMs} ms waiting for: ${what}${why}`);
    }
    await sleep(everyMs);
  }
}

// ---------------------------------------------------------------------------
// WSL commands
// ---------------------------------------------------------------------------

export interface CommandResult {
  code: number | null;
  stdout: string;
  stderr: string;
}

/** Runs one command inside WSL (`wsl.exe -d <distro> --exec ...`), never through a shell. */
export function runWsl(args: string[], timeoutMs = 60_000): Promise<CommandResult> {
  return new Promise((resolve, reject) => {
    const child = spawn('wsl.exe', ['-d', DISTRO, '--exec', ...args], { windowsHide: true });
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (d: Buffer) => (stdout += d.toString('utf8')));
    child.stderr.on('data', (d: Buffer) => (stderr += d.toString('utf8')));
    const timer = setTimeout(() => {
      child.kill();
      reject(new Error(`wsl.exe ${args.join(' ')} did not finish within ${timeoutMs} ms`));
    }, timeoutMs);
    child.on('error', (err) => {
      clearTimeout(timer);
      reject(err);
    });
    child.on('close', (code) => {
      clearTimeout(timer);
      resolve({ code, stdout, stderr });
    });
  });
}

// ---------------------------------------------------------------------------
// The engine
// ---------------------------------------------------------------------------

export interface EngineOptions {
  /** Preferred port (the engine reports the one it really bound in VP_READY). */
  port?: number;
  /** 'dev' = --dev-no-auth; 'launcher' = --launcher-stdin with a random secret on stdin. */
  auth: 'dev' | 'launcher';
  /** Fake worker pace in seconds of sleep per second of audio (the engine's default is 0.05). */
  fakeSecPerSec?: number;
  /** VOXPOP_FAKE_TIME_SCALE: shrinks the engine's long waits (ง9.6.5). */
  timeScale?: number;
  /** VOXPOP_FAKE_CRASH_AT: `<point>[#<n>]` (ง9.6.6). */
  crashAt?: string;
}

export interface ReadyInfo {
  port: number;
  pid: number;
  ips: string[];
  version: string;
  fake: boolean;
}

export interface LedgerEntry {
  kind: 'enter' | 'exit';
  ns: bigint;
  pid: number;
  host: string;
  reqId: string;
}

export class ApiFailure extends Error {
  readonly status: number;
  readonly body: unknown;

  constructor(status: number, body: unknown, what: string) {
    super(`${what} -> HTTP ${status}: ${JSON.stringify(body)}`);
    this.status = status;
    this.body = body;
  }
}

interface ReadyWaiter {
  resolve: (info: ReadyInfo) => void;
  reject: (err: Error) => void;
}

export class Engine {
  readonly secret: string | null;
  readonly homeWsl: string;
  /** VP_EXIT reason and process exit code, once the engine has exited. */
  exitReason: string | null = null;
  exitCode: number | null = null;
  private readonly child: ChildProcessWithoutNullStreams;
  private readonly winRoot: string;
  private exited = false;
  private info: ReadyInfo | null = null;
  private readonly exitWaiters: (() => void)[] = [];
  private readonly readyWaiters: ReadyWaiter[] = [];
  private readonly logLines: string[] = [];
  private devicePatch: Record<string, unknown> = {};

  private constructor(child: ChildProcessWithoutNullStreams, secret: string | null, homeWsl: string, winRoot: string) {
    this.child = child;
    this.secret = secret;
    this.homeWsl = homeWsl;
    this.winRoot = winRoot;
    createInterface({ input: child.stderr }).on('line', (line) => this.remember(`[stderr] ${line}`));
    createInterface({ input: child.stdout }).on('line', (line) => this.onStdout(line));
    child.on('error', (err) => this.failReady(err));
    child.on('exit', (code) => {
      this.exited = true;
      this.exitCode = code;
      this.failReady(new Error(`The engine exited (code ${code}) before VP_READY`));
      for (const resolve of this.exitWaiters.splice(0)) resolve();
    });
  }

  /** Starts `engine/run-engine.sh --fake ...` and waits for VP_READY (or fails on VP_ERROR). */
  static async start(opts: EngineOptions): Promise<Engine> {
    const id = randomBytes(4).toString('hex');
    const homeWsl = `/tmp/vp-e2e-${id}/home`;
    const winRoot = await mkdtemp(join(tmpdir(), `vp-e2e-${id}-`));
    const library = join(winRoot, 'library').replace(/\\/g, '/');
    const secret = opts.auth === 'launcher' ? randomBytes(32).toString('hex') : null;
    const args = [
      '-d', DISTRO, '--exec', '/bin/bash', `${REPO_WSL}/engine/run-engine.sh`,
      '--fake', opts.auth === 'dev' ? '--dev-no-auth' : '--launcher-stdin',
      '--port', String(opts.port ?? e2ePort()), '--home', homeWsl, '--library', library,
    ];
    // Root layout of ง9.8.1: home, library (under %TEMP%, so Windows paths can be checked), lease, models.
    const lease = `${homeWsl.replace(/\/home$/, '')}/lease`;
    const models = `${homeWsl.replace(/\/home$/, '')}/models`;
    await runWsl(['mkdir', '-p', '--', homeWsl, lease, models]);
    const env: NodeJS.ProcessEnv = { ...process.env };
    const pass: Record<string, string> = { VOXPOP_GPU_LEASE_DIR: lease, VOXPOP_MODELS: models, VOXPOP_NETGUARD: '1' };
    if (opts.fakeSecPerSec !== undefined) pass['VOXPOP_FAKE_SEC_PER_SEC'] = String(opts.fakeSecPerSec);
    if (opts.timeScale !== undefined) pass['VOXPOP_FAKE_TIME_SCALE'] = String(opts.timeScale);
    if (opts.crashAt !== undefined) pass['VOXPOP_FAKE_CRASH_AT'] = opts.crashAt;
    Object.assign(env, pass);
    // WSLENV carries the variables across the Windows -> WSL boundary (/u: Windows -> WSL only).
    env['WSLENV'] = [process.env['WSLENV'], ...Object.keys(pass).map((k) => `${k}/u`)].filter(Boolean).join(':');
    const engine = new Engine(spawn('wsl.exe', args, { windowsHide: true, env }), secret, homeWsl, winRoot);
    // The secret is the first stdin line; stdin then stays open as the lifeline (SPEC ยง5).
    if (secret !== null) engine.child.stdin.write(`${secret}\n`);
    try {
      await engine.whenReady(90_000);
      // WSL forwards a new listening port to Windows' localhost a moment after it is bound
      // (the launcher has a relay fallback for when it never does); wait for it like a client.
      await until(`${engine.url}/api/health from Windows`, async () => {
        const res = await fetch(`${engine.url}/api/health`, { signal: AbortSignal.timeout(2_000) });
        return res.ok;
      }, 30_000, 250);
    } catch (err) {
      engine.child.kill();
      await removeTempDirs(homeWsl, winRoot);
      throw new Error(`${err instanceof Error ? err.message : String(err)}\n${engine.logTail()}`);
    }
    return engine;
  }

  private remember(line: string): void {
    this.logLines.push(line);
    if (this.logLines.length > 400) this.logLines.splice(0, this.logLines.length - 400);
  }

  private onStdout(line: string): void {
    this.remember(line);
    const space = line.indexOf(' ');
    const tag = space > 0 ? line.slice(0, space) : line;
    const payload = space > 0 ? line.slice(space + 1) : '';
    if (tag === 'VP_READY') {
      this.info = JSON.parse(payload) as ReadyInfo;
      for (const w of this.readyWaiters.splice(0)) w.resolve(this.info);
    } else if (tag === 'VP_ERROR') {
      this.failReady(new Error(`The engine failed to start: ${line}`));
    } else if (tag === 'VP_EXIT') {
      this.exitReason = (JSON.parse(payload) as { reason: string }).reason;
    }
  }

  private failReady(err: Error): void {
    for (const w of this.readyWaiters.splice(0)) w.reject(err);
  }

  private whenReady(timeoutMs: number): Promise<ReadyInfo> {
    if (this.info) return Promise.resolve(this.info);
    if (this.exited) return Promise.reject(new Error(`The engine exited (code ${this.exitCode}) before VP_READY`));
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`The engine did not print VP_READY within ${timeoutMs / 1000} s`)), timeoutMs);
      this.readyWaiters.push({
        resolve: (info) => {
          clearTimeout(timer);
          resolve(info);
        },
        reject: (err) => {
          clearTimeout(timer);
          reject(err);
        },
      });
    });
  }

  /** What VP_READY reported (the engine may fall back to another port). */
  get ready(): ReadyInfo {
    if (!this.info) throw new Error('The engine is not ready');
    return this.info;
  }

  get port(): number {
    return this.ready.port;
  }

  get url(): string {
    return `http://127.0.0.1:${this.ready.port}`;
  }

  /** Library root as a Windows path (export path_win values start with it). */
  get libraryWin(): string {
    return join(this.winRoot, 'library');
  }

  /** Writes `<home>/fake/device.json` (the scripted machine, ง9.6.1); fields merge over the last write. */
  async device(patch: Record<string, unknown>): Promise<void> {
    this.devicePatch = { ...this.devicePatch, ...patch };
    const dir = join(this.winRoot, 'fake-staging');
    await mkdir(dir, { recursive: true });
    const staged = join(dir, 'device.json');
    await writeFile(staged, JSON.stringify(this.devicePatch));
    const target = `${this.homeWsl}/fake`;
    // Copy then rename inside WSL, so the engine never reads a half-written file.
    const res = await runWsl(['/bin/bash', '-c', 'mkdir -p "$1" && cp "$2" "$1/device.json.tmp" && mv "$1/device.json.tmp" "$1/device.json"', 'x', target, winToWsl(staged)]);
    if (res.code !== 0) throw new Error(`Writing device.json failed: ${res.stderr}`);
  }

  /** The section ledger (ง9.6.4), parsed; empty before the first section. */
  async ledger(): Promise<LedgerEntry[]> {
    const res = await runWsl(['/bin/bash', '-c', 'cat "$1" 2>/dev/null || true', 'x', `${this.homeWsl}/fake/sections.log`]);
    const out: LedgerEntry[] = [];
    for (const line of res.stdout.split('\n')) {
      const p = line.trim().split(/\s+/);
      if (p.length !== 5 || (p[0] !== 'enter' && p[0] !== 'exit')) {
        if (line.trim() !== '') throw new Error(`sections.log line is malformed: ${line}`);
        continue;
      }
      out.push({ kind: p[0], ns: BigInt(p[1] as string), pid: Number(p[2]), host: p[3] as string, reqId: p[4] as string });
    }
    return out;
  }

  /** The last lines the engine printed (for failure messages). */
  logTail(n = 60): string {
    return this.logLines.slice(-n).join('\n');
  }

  /** JSON API call from Node (`path` is the full path, e.g. /api/v1/state); as the launcher when there is a secret. */
  async api<T = Record<string, unknown>>(method: string, path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = {};
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (this.secret !== null) headers['X-VP-Launcher'] = this.secret;
    const res = await fetch(`${this.url}${path}`, {
      method,
      headers,
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      signal: AbortSignal.timeout(30_000),
    });
    const text = await res.text();
    const parsed: unknown = text ? JSON.parse(text) : null;
    if (!res.ok) throw new ApiFailure(res.status, parsed, `${method} ${path}`);
    return parsed as T;
  }

  private waitExit(timeoutMs: number): Promise<boolean> {
    if (this.exited) return Promise.resolve(true);
    return new Promise((resolve) => {
      const timer = setTimeout(() => resolve(false), timeoutMs);
      this.exitWaiters.push(() => {
        clearTimeout(timer);
        resolve(true);
      });
    });
  }

  /**
   * Stops the engine and proves nothing of it is left. `how` picks the launcher path to test:
   * 'admin' = POST /api/v1/admin/shutdown, 'stdin' = close the lifeline. Escalates to SIGTERM and
   * SIGKILL of the VP_READY pid (a process this harness started) only if that fails.
   * `graceful` is true when the chosen path alone ended the engine with exit code 0.
   */
  async stop(how: 'admin' | 'stdin' = 'admin'): Promise<{ graceful: boolean; leftovers: string[] }> {
    let graceful = true;
    if (!this.exited) {
      if (how === 'admin') {
        await this.api('POST', '/api/v1/admin/shutdown', { mode: 'graceful' }).catch((err: unknown) => {
          console.warn(`[e2e] shutdown call failed: ${err instanceof Error ? err.message : String(err)}`);
        });
      } else {
        this.child.stdin.end();
      }
      if (!(await this.waitExit(30_000))) {
        graceful = false;
        this.child.stdin.end();
        if (!(await this.waitExit(10_000))) {
          await runWsl(['kill', '-TERM', String(this.ready.pid)]).catch(() => undefined);
          if (!(await this.waitExit(10_000))) {
            await runWsl(['kill', '-KILL', String(this.ready.pid)]).catch(() => undefined);
            this.child.kill();
            await this.waitExit(5_000);
          }
        }
      }
    }
    // An engine stops its worker before it exits; anything still running here is a bug.
    const procs = await runWsl(['/bin/bash', `${REPO_WSL}/ui/e2e/wsl-procs.sh`, this.homeWsl]);
    const leftovers = procs.stdout.split('\n').filter((l) => l.trim() !== '');
    if (leftovers.length > 0) await runWsl(['/bin/bash', `${REPO_WSL}/ui/e2e/wsl-procs.sh`, this.homeWsl, '--kill']);
    await removeTempDirs(this.homeWsl, this.winRoot);
    if (!graceful) console.warn(`[e2e] the engine did not stop gracefully:\n${this.logTail()}`);
    return { graceful: graceful && this.exitCode === 0, leftovers };
  }
}

async function removeTempDirs(homeWsl: string, winRoot: string): Promise<void> {
  const top = homeWsl.replace(/\/home$/, '');
  if (!/^\/tmp\/vp-e2e-[0-9a-f]{8}$/.test(top)) throw new Error(`Refusing to remove ${top}`);
  if (!/[\\/]vp-e2e-[0-9a-f]{8}-[A-Za-z0-9]{6}$/.test(winRoot) || !winRoot.startsWith(tmpdir())) throw new Error(`Refusing to remove ${winRoot}`);
  await runWsl(['rm', '-rf', '--', top]).catch((err: unknown) => console.warn(`[e2e] could not remove ${top}: ${String(err)}`));
  await rm(winRoot, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }).catch((err: unknown) =>
    console.warn(`[e2e] could not remove ${winRoot}: ${String(err)}`),
  );
}

// ---------------------------------------------------------------------------
// Raw HTTP (fetch cannot send arbitrary Host headers)
// ---------------------------------------------------------------------------

export interface RawResponse {
  status: number;
  headers: Record<string, string | string[] | undefined>;
  body: string;
}

export function rawRequest(port: number, method: string, path: string, headers: Record<string, string>, body?: string): Promise<RawResponse> {
  return new Promise((resolve, reject) => {
    const req = httpRequest({ host: '127.0.0.1', port, method, path, headers, timeout: 15_000 }, (res) => {
      let text = '';
      res.setEncoding('utf8');
      res.on('data', (chunk: string) => (text += chunk));
      res.on('end', () => resolve({ status: res.statusCode ?? 0, headers: res.headers, body: text }));
    });
    req.on('timeout', () => req.destroy(new Error(`${method} ${path} timed out`)));
    req.on('error', reject);
    if (body !== undefined) req.write(body);
    req.end();
  });
}

// ---------------------------------------------------------------------------
// Chrome
// ---------------------------------------------------------------------------

/** The installed Chrome (never a downloaded browser), headless, muted, throwaway profile. */
export function launchChrome(): Promise<Browser> {
  return chromium.launch({
    executablePath: CHROME,
    headless: true,
    // Muted: headless Chrome would otherwise play take previews on the real speakers.
    args: ['--mute-audio', '--autoplay-policy=no-user-gesture-required'],
    // Playwright hides scrollbars in headless mode; keep them, so layouts (and screenshots) match
    // the real app window, where the pixel scrollbars are the only hint that a panel scrolls.
    ignoreDefaultArgs: ['--hide-scrollbars'],
  });
}

export interface WatchedPage {
  page: Page;
  /** Uncaught exceptions and console errors seen so far. */
  problems: string[];
}

export async function openPage(context: BrowserContext, url: string): Promise<WatchedPage> {
  const page = await context.newPage();
  const problems: string[] = [];
  page.on('pageerror', (err) => problems.push(`uncaught: ${err.message}`));
  page.on('console', (msg) => {
    if (msg.type() === 'error') problems.push(`console.error: ${msg.text()}`);
  });
  await page.goto(url);
  return { page, problems };
}

// ---------------------------------------------------------------------------
// Files
// ---------------------------------------------------------------------------

export interface WavInfo {
  format: number;
  channels: number;
  sampleRate: number;
  bitsPerSample: number;
  dataBytes: number;
}

/** Reads the fmt and data chunks of a RIFF/WAVE file (walking the chunks: ffmpeg adds LIST). */
export async function wavInfo(path: string): Promise<WavInfo> {
  const head = await fileHead(path, 64 * 1024);
  if (head.toString('ascii', 0, 4) !== 'RIFF' || head.toString('ascii', 8, 12) !== 'WAVE') throw new Error(`${path} is not a WAV file`);
  let offset = 12;
  let fmt: Omit<WavInfo, 'dataBytes'> | null = null;
  while (offset + 8 <= head.length) {
    const id = head.toString('ascii', offset, offset + 4);
    const size = head.readUInt32LE(offset + 4);
    if (id === 'fmt ') {
      fmt = {
        format: head.readUInt16LE(offset + 8),
        channels: head.readUInt16LE(offset + 10),
        sampleRate: head.readUInt32LE(offset + 12),
        bitsPerSample: head.readUInt16LE(offset + 22),
      };
    } else if (id === 'data') {
      if (!fmt) throw new Error(`${path}: data chunk before fmt`);
      return { ...fmt, dataBytes: size };
    }
    offset += 8 + size + (size % 2);
  }
  throw new Error(`${path}: no fmt/data chunk in the first 64 KB`);
}

/** The first bytes of a file (to check container magic numbers). */
export async function fileHead(path: string, n = 16): Promise<Buffer> {
  const handle = await open(path, 'r');
  try {
    const buf = Buffer.alloc(n);
    const { bytesRead } = await handle.read(buf, 0, n, 0);
    return buf.subarray(0, bytesRead);
  } finally {
    await handle.close();
  }
}

// ---------------------------------------------------------------------------
// Nothing written into the repo (ง2.6)
// ---------------------------------------------------------------------------

/** Untracked files under engine/ and ui/ (git status through WSL); compare before and after a run. */
export async function untrackedInRepo(): Promise<string[]> {
  const res = await runWsl(['git', '-C', REPO_WSL, 'ls-files', '--others', '--exclude-standard', '--', 'engine', 'ui']);
  if (res.code !== 0) throw new Error(`git ls-files failed: ${res.stderr}`);
  return res.stdout.split('\n').filter((l) => l.trim() !== '').sort();
}

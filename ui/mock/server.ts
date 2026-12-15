/**
 * The UI mock engine (SPEC §9.13, §18.11): a stand-in for the VoxPop engine's
 * M0 API (§6) and live link (§7) on 127.0.0.1:8696, for the gallery, the
 * screenshots and UI work without WSL. It runs fake audio only: no model, no
 * GPU, no network.
 *
 *   node mock/server.ts [--port 8696] [--auth]     prints VP_MOCK_READY when listening
 *   node mock/server.ts --selfcheck                starts it on a free port, calls each route once, stops it
 *
 * --auth makes /api/v1 need the session cookie that POST /api/v1/session sets
 * (any non-empty nonce is accepted, e.g. `#k=demo-nonce`); POST /api/__mock/expire
 * then ends every session, as the shooter's "expired" screen needs (§18.11.3 step 5).
 * Serves ui/dist for everything that is not /api.
 */
import { createHash, randomBytes } from 'node:crypto';
import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import type { EngineView, IncidentView, SegmentDelta, SegmentView, Settings, TakeView, WorkItemView } from '../src/api/types.ts';
import { synth, wav16 } from './audio.ts';
import {
  APP_VERSION,
  API_VERSION,
  SEED_LINES,
  defaultSettings,
  gpuStatus,
  newSegment,
  newTake,
  newWorkItem,
  nowIso,
  seedEngines,
  seedIncident,
  stateView,
  workSummary,
} from './data.ts';

const UI_DIR = fileURLToPath(new URL('..', import.meta.url));
const DIST = join(UI_DIR, 'dist');
export const DEFAULT_PORT = 8696;
const COOKIE = 'vp_mock_session';
const STEP_MS = 140;

interface Stream {
  id: string;
  topics: string[];
  res: ServerResponse;
  session: string | null;
}

export interface MockOptions {
  port: number;
  auth: boolean;
}

export interface MockHandle {
  port: number;
  close(): Promise<void>;
}

class HttpError extends Error {
  readonly status: number;
  readonly code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const MIME: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.map': 'application/json',
};

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
const isRec = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);

export function startMock(opts: MockOptions): Promise<MockHandle> {
  // ---- state --------------------------------------------------------------
  let settings: Settings = defaultSettings();
  const engines: EngineView[] = seedEngines();
  const segments: SegmentView[] = []; // newest first
  const takes = new Map<string, TakeView[]>(); // by segment, newest first
  const takeById = new Map<string, TakeView>();
  const audioById = new Map<string, Buffer>();
  const workItems = new Map<string, WorkItemView>();
  const incidents: IncidentView[] = [seedIncident()];
  const streams = new Map<string, Stream>();
  const sessions = new Set<string>();
  const cancelled = new Set<string>();
  let paused = false;
  let loaded = false;
  let pumping = false;
  let counter = 0;
  const newId = (prefix: string) => `${prefix}_${(++counter).toString().padStart(6, '0')}`;
  const timers = new Set<NodeJS.Timeout>();

  const work = () => workSummary([...workItems.values()], paused);
  const gpu = () => gpuStatus(work(), incidents.filter((i) => i.state === 'open').length, loaded, settings.gpu_guard_decisions);
  const state = () => stateView({ settings, work: work(), gpu: gpu(), engines, auth: opts.auth });

  // ---- live link ----------------------------------------------------------
  function send(s: Stream, name: string, data: unknown): void {
    s.res.write(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`);
  }
  function emit(name: string, data: unknown, topic?: string): void {
    for (const s of streams.values()) {
      if (topic !== undefined && !s.topics.includes(topic)) continue;
      send(s, name, data);
    }
  }
  const emitWork = () => {
    emit('work.summary', { work: work() });
    emit('gpu', { gpu: gpu() });
  };
  const emitItem = (w: WorkItemView) => emit('work_item', { work_item: { ...w } });
  function emitSegment(seg: SegmentView): void {
    const d: SegmentDelta = {
      id: seg.id,
      state: seg.state,
      circled_take_id: seg.circled_take_id,
      nq_verdict: seg.nq_verdict,
      attempts: seg.attempts,
      take_count: seg.take_count,
      last_error: seg.last_error,
      text_rev: seg.text_rev,
      updated_at: seg.updated_at,
    };
    emit('segments.delta', { topic: 'booth', changes: [d] }, 'booth');
    emit('segments.delta', { topic: `segment:${seg.id}`, changes: [d] }, `segment:${seg.id}`);
  }
  function touch(seg: SegmentView): void {
    // Strictly newer than the last stamp, so the UI's "older than what we hold" rule never drops a step.
    const prev = Date.parse(seg.updated_at);
    seg.updated_at = new Date(Math.max(Date.now(), prev + 1)).toISOString();
  }

  // ---- the fake pipeline --------------------------------------------------
  function makeAudio(seg: SegmentView): { buf: Buffer; duration: number; sr: number; peak: number } {
    const model = engines.find((e) => e.key === seg.engine_key)?.models.find((m) => m.key === seg.model_key);
    const sr = model?.sample_rate ?? 24000;
    const duration = Math.min(12, Math.max(1.2, seg.text.length / 14));
    const samples = synth('speech', seg.text, 7, duration, sr);
    let peak = 0;
    for (const v of samples) peak = Math.max(peak, Math.abs(v));
    return { buf: wav16(samples, sr), duration, sr, peak: Math.round(20 * Math.log10(peak || 1e-6) * 10) / 10 };
  }

  function makeTake(seg: SegmentView, wi: WorkItemView): TakeView {
    const a = makeAudio(seg);
    const t = newTake(newId('tk'), seg, wi, { duration: Math.round(a.duration * 1000) / 1000, sr: a.sr, bytes: a.buf.length, sha: createHash('sha256').update(a.buf).digest('hex'), peak: a.peak });
    audioById.set(t.id, a.buf);
    takeById.set(t.id, t);
    takes.set(seg.id, [t, ...(takes.get(seg.id) ?? [])]);
    return t;
  }

  async function runGenerate(wi: WorkItemView, seg: SegmentView): Promise<void> {
    wi.state = 'running';
    wi.started_at = nowIso();
    seg.state = 'running';
    seg.attempts += 1;
    touch(seg);
    loaded = true;
    emitItem(wi);
    emitSegment(seg);
    emitWork();
    for (let step = 1; step <= 3; step++) {
      await sleep(STEP_MS);
      if (cancelled.has(wi.id)) break;
      wi.progress = step / 4;
      wi.eta_s = 3 - step;
      emit('work_item.progress', { id: wi.id, state: wi.state, progress: wi.progress, eta_s: wi.eta_s, wait: null });
    }
    wi.progress = null;
    wi.eta_s = null;
    wi.finished_at = nowIso();
    if (cancelled.has(wi.id)) {
      wi.state = 'cancelled';
      seg.state = 'failed';
      seg.last_error = { code: 'cancelled', message: 'Cancelled by you.' };
    } else if (seg.text.includes('#fail')) {
      wi.state = 'failed';
      wi.error = { code: 'fake_fault', message: 'The fake host was told to fail (#fail).' };
      seg.state = 'failed';
      seg.last_error = wi.error;
    } else {
      const t = makeTake(seg, wi);
      wi.take_id = t.id;
      t.circled = true;
      seg.circled_take_id = t.id;
      seg.take_count += 1;
      seg.state = 'ready';
      seg.last_error = null;
      touch(seg);
      emit('take', { take: { ...t } });
      wi.state = 'done';
      emitItem(wi);
      emitSegment(seg);
      emitWork();
      await runCheck(seg, t);
      return;
    }
    touch(seg);
    emitItem(wi);
    emitSegment(seg);
    emitWork();
  }

  async function runCheck(seg: SegmentView, t: TakeView): Promise<void> {
    const check = newWorkItem(newId('wi'), 'check', seg);
    check.take_id = t.id;
    workItems.set(check.id, check);
    t.nq.check_id = check.id;
    emitItem(check);
    await sleep(STEP_MS);
    check.state = 'running';
    check.started_at = nowIso();
    t.nq.check_state = 'running';
    emitItem(check);
    emit('take', { take: { ...t } });
    emitWork();
    await sleep(STEP_MS * 2);
    check.state = 'done';
    check.finished_at = nowIso();
    t.nq = { verdict: 'pass', score: 0.97, check_state: 'done', check_id: check.id, judge_id: null, reason: null };
    seg.nq_verdict = 'pass';
    touch(seg);
    emit('take', { take: { ...t } });
    emitItem(check);
    emitSegment(seg);
    emitWork();
  }

  async function pump(): Promise<void> {
    if (pumping) return;
    pumping = true;
    try {
      for (;;) {
        if (paused) return;
        const next = [...workItems.values()].find((w) => w.kind === 'generate' && w.state === 'queued');
        if (!next) return;
        const seg = segments.find((s) => s.id === next.segment_id);
        if (!seg) {
          next.state = 'failed';
          continue;
        }
        await runGenerate(next, seg);
      }
    } finally {
      pumping = false;
    }
  }
  const kick = () => void pump().catch((err) => console.error('[mock] pipeline error', err));

  function seedLines(): void {
    for (const text of SEED_LINES.slice().reverse()) {
      const seg = newSegment(newId('seg'), text, 'chatterbox', 'chatterbox-en', { preset: 'default' });
      const wi = newWorkItem(newId('wi'), 'generate', seg);
      const t = makeTake(seg, wi);
      wi.state = 'done';
      wi.take_id = t.id;
      wi.finished_at = nowIso();
      t.circled = true;
      t.nq = { verdict: 'pass', score: 0.96, check_state: 'done', check_id: null, judge_id: null, reason: null };
      seg.state = 'ready';
      seg.attempts = 1;
      seg.take_count = 1;
      seg.circled_take_id = t.id;
      seg.nq_verdict = 'pass';
      workItems.set(wi.id, wi);
      segments.unshift(seg);
    }
  }
  seedLines();

  // ---- routes -------------------------------------------------------------
  const page = <T>(all: T[], url: URL, key: string) => {
    const limit = Math.min(200, Math.max(1, Number(url.searchParams.get('limit')) || 50));
    const start = Math.max(0, Number(url.searchParams.get('cursor')) || 0);
    const items = all.slice(start, start + limit);
    return { [key]: items, next_cursor: start + limit < all.length ? String(start + limit) : null, total: all.length };
  };
  const need = <T>(v: T | undefined, what: string): T => {
    if (v === undefined) throw new HttpError(404, 'not_found', `No such ${what}.`);
    return v;
  };

  function validateSettings(patch: Record<string, unknown>): Settings {
    const next: Settings = { ...settings };
    const bad = (m: string): never => {
      throw new HttpError(400, 'bad_request', m);
    };
    for (const [k, v] of Object.entries(patch)) {
      switch (k) {
        case 'close_behaviour':
          if (v !== 'keep_running' && v !== 'pause_quit' && v !== 'ask') bad('close_behaviour must be keep_running, pause_quit or ask.');
          next.close_behaviour = v as Settings['close_behaviour'];
          break;
        case 'idle_unload_s':
          if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) bad('idle_unload_s must be a whole number of seconds.');
          next.idle_unload_s = v as number;
          break;
        case 'notify_desktop':
          if (typeof v !== 'boolean') bad('notify_desktop must be true or false.');
          next.notify_desktop = v as boolean;
          break;
        case 'nq_placement':
          if (v !== 'cpu' && v !== 'gpu') bad('nq_placement must be cpu or gpu.');
          next.nq_placement = v as Settings['nq_placement'];
          break;
        default:
          bad(`Unknown setting "${k}".`);
      }
    }
    return next;
  }

  async function body(req: IncomingMessage): Promise<Record<string, unknown>> {
    const chunks: Buffer[] = [];
    for await (const c of req) chunks.push(c as Buffer);
    const text = Buffer.concat(chunks).toString('utf8').trim();
    if (!text) return {};
    try {
      const v: unknown = JSON.parse(text);
      if (isRec(v)) return v;
    } catch {
      // fall through
    }
    throw new HttpError(400, 'bad_request', 'The request body must be a JSON object.');
  }

  function json(res: ServerResponse, status: number, data: unknown, headers: Record<string, string> = {}): void {
    res.writeHead(status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', ...headers });
    res.end(JSON.stringify(data));
  }

  function sessionOf(req: IncomingMessage): string | null {
    const m = new RegExp(`(?:^|;\\s*)${COOKIE}=([^;]+)`).exec(req.headers.cookie ?? '');
    return m?.[1] && sessions.has(m[1]) ? m[1] : null;
  }

  function engineFor(key: string): EngineView {
    const e = engines.find((x) => x.key === key);
    if (!e) throw new HttpError(400, 'bad_request', `Unknown engine "${key}".`);
    if (!e.installed || e.health.state === 'fail') throw new HttpError(409, 'engine_unavailable', `${e.label} is not available.`);
    return e;
  }

  function perform(b: Record<string, unknown>): { segment: SegmentView; work_item: WorkItemView } {
    const text = typeof b['text'] === 'string' ? b['text'].normalize('NFC') : '';
    if (!text.trim()) throw new HttpError(400, 'bad_request', 'The line needs some text.');
    if (typeof b['engine_key'] !== 'string') throw new HttpError(400, 'bad_request', 'engine_key is required.');
    const engine = engineFor(b['engine_key']);
    const model = typeof b['model_key'] === 'string' ? engine.models.find((m) => m.key === b['model_key'] && !m.lab_only) : engine.models.find((m) => m.default);
    if (!model) throw new HttpError(400, 'bad_request', 'Unknown model for that engine.');
    if (model.max_chars !== null && [...text].length > model.max_chars) throw new HttpError(400, 'text_too_long', `That line is over ${model.max_chars} characters.`);
    const v = b['voice'];
    if (!isRec(v) || (typeof v['preset'] === 'string') === (typeof v['voice_id'] === 'string')) throw new HttpError(400, 'bad_request', 'voice needs exactly one of preset or voice_id.');
    const voice = typeof v['preset'] === 'string' ? { preset: v['preset'] } : { voice_id: String(v['voice_id']) };
    if (voice.preset !== undefined && !engine.presets.some((p) => p.key === voice.preset)) throw new HttpError(400, 'bad_request', `Unknown preset "${voice.preset}".`);
    const seg = newSegment(newId('seg'), text, engine.key, model.key, voice);
    const wi = newWorkItem(newId('wi'), 'generate', seg);
    segments.unshift(seg);
    workItems.set(wi.id, wi);
    emitSegment(seg);
    emitItem(wi);
    emitWork();
    kick();
    return { segment: seg, work_item: wi };
  }

  async function api(req: IncomingMessage, res: ServerResponse, url: URL): Promise<void> {
    const method = req.method ?? 'GET';
    const path = url.pathname;
    const m = (re: RegExp): RegExpExecArray | null => re.exec(path);
    let g: RegExpExecArray | null;

    if (path === '/api/health' && method === 'GET') {
      return json(res, 200, { ok: true, app: 'voxpop', version: APP_VERSION, state: 'ready', api: [{ major: 1, version: API_VERSION, base: '/api/v1' }], launch_token: null });
    }
    if (path === '/api/__mock/expire' && method === 'POST') {
      const had = sessions.size;
      sessions.clear();
      if (opts.auth) for (const s of [...streams.values()]) s.res.end();
      return json(res, 200, { ok: true, expired: opts.auth, sessions: had });
    }
    if (path === '/api/v1/session' && method === 'POST') {
      const b = await body(req);
      if (typeof b['nonce'] !== 'string' || !b['nonce']) throw new HttpError(401, 'unauthorized', 'The sign-in link was not accepted.');
      const id = randomBytes(16).toString('hex');
      sessions.add(id);
      return json(res, 200, { ok: true }, { 'Set-Cookie': `${COOKIE}=${id}; Path=/; HttpOnly; SameSite=Strict` });
    }
    if (!path.startsWith('/api/v1/')) throw new HttpError(404, 'not_found', 'No such route.');
    const session = sessionOf(req);
    if (opts.auth && !session) throw new HttpError(401, 'unauthorized', 'Your session has ended. Reopen VoxPop from the desktop icon or tray.');

    // state and settings
    if (path === '/api/v1/state' && method === 'GET') return json(res, 200, { state: state() });
    if (path === '/api/v1/settings' && method === 'GET') return json(res, 200, { settings });
    if (path === '/api/v1/settings' && method === 'PATCH') {
      settings = validateSettings(await body(req));
      emit('settings', { settings });
      return json(res, 200, { settings });
    }
    // engines
    if (path === '/api/v1/engines' && method === 'GET') return json(res, 200, { engines });
    if ((g = m(/^\/api\/v1\/engines\/([^/]+)$/)) && method === 'GET') return json(res, 200, { engine: need(engines.find((e) => e.key === g?.[1]), 'engine') });
    if ((g = m(/^\/api\/v1\/engines\/([^/]+)\/check$/)) && method === 'POST') {
      const e = need(engines.find((x) => x.key === g?.[1]), 'engine');
      e.health = { ...e.health, running: true };
      emit('engine', { engine: { ...e } });
      const t = setTimeout(() => {
        timers.delete(t);
        e.health = e.installed ? { state: 'pass', reason: null, checked_at: nowIso(), running: false } : { state: 'fail', reason: 'Not installed in this mock.', checked_at: nowIso(), running: false };
        emit('engine', { engine: { ...e } });
      }, 400);
      timers.add(t);
      return json(res, 202, { engine: e });
    }
    // the Booth
    if (path === '/api/v1/booth/segments' && method === 'POST') return json(res, 202, perform(await body(req)));
    if (path === '/api/v1/booth/segments' && method === 'GET') return json(res, 200, page(segments, url, 'segments'));
    if ((g = m(/^\/api\/v1\/segments\/([^/]+)$/)) && method === 'GET') return json(res, 200, { segment: need(segments.find((s) => s.id === g?.[1]), 'segment') });
    if ((g = m(/^\/api\/v1\/segments\/([^/]+)\/takes$/)) && method === 'GET') {
      need(segments.find((s) => s.id === g?.[1]), 'segment');
      return json(res, 200, page(takes.get(g[1] ?? '') ?? [], url, 'takes'));
    }
    if ((g = m(/^\/api\/v1\/takes\/([^/]+)$/)) && method === 'GET') return json(res, 200, { take: need(takeById.get(g[1] ?? ''), 'take') });
    if ((g = m(/^\/api\/v1\/takes\/([^/]+)\/audio$/)) && (method === 'GET' || method === 'HEAD')) {
      const buf = need(audioById.get(g[1] ?? ''), 'take');
      const range = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range ?? '');
      const base = { 'Content-Type': 'audio/wav', 'Accept-Ranges': 'bytes', 'Cache-Control': 'no-store' };
      if (range) {
        const start = range[1] ? Number(range[1]) : Math.max(0, buf.length - Number(range[2] || 0));
        const end = range[1] && range[2] ? Math.min(Number(range[2]), buf.length - 1) : buf.length - 1;
        if (start >= buf.length || start > end) {
          res.writeHead(416, { ...base, 'Content-Range': `bytes */${buf.length}` });
          return void res.end();
        }
        res.writeHead(206, { ...base, 'Content-Range': `bytes ${start}-${end}/${buf.length}`, 'Content-Length': end - start + 1 });
        return void res.end(method === 'HEAD' ? undefined : buf.subarray(start, end + 1));
      }
      res.writeHead(200, { ...base, 'Content-Length': buf.length });
      return void res.end(method === 'HEAD' ? undefined : buf);
    }
    // the queue and work items
    if (path === '/api/v1/queue' && method === 'GET') return json(res, 200, { work: work() });
    if ((path === '/api/v1/queue/pause' || path === '/api/v1/queue/resume') && method === 'POST') {
      paused = path.endsWith('pause');
      emitWork();
      if (!paused) kick();
      return json(res, 200, { work: work() });
    }
    if ((g = m(/^\/api\/v1\/work-items\/([^/]+)$/)) && method === 'GET') return json(res, 200, { work_item: need(workItems.get(g[1] ?? ''), 'work item') });
    if ((g = m(/^\/api\/v1\/work-items\/([^/]+)\/cancel$/)) && method === 'POST') {
      const wi = need(workItems.get(g[1] ?? ''), 'work item');
      if (['done', 'failed', 'cancelled'].includes(wi.state)) throw new HttpError(409, 'conflict', 'That item has already finished.');
      cancelled.add(wi.id);
      if (wi.state === 'queued') {
        wi.state = 'cancelled';
        wi.finished_at = nowIso();
        const seg = segments.find((s) => s.id === wi.segment_id);
        if (seg) {
          seg.state = 'failed';
          seg.last_error = { code: 'cancelled', message: 'Cancelled by you.' };
          touch(seg);
          emitSegment(seg);
        }
        emitItem(wi);
        emitWork();
      }
      return json(res, 202, { work_item: wi });
    }
    // the GPU, hosts, the guard and incidents
    if (path === '/api/v1/gpu' && method === 'GET') return json(res, 200, { gpu: gpu() });
    if (path === '/api/v1/gpu/unload' && method === 'POST') {
      loaded = false;
      emitWork();
      return json(res, 200, { gpu: gpu() });
    }
    if ((path === '/api/v1/gpu/lane/resume' || path === '/api/v1/gpu/guard/check') && method === 'POST') {
      emit('gpu', { gpu: gpu() });
      return json(res, 200, { gpu: gpu() });
    }
    if (path === '/api/v1/gpu/guard/decisions' && method === 'POST') {
      const b = await body(req);
      if (typeof b['app'] !== 'string' || (b['decision'] !== 'wait' && b['decision'] !== 'proceed_unproven')) throw new HttpError(400, 'bad_request', 'app and a valid decision are required.');
      settings = { ...settings, gpu_guard_decisions: { ...settings.gpu_guard_decisions, [b['app']]: b['decision'] } };
      emit('settings', { settings });
      emit('gpu', { gpu: gpu() });
      return json(res, 200, { gpu: gpu() });
    }
    if ((g = m(/^\/api\/v1\/hosts\/([^/]+)\/decision$/)) && method === 'POST') {
      const b = await body(req);
      if (b['decision'] !== 'keep_waiting' && b['decision'] !== 'stop') throw new HttpError(400, 'bad_request', 'decision must be keep_waiting or stop.');
      if (b['decision'] === 'stop') loaded = false;
      emit('gpu', { gpu: gpu() });
      return json(res, 200, { gpu: gpu() });
    }
    if (path === '/api/v1/incidents' && method === 'GET') {
      const want = url.searchParams.get('state');
      return json(res, 200, page(want ? incidents.filter((i) => i.state === want) : incidents, url, 'incidents'));
    }
    if ((g = m(/^\/api\/v1\/incidents\/([^/]+)$/)) && method === 'GET') return json(res, 200, { incident: need(incidents.find((i) => i.id === g?.[1]), 'incident') });
    if ((g = m(/^\/api\/v1\/incidents\/([^/]+)\/reveal$/)) && method === 'POST') {
      const inc = need(incidents.find((i) => i.id === g?.[1]), 'incident');
      return json(res, 200, { path_win: inc.folder_win ?? '' });
    }
    // the live link
    if (path === '/api/v1/events' && method === 'GET') {
      const asked = (url.searchParams.get('topics') ?? 'booth').split(',').filter(Boolean);
      const s: Stream = { id: newId('st'), topics: asked, res, session };
      res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store', Connection: 'keep-alive' });
      streams.set(s.id, s);
      req.on('close', () => streams.delete(s.id));
      send(s, 'hello', { stream: { id: s.id, topics: s.topics, resync: null }, state: state() });
      return;
    }
    if ((g = m(/^\/api\/v1\/events\/streams\/([^/]+)\/topics$/)) && method === 'PUT') {
      const s = need(streams.get(g[1] ?? ''), 'stream');
      const b = await body(req);
      const list = b['topics'];
      if (!Array.isArray(list) || !list.every((t) => typeof t === 'string')) throw new HttpError(400, 'bad_request', 'topics must be a list of strings.');
      s.topics = list as string[];
      return json(res, 200, { stream: { id: s.id, topics: s.topics, resync: null } });
    }
    throw new HttpError(404, 'not_found', 'No such route.');
  }

  async function serveStatic(res: ServerResponse, pathname: string): Promise<void> {
    if (!existsSync(DIST)) {
      res.writeHead(503, { 'Content-Type': 'text/plain' });
      return void res.end('ui/dist is missing. Run npm run build first.');
    }
    let rel = normalize(decodeURIComponent(pathname)).replace(/^([/\\])+/, '');
    if (rel.startsWith('..')) rel = '';
    let file = join(DIST, rel || 'index.html');
    if (!existsSync(file) || !extname(file)) file = join(DIST, 'index.html');
    try {
      const data = await readFile(file);
      res.writeHead(200, { 'Content-Type': MIME[extname(file)] ?? 'application/octet-stream', 'Cache-Control': 'no-store' });
      res.end(data);
    } catch {
      res.writeHead(404, { 'Content-Type': 'text/plain' });
      res.end('Not found');
    }
  }

  const server: Server = createServer((req, res) => {
    const url = new URL(req.url ?? '/', 'http://127.0.0.1');
    const done = url.pathname.startsWith('/api') ? api(req, res, url) : serveStatic(res, url.pathname);
    done.catch((err: unknown) => {
      if (res.headersSent) return void res.end();
      if (err instanceof HttpError) json(res, err.status, { error: err.code, message: err.message });
      else {
        console.error('[mock]', err);
        json(res, 500, { error: 'internal', message: 'The mock hit an internal error.' });
      }
    });
  });

  const heartbeat = setInterval(() => {
    for (const s of streams.values()) s.res.write(': keepalive\n\n');
  }, 15_000);

  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(opts.port, '127.0.0.1', () => {
      const addr = server.address();
      const port = typeof addr === 'object' && addr ? addr.port : opts.port;
      resolve({
        port,
        close: () =>
          new Promise<void>((done) => {
            clearInterval(heartbeat);
            for (const t of timers) clearTimeout(t);
            for (const s of streams.values()) s.res.end();
            server.close(() => done());
            server.closeAllConnections();
          }),
      });
    });
  });
}

// ---------------------------------------------------------------------------
// --selfcheck: start, call each route once, stop (decided: SPEC §9.13 only says "the mock")
// ---------------------------------------------------------------------------

async function selfcheck(): Promise<void> {
  const failures: string[] = [];
  let calls = 0;
  const expect = (what: string, ok: boolean) => {
    calls++;
    if (!ok) failures.push(what);
  };

  const plain = await startMock({ port: 0, auth: false });
  const base = `http://127.0.0.1:${plain.port}`;
  const call = async (method: string, path: string, data?: unknown, headers: Record<string, string> = {}) => {
    const init: RequestInit = { method, headers: { ...(data !== undefined ? { 'Content-Type': 'application/json' } : {}), ...headers } };
    if (data !== undefined) init.body = JSON.stringify(data);
    const r = await fetch(`${base}${path}`, init);
    const text = await r.text();
    return { status: r.status, json: text && r.headers.get('content-type')?.includes('json') ? (JSON.parse(text) as Record<string, any>) : null, res: r };
  };
  try {
    // The live link first, so the pipeline's events can be watched.
    const events: { name: string; data: any }[] = [];
    const ac = new AbortController();
    const sse = await fetch(`${base}/api/v1/events?topics=booth`, { signal: ac.signal });
    expect('GET events 200', sse.status === 200);
    void (async () => {
      const reader = sse.body?.getReader();
      if (!reader) return;
      const dec = new TextDecoder();
      let buf = '';
      try {
        for (;;) {
          const { value, done } = await reader.read();
          if (done) return;
          buf += dec.decode(value, { stream: true });
          let i: number;
          while ((i = buf.indexOf('\n\n')) >= 0) {
            const frame = buf.slice(0, i);
            buf = buf.slice(i + 2);
            const name = /^event: (.+)$/m.exec(frame)?.[1];
            const data = /^data: (.+)$/m.exec(frame)?.[1];
            if (name && data) events.push({ name, data: JSON.parse(data) });
          }
        }
      } catch {
        // aborted at the end
      }
    })();
    const until = async (what: string, test: () => boolean) => {
      for (let i = 0; i < 100 && !test(); i++) await sleep(100);
      expect(what, test());
    };
    await until('event hello', () => events.some((e) => e.name === 'hello'));
    const streamId = events.find((e) => e.name === 'hello')?.data.stream.id as string;

    expect('GET health', (await call('GET', '/api/health')).json?.['ok'] === true);
    expect('POST session', (await call('POST', '/api/v1/session', { nonce: 'n' })).status === 200);
    expect('GET state', (await call('GET', '/api/v1/state')).json?.['state']?.app === 'voxpop');
    expect('GET settings', (await call('GET', '/api/v1/settings')).json?.['settings'] !== undefined);
    expect('PATCH settings', (await call('PATCH', '/api/v1/settings', { notify_desktop: false })).json?.['settings']?.notify_desktop === false);
    expect('PATCH settings rejects unknown', (await call('PATCH', '/api/v1/settings', { nope: 1 })).status === 400);
    expect('GET engines', (await call('GET', '/api/v1/engines')).json?.['engines']?.length === 3);
    expect('GET engine', (await call('GET', '/api/v1/engines/chatterbox')).json?.['engine']?.key === 'chatterbox');
    expect('POST engine check 202', (await call('POST', '/api/v1/engines/fake-b/check', {})).status === 202);
    expect('PUT topics', (await call('PUT', `/api/v1/events/streams/${streamId}/topics`, { topics: ['booth'] })).json?.['stream']?.topics?.[0] === 'booth');
    expect('GET queue', (await call('GET', '/api/v1/queue')).json?.['work'] !== undefined);
    expect('POST queue pause', (await call('POST', '/api/v1/queue/pause', {})).json?.['work']?.paused === true);
    expect('POST queue resume', (await call('POST', '/api/v1/queue/resume', {})).json?.['work']?.paused === false);
    expect('GET booth segments', (await call('GET', '/api/v1/booth/segments?limit=2')).json?.['segments']?.length === 2);

    const performed = await call('POST', '/api/v1/booth/segments', { text: 'A selfcheck line.', engine_key: 'chatterbox', voice: { preset: 'default' } });
    expect('POST perform 202', performed.status === 202);
    expect('perform rejects empty text', (await call('POST', '/api/v1/booth/segments', { text: ' ', engine_key: 'chatterbox', voice: { preset: 'default' } })).status === 400);
    const segId = performed.json?.['segment']?.id as string;
    const wiId = performed.json?.['work_item']?.id as string;
    await until('take event', () => events.some((e) => e.name === 'take' && e.data.take.segment_id === segId));
    await until('pass verdict', () => events.some((e) => e.name === 'take' && e.data.take.segment_id === segId && e.data.take.nq.verdict === 'pass'));
    expect('segments.delta event', events.some((e) => e.name === 'segments.delta'));
    expect('work_item event', events.some((e) => e.name === 'work_item'));
    expect('work_item.progress event', events.some((e) => e.name === 'work_item.progress'));
    expect('work.summary event', events.some((e) => e.name === 'work.summary'));
    expect('gpu event', events.some((e) => e.name === 'gpu'));
    expect('settings event', events.some((e) => e.name === 'settings'));
    expect('engine event', events.some((e) => e.name === 'engine'));

    expect('GET segment', (await call('GET', `/api/v1/segments/${segId}`)).json?.['segment']?.state === 'ready');
    const tks = await call('GET', `/api/v1/segments/${segId}/takes`);
    const takeId = tks.json?.['takes']?.[0]?.id as string;
    expect('GET takes', typeof takeId === 'string');
    expect('GET take', (await call('GET', `/api/v1/takes/${takeId}`)).json?.['take']?.id === takeId);
    const audio = await call('GET', `/api/v1/takes/${takeId}/audio`, undefined, { Range: 'bytes=0-43' });
    expect('GET take audio (range)', audio.status === 206 && audio.res.headers.get('content-type') === 'audio/wav');
    expect('GET work item', (await call('GET', `/api/v1/work-items/${wiId}`)).json?.['work_item']?.state === 'done');
    expect('cancel finished item is 409', (await call('POST', `/api/v1/work-items/${wiId}/cancel`, {})).status === 409);

    // Cancel a queued item: pause, perform, cancel.
    await call('POST', '/api/v1/queue/pause', {});
    const second = await call('POST', '/api/v1/booth/segments', { text: 'Cancel me.', engine_key: 'chatterbox', voice: { preset: 'default' } });
    expect('POST work item cancel 202', (await call('POST', `/api/v1/work-items/${second.json?.['work_item']?.id}/cancel`, {})).status === 202);
    await call('POST', '/api/v1/queue/resume', {});

    expect('GET gpu', (await call('GET', '/api/v1/gpu')).json?.['gpu']?.tier === 'tier1');
    expect('POST gpu unload', (await call('POST', '/api/v1/gpu/unload', {})).json?.['gpu']?.hosts?.length === 0);
    expect('POST gpu lane resume', (await call('POST', '/api/v1/gpu/lane/resume', {})).status === 200);
    expect('POST gpu guard check', (await call('POST', '/api/v1/gpu/guard/check', {})).status === 200);
    expect('POST gpu guard decision', (await call('POST', '/api/v1/gpu/guard/decisions', { app: 'comfyui', decision: 'wait' })).status === 200);
    expect('POST host decision', (await call('POST', '/api/v1/hosts/chatterbox/decision', { decision: 'keep_waiting' })).status === 200);
    expect('GET incidents', (await call('GET', '/api/v1/incidents')).json?.['incidents']?.length === 1);
    expect('GET incident', (await call('GET', '/api/v1/incidents/inc_mock0001')).json?.['incident']?.id === 'inc_mock0001');
    expect('POST incident reveal', typeof (await call('POST', '/api/v1/incidents/inc_mock0001/reveal', {})).json?.['path_win'] === 'string');
    expect('unknown route is 404', (await call('GET', '/api/v1/nope')).status === 404);
    ac.abort();
  } finally {
    await plain.close();
  }

  // The --auth mode and the expiry route.
  const authed = await startMock({ port: 0, auth: true });
  try {
    const url = `http://127.0.0.1:${authed.port}`;
    expect('auth: state without a session is 401', (await fetch(`${url}/api/v1/state`)).status === 401);
    expect('auth: health is public', (await fetch(`${url}/api/health`)).status === 200);
    const signin = await fetch(`${url}/api/v1/session`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ nonce: 'demo-nonce' }) });
    const cookie = (signin.headers.get('set-cookie') ?? '').split(';')[0] ?? '';
    expect('auth: sign-in sets a cookie', signin.status === 200 && cookie.includes('='));
    expect('auth: state with the cookie is 200', (await fetch(`${url}/api/v1/state`, { headers: { Cookie: cookie } })).status === 200);
    expect('auth: expire route', (await fetch(`${url}/api/__mock/expire`, { method: 'POST' })).status === 200);
    expect('auth: state after expiry is 401', (await fetch(`${url}/api/v1/state`, { headers: { Cookie: cookie } })).status === 401);
  } finally {
    await authed.close();
  }

  if (failures.length) {
    console.error(`mock selfcheck FAILED (${failures.length} of ${calls}):\n  ${failures.join('\n  ')}`);
    process.exit(1);
  }
  console.log(`mock selfcheck ok (${calls} checks)`);
}

async function main(): Promise<void> {
  const { values } = parseArgs({ options: { port: { type: 'string', default: String(DEFAULT_PORT) }, auth: { type: 'boolean', default: false }, selfcheck: { type: 'boolean', default: false } } });
  if (values.selfcheck) {
    await selfcheck();
    process.exit(0);
  }
  const port = Number(values.port);
  if (!Number.isInteger(port) || port < 0 || port > 65535) {
    console.error(`Bad --port ${values.port}`);
    process.exit(2);
  }
  let handle: MockHandle;
  try {
    handle = await startMock({ port, auth: values.auth });
  } catch (err) {
    console.error(`mock: cannot listen on 127.0.0.1:${port}: ${err instanceof Error ? err.message : String(err)}`);
    process.exit(1);
  }
  console.log(`VoxPop UI mock on http://127.0.0.1:${handle.port}/${values.auth ? ' (--auth)' : ''}`);
  console.log('VP_MOCK_READY');
  const stop = () => void handle.close().then(() => process.exit(0));
  process.on('SIGINT', stop);
  process.on('SIGTERM', stop);
}

if (import.meta.main) await main();

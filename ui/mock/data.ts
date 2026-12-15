/**
 * Canned data for the UI mock engine (SPEC §9.13, §18.11): builders for the M0
 * views, typed against src/api/types.ts so a drift in the contract fails
 * `npm run typecheck`. Nothing here touches a model, the GPU or a network.
 */
import type {
  EngineView,
  GpuStatus,
  IncidentView,
  LaneView,
  SegmentView,
  Settings,
  StateView,
  TakeView,
  Voice,
  WorkItemView,
  WorkSummary,
} from '../src/api/types.ts';

export const APP_VERSION = '0.1.0-mock';
export const API_VERSION = '1.0';

export const nowIso = (): string => new Date().toISOString();

export function defaultSettings(): Settings {
  return { close_behaviour: 'keep_running', idle_unload_s: 600, notify_desktop: true, nq_placement: 'cpu', gpu_guard_decisions: {} };
}

/** The engines the mock offers: two fakes (installed, healthy) and one not installed. */
export function seedEngines(): EngineView[] {
  const base = {
    kind: 'local' as const,
    licence_class: 'production' as const,
    capabilities: null,
    params: [],
    paid: null,
    install: null,
  };
  const at = nowIso();
  return [
    {
      ...base,
      key: 'chatterbox',
      label: 'Chatterbox (fake)',
      host_key: 'chatterbox',
      env_key: 'chatterbox',
      pilot: 'baseline',
      fake: true,
      installed: true,
      health: { state: 'pass', reason: null, checked_at: at, running: false },
      models: [{ key: 'chatterbox-en', label: 'Chatterbox English', model_rev: 'fake-1', default: true, lab_only: false, max_chars: 350, sample_rate: 24000 }],
      presets: [
        { key: 'default', label: 'Default' },
        { key: 'warm', label: 'Warm' },
      ],
    },
    {
      ...base,
      key: 'fake-b',
      label: 'Second fake voice',
      host_key: 'fake-b',
      env_key: 'control',
      pilot: 'not_yet_piloted',
      fake: true,
      installed: true,
      health: { state: 'not_run', reason: null, checked_at: null, running: false },
      models: [{ key: 'fake-b-1', label: 'Fake B', model_rev: null, default: true, lab_only: false, max_chars: 200, sample_rate: 22050 }],
      presets: [{ key: 'default', label: 'Default' }],
    },
    {
      ...base,
      key: 'kokoro',
      label: 'Kokoro (not installed)',
      host_key: null,
      env_key: 'kokoro',
      licence_class: 'conditional',
      pilot: 'not_yet_piloted',
      fake: false,
      installed: false,
      health: { state: 'fail', reason: 'Not installed in this mock.', checked_at: at, running: false },
      models: [{ key: 'kokoro-82m', label: 'Kokoro 82M', model_rev: null, default: true, lab_only: false, max_chars: 300, sample_rate: 24000 }],
      presets: [{ key: 'default', label: 'Default' }],
      install: { size_bytes: 350_000_000, expected_s: 120, notes: null },
    },
  ];
}

export function lane(name: string, state: string, queued: number, active: string[] = []): LaneView {
  return { lane: name, state, reason: null, since: null, active_item_ids: active, queued, eta_s: null };
}

export function workSummary(items: WorkItemView[], paused: boolean): WorkSummary {
  const live = items.filter((w) => !['done', 'failed', 'cancelled'].includes(w.state));
  const running = live.filter((w) => w.state === 'running');
  const queued = live.filter((w) => w.state === 'queued');
  const waiting = live.filter((w) => w.state === 'waiting');
  const gpuRunning = running.filter((w) => w.lane === 'gpu').map((w) => w.id);
  return {
    paused,
    paused_reason: paused ? 'Paused by you.' : null,
    lanes: [
      lane('gpu', paused ? 'paused' : gpuRunning.length ? 'busy' : 'idle', queued.filter((w) => w.lane === 'gpu').length, gpuRunning),
      lane('cpu', 'idle', queued.filter((w) => w.lane === 'cpu').length, running.filter((w) => w.lane === 'cpu').map((w) => w.id)),
    ],
    counts: { queued: queued.length, running: running.length, waiting: waiting.length, attention: items.filter((w) => w.state === 'failed').length },
    eta_s: running.length ? 2 : null,
    updated_at: nowIso(),
  };
}

export function gpuStatus(work: WorkSummary, incidentsOpen: number, loaded: boolean, decisions: Record<string, string>): GpuStatus {
  const gpuLane = work.lanes.find((l) => l.lane === 'gpu') ?? lane('gpu', 'idle', 0);
  const usedMb = loaded ? 4200 : 600;
  return {
    device: { name: 'Fake RTX 5090', total_mb: 32768, used_mb: usedMb, free_mb: 32768 - usedMb, sampled_at: nowIso() },
    lane: gpuLane,
    lease: { state: 'free', holder: null, waiters: [], since: null },
    hosts: loaded
      ? [
          {
            host_key: 'chatterbox',
            env_key: 'chatterbox',
            state: 'ready',
            pid: null,
            fake: true,
            models: [{ model_key: 'chatterbox-en', vram_mb: 3600, loaded_at: nowIso() }],
            vram_mb: 3600,
            rss_mb: 1800,
            idle_unload_at: null,
            bound_s: null,
          },
        ]
      : [],
    nq: { placement: 'cpu', host_state: null, judge_id: null },
    guard: {
      state: 'clear',
      checked_at: nowIso(),
      apps: Object.entries(decisions).map(([app, decision]) => ({ app, label: app, vram_mb: null, decision })),
    },
    incidents: { open: incidentsOpen, last_id: null },
    tier: 'tier1',
    kernel_log: 'unavailable',
  };
}

export function stateView(parts: { settings: Settings; work: WorkSummary; gpu: GpuStatus; engines: EngineView[]; auth: boolean }): StateView {
  return {
    app: 'voxpop',
    version: APP_VERSION,
    api_version: API_VERSION,
    fake: true,
    auth: parts.auth ? 'launcher' : 'dev_no_auth',
    settings: parts.settings,
    work: parts.work,
    gpu: parts.gpu,
    engines: parts.engines,
    chapters: [],
    spend: null,
  };
}

export function newSegment(id: string, text: string, engineKey: string, modelKey: string | null, voice: Voice): SegmentView {
  const at = nowIso();
  return {
    id,
    space: 'booth',
    project_id: null,
    chapter_id: null,
    text,
    text_rev: 1,
    state: 'queued',
    engine_key: engineKey,
    model_key: modelKey,
    voice,
    circled_take_id: null,
    take_count: 0,
    attempts: 0,
    nq_verdict: 'not_run',
    last_error: null,
    created_at: at,
    updated_at: at,
  };
}

export function newWorkItem(id: string, kind: string, seg: SegmentView): WorkItemView {
  return {
    id,
    kind,
    lane: kind === 'check' ? 'cpu' : 'gpu',
    priority: 'interactive',
    state: 'queued',
    segment_id: seg.id,
    take_id: null,
    engine_key: seg.engine_key,
    model_key: seg.model_key,
    attempt: 1,
    infra_attempts: 0,
    progress: null,
    eta_s: null,
    wait: null,
    error: null,
    created_at: nowIso(),
    started_at: null,
    finished_at: null,
  };
}

export function newTake(id: string, seg: SegmentView, wi: WorkItemView, audio: { duration: number; sr: number; bytes: number; sha: string; peak: number }): TakeView {
  return {
    id,
    segment_id: seg.id,
    work_item_id: wi.id,
    source: 'render',
    attempt: seg.attempts,
    engine_key: seg.engine_key,
    model_key: seg.model_key ?? 'fake',
    model_rev: 'fake-1',
    voice: seg.voice,
    env_key: 'control',
    env_lock_sha256: null,
    host_version: 'fake',
    device: 'cpu',
    precision: 'fp32',
    seed: 1234,
    params: {},
    passes: [],
    generative: true,
    spoken_text: seg.text,
    audio_format: 'flac',
    duration_s: audio.duration,
    sample_rate: audio.sr,
    channels: 1,
    audio_bytes: audio.bytes,
    audio_sha256: audio.sha,
    audio_state: 'present',
    qc: { gain_db: null, clipped_samples: 0, peak_dbfs: audio.peak },
    telemetry: { gen_s: 0.4, rtf: 0.1, vram_peak_mb: null, rss_mb: 300 },
    nq: { verdict: 'not_run', score: null, check_state: 'queued', check_id: null, judge_id: null, reason: null },
    circled: false,
    stale: false,
    fake: true,
    mock: true,
    created_at: nowIso(),
  };
}

export function seedIncident(): IncidentView {
  return {
    id: 'inc_mock0001',
    state: 'closed',
    opened_at: '2026-01-01T10:00:00Z',
    closed_at: '2026-01-01T10:05:00Z',
    engine_key: 'chatterbox',
    host_key: 'chatterbox',
    summary: 'A fake host stopped answering (mock incident).',
    memory_pressure: null,
    kernel_log: null,
    proceed_unproven_apps: [],
    work_item_ids: [],
    folder_win: 'C:\\Users\\mock\\AppData\\Local\\VoxPop\\incidents\\inc_mock0001',
  };
}

/** Lines shown on a fresh mock: text only; their takes are made when the mock starts. */
export const SEED_LINES: string[] = [
  "You'll miss the last boat, said Ada.",
  'The lamp on the quay had gone out an hour ago.',
  'Nobody answered, so she knocked again, louder this time.',
];

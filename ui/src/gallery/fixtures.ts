/** Gallery fixtures (SPEC 18.11.1): fixed data, British text from the plan; no API is called. */
import type { IconName } from '../kit/icons';
import type { Verdict, Licence } from '../kit/Badge';
import type { EngineView, GpuStatus, SegmentView, Settings, StateView, TakeView, WorkItemView, WorkSummary } from '../api/types';
import type { ChipView } from '../lib/chip';
import type { SessionStatus } from '../state/session';
import chipFixtureFile from './chip-fixtures.json';

export const BOOK_TITLE = 'The Long Quiet';
export const READING_PARAGRAPH =
  'Night came in off the estuary like a slow tide of ink. The lamps along the quay were lit one by one, ' +
  'and in the narrow rooms above the chandlers the last of the daylight was folded away like a map no one would need again.';

export const COLOUR_TOKENS = [
  'bg', 'surface', 'raised', 'sunken', 'hover', 'line', 'line-strong', 'ink', 'ink-2', 'ink-3',
  'amber', 'amber-hover', 'amber-ink', 'teal', 'teal-hover', 'teal-ink', 'pass', 'fail', 'fail-ink',
  'onair', 'onair-ink', 'onair-off', 'backdrop', 'amber-wash', 'teal-wash', 'pass-wash', 'fail-wash',
] as const;

export const TYPE_SCALE = [
  { name: 'text-xs', px: 12 },
  { name: 'text-sm', px: 13 },
  { name: 'text-md', px: 14 },
  { name: 'text-lg', px: 16 },
  { name: 'text-xl', px: 20 },
  { name: 'text-2xl', px: 24 },
  { name: 'text-3xl', px: 32 },
] as const;

export const SPACING_STEPS = [1, 2, 3, 4, 6, 8, 12, 16] as const;
export const RADII = [
  { name: 'sm', px: 4 },
  { name: 'md', px: 6 },
  { name: 'lg', px: 10 },
  { name: 'full', px: 9999 },
] as const;
export const CONTROL_HEIGHTS = [
  { name: 'sm', px: 28 },
  { name: 'md', px: 32 },
  { name: 'lg', px: 40 },
] as const;

export const MOTION_TOKENS = [
  { name: 'press', ms: 80 },
  { name: 'fast', ms: 140 },
  { name: 'enter', ms: 200 },
  { name: 'pulse', ms: 1600 },
  { name: 'indeterminate', ms: 1400 },
  { name: 'spin', ms: 900 },
] as const;
export const EASINGS = ['ease-out', 'ease-in', 'ease-in-out'] as const;

export const ICON_SIZES = [16, 24, 32, 48, 64, 128, 256] as const;
export const APP_ICONS = [
  { name: 'voxpop.svg', src: '/voxpop.svg' },
  { name: 'voxpop-small.svg', src: '/voxpop-small.svg' },
] as const;

export const ICON_NAMES: readonly IconName[] = [
  'play', 'pause', 'stop', 'close', 'check', 'cross', 'minus', 'plus', 'warning', 'info',
  'chevron-down', 'chevron-right', 'settings', 'search', 'mic', 'headphones', 'retry', 'reset',
  'folder', 'copy', 'external', 'more', 'gpu', 'clock', 'messages', 'keyboard',
];

export const ENGINES = [
  { id: 'fake-tts', label: 'Fake workers' },
  { id: 'voxcpm2', label: 'VoxCPM2' },
  { id: 'kokoro', label: 'Kokoro' },
] as const;

export const FIXTURE_PATHS = {
  library: 'D:\\VoxPop\\Library',
  models: '\\\\wsl.localhost\\Ubuntu\\home\\dave\\voxpop\\models',
} as const;

export const NOTE_LIMIT = 40;
export const NOTE_AT_LIMIT = 'Night came in off the estuary like a slow tide';
export const NOTE_OVER_LIMIT = 'Night came in off the estuary like a slow tide of ink, quietly.';

export const VERDICTS: readonly Verdict[] = ['pass', 'listen', 'retry', 'not_run', 'not_measurable'];
export const LICENCES: readonly Licence[] = ['production', 'conditional', 'evaluation_only'];

export const SEGMENT_OPTIONS = [
  { value: 'line', label: 'Line' },
  { value: 'paragraph', label: 'Paragraph' },
  { value: 'chapter', label: 'Chapter' },
] as const;

/** Memory in MiB (RTX 5090: 32 GB). */
export const MEMORY_METER = {
  totalMb: 32768,
  parts: [
    { name: 'other apps', amount: 4915, tone: 'ink-3' as const },
    { name: 'VoxPop', amount: 11878, tone: 'amber' as const },
  ],
};

export const SPEND_LEVELS = [50, 85, 100] as const;

/* ------------------------------------------------------------------ sections 13-20 */

/** The moment the gallery pretends it is: two minutes after the chip fixtures' `since_at`. */
export const GALLERY_NOW = Date.parse('2026-12-08T18:17:00.000Z');

export interface ChipFixture {
  row: number;
  key: string;
  preview: boolean;
  chip: ChipView;
}
/** `chip-fixtures.json` (SPEC 18.8.8): M0 rows first, then the previews, each group in file order. */
export const CHIP_FIXTURES: readonly ChipFixture[] = [...(chipFixtureFile.chips as unknown as ChipFixture[])].sort(
  (a, b) => Number(a.preview) - Number(b.preview),
);
/** The five popovers of section 16, as `[state, reason]` and the fixture key that has them. */
export const POPOVER_KEYS = ['rendering_booth', 'lease', 'foreign_app', 'host_hung', 'gpu_wedged'] as const;

const T0 = '2026-12-08T18:15:00.000Z';

export const ENGINE_VIEWS: EngineView[] = [
  {
    key: 'fake-tts', label: 'Fake workers', kind: 'local', host_key: 'fake', env_key: null, licence_class: 'production', pilot: 'baseline',
    fake: true, installed: true,
    health: { state: 'pass', reason: null, checked_at: T0, running: false },
    models: [{ key: 'fake-1', label: 'Fake voice model', model_rev: '0123456789abcdef', default: true, lab_only: false, max_chars: 350, sample_rate: 24000 }],
    presets: [{ key: 'narrator', label: 'Narrator' }, { key: 'reader', label: 'Reader' }],
    params: [], capabilities: null, install: null, paid: null,
  },
  {
    key: 'voxcpm2', label: 'VoxCPM2', kind: 'local', host_key: 'voxcpm2', env_key: 'voxcpm2', licence_class: 'production', pilot: 'not_yet_piloted',
    fake: false, installed: false,
    health: { state: 'not_run', reason: null, checked_at: null, running: false },
    models: [], presets: [], params: [], capabilities: null, install: { size_bytes: 9_000_000_000, expected_s: 600, notes: null }, paid: null,
  },
  {
    key: 'chatterbox', label: 'Chatterbox', kind: 'local', host_key: 'chatterbox', env_key: 'chatterbox', licence_class: 'conditional', pilot: 'not_yet_piloted',
    fake: false, installed: true,
    health: { state: 'fail', reason: 'weights_missing', checked_at: T0, running: false },
    models: [], presets: [], params: [], capabilities: null, install: null, paid: null,
  },
  {
    key: 'faster_whisper', label: 'Faster-Whisper', kind: 'local', host_key: 'nq', env_key: 'nq', licence_class: 'production', pilot: 'baseline',
    fake: false, installed: true,
    health: { state: 'pass', reason: null, checked_at: T0, running: true },
    models: [], presets: [], params: [], capabilities: null, install: null, paid: null,
  },
];

export const SETTINGS_VIEW: Settings = {
  close_behaviour: 'keep_running',
  idle_unload_s: 600,
  notify_desktop: true,
  nq_placement: 'cpu',
  gpu_guard_decisions: { 'Image Studio': 'proceed_unproven' },
};

export const WORK_VIEW: WorkSummary = {
  paused: false,
  paused_reason: null,
  lanes: [
    { lane: 'gpu', state: 'running', reason: null, since: T0, active_item_ids: ['wi-performing'], queued: 2, eta_s: 20 },
    { lane: 'cpu', state: 'idle', reason: null, since: null, active_item_ids: [], queued: 0, eta_s: null },
  ],
  counts: { queued: 2, running: 1, waiting: 1, attention: 0 },
  eta_s: 20,
  updated_at: T0,
};

/** One value that serves every popover of section 16: a lease holder, a foreign app and a slow host. */
export const GPU_VIEW: GpuStatus = {
  device: { name: 'NVIDIA GeForce RTX 5090', total_mb: 32564, used_mb: 14540, free_mb: 18024, sampled_at: T0 },
  lane: WORK_VIEW.lanes[0]!,
  lease: {
    state: 'held_foreign',
    holder: { app: 'Narrator Pro', pid: 4120, host_key: null, purpose: 'generating audio', since: T0 },
    waiters: [{ app: 'VoxPop', since: T0 }],
    since: T0,
  },
  hosts: [
    {
      host_key: 'chatterbox', env_key: 'chatterbox', state: 'busy', pid: 7788, fake: false,
      models: [{ model_key: 'chatterbox-tts', vram_mb: 6144, loaded_at: T0 }],
      vram_mb: 6144, rss_mb: 5200, idle_unload_at: '2026-12-08T18:22:00.000Z', bound_s: 420,
    },
  ],
  nq: { placement: 'cpu', host_state: 'ready', judge_id: 'faster-whisper-large-v3' },
  guard: { state: 'foreign', checked_at: T0, apps: [{ app: 'image-studio', label: 'Image Studio', vram_mb: 9830, decision: null }] },
  incidents: { open: 0, last_id: null },
  tier: 'tier1',
  kernel_log: 'readable',
};

export const STATE_VIEW: StateView & { paths: Record<string, string>; schema_version: number } = {
  app: 'voxpop',
  version: '0.1.0-m0',
  api_version: '1.0',
  fake: true,
  auth: 'dev_no_auth',
  settings: SETTINGS_VIEW,
  work: WORK_VIEW,
  gpu: GPU_VIEW,
  engines: ENGINE_VIEWS,
  chapters: [],
  spend: null,
  schema_version: 1,
  paths: {
    library_win: FIXTURE_PATHS.library,
    library_source: 'default',
    home_win: 'C:\\Users\\dave\\AppData\\Local\\VoxPop',
    models_win: FIXTURE_PATHS.models,
    logs_win: 'C:\\Users\\dave\\AppData\\Local\\VoxPop\\logs',
  },
};

/* Toasts (section 14). `at` is fixed so the log reads the same every time. */
export const TOAST_AT = Date.parse('2026-12-08T18:16:30.000Z');
export const TOAST_FIXTURES = [
  { level: 'info' as const, message: 'Fake workers are on. No real model will load.', actions: [] },
  { level: 'success' as const, message: 'Take 4 is ready.', actions: [] },
  { level: 'warn' as const, message: 'Narrator Pro is using the GPU. Your line waits its turn.', actions: ['Keep waiting', 'Pause the queue'] },
  { level: 'error' as const, message: 'Could not reach the engine for the last request. Nothing was lost.', actions: [] },
];
export const OLDER_MESSAGES = [
  { level: 'info' as const, message: 'The engine started in fake mode.', ago_s: 240 },
  { level: 'success' as const, message: 'Checker (NQ) is ready.', ago_s: 200 },
  { level: 'warn' as const, message: 'The checker runs on the CPU until the M0 probe.', ago_s: 180 },
];

/* Booth (section 20): newest first. */
type Stage = 'waiting' | 'performing' | 'checking' | 'done' | 'failed';
interface BoothFixture {
  n: number;
  text: string;
  stage: Stage;
  verdict: string;
  reason: string | null;
}
const BOOTH_ROWS: BoothFixture[] = [
  { n: 9, text: 'The lamps along the quay were lit one by one.', stage: 'waiting', verdict: 'not_run', reason: null },
  { n: 8, text: 'Night came in off the estuary like a slow tide of ink.', stage: 'performing', verdict: 'not_run', reason: null },
  { n: 7, text: 'In the narrow rooms above the chandlers the light was folded away.', stage: 'checking', verdict: 'not_run', reason: null },
  { n: 6, text: 'No one would need that map again.', stage: 'done', verdict: 'pass', reason: null },
  { n: 5, text: 'She counted the boats twice and got two answers.', stage: 'done', verdict: 'listen', reason: 'A pause is longer than the text suggests.' },
  { n: 4, text: 'The harbour clock struck thirteen.', stage: 'done', verdict: 'retry', reason: 'A word was dropped.' },
  { n: 3, text: 'Nothing was said, and everything was understood.', stage: 'done', verdict: 'not_run', reason: null },
  { n: 2, text: 'The ferry had not run since March.', stage: 'done', verdict: 'not_measurable', reason: 'The checker was not ready.' },
  { n: 1, text: 'He read the letter standing, then sat.', stage: 'failed', verdict: 'not_run', reason: null },
];

const minute = (n: number): string => new Date(Date.parse(T0) + n * 60_000).toISOString();

export const BOOTH_SEGMENTS: SegmentView[] = BOOTH_ROWS.map((r) => ({
  id: `seg-${r.n}`, space: 'booth', project_id: null, chapter_id: null, text: r.text, text_rev: 1,
  state: r.stage === 'failed' ? 'failed' : r.stage === 'done' || r.stage === 'checking' ? 'done' : 'rendering',
  engine_key: 'fake-tts', model_key: 'fake-1', voice: { preset: 'narrator' }, circled_take_id: null,
  take_count: r.stage === 'done' || r.stage === 'checking' ? 1 : 0, attempts: 1,
  nq_verdict: r.verdict, last_error: null, created_at: minute(r.n), updated_at: minute(r.n),
}));

export const BOOTH_TAKES: Record<string, TakeView[]> = Object.fromEntries(
  BOOTH_ROWS.filter((r) => r.stage === 'done' || r.stage === 'checking').map((r) => [
    `seg-${r.n}`,
    [
      {
        id: `take-${r.n}`, segment_id: `seg-${r.n}`, work_item_id: `wi-${r.n}`, source: 'render', attempt: 1,
        engine_key: 'fake-tts', model_key: 'fake-1', model_rev: '0123456789abcdef', voice: { preset: 'narrator' },
        env_key: null, env_lock_sha256: 'a1b2c3d4e5f60718293a4b5c6d7e8f90', host_version: '0.1.0-m0', device: 'cpu', precision: 'fp32',
        seed: 1000 + r.n, params: {}, passes: [{ name: 'trim', version: '1', generative: false, settings: {} }], generative: true,
        spoken_text: r.text, audio_format: 'flac', duration_s: 2.4 + r.n * 0.35, sample_rate: 24000, channels: 1, audio_bytes: 90_000,
        audio_sha256: 'f'.repeat(64), audio_state: 'present',
        qc: { gain_db: null, clipped_samples: 0, peak_dbfs: -3.1 },
        telemetry: { gen_s: 0.4, rtf: 0.2, vram_peak_mb: null, rss_mb: 900 },
        nq: { verdict: r.verdict, score: null, check_state: r.stage === 'checking' ? 'running' : 'done', check_id: null, judge_id: r.verdict === 'not_run' ? null : 'faster-whisper-large-v3', reason: r.reason },
        circled: false, stale: false, fake: true, mock: false, created_at: minute(r.n),
      } satisfies TakeView,
    ],
  ]),
);

export const BOOTH_ITEMS: WorkItemView[] = BOOTH_ROWS.map((r) => ({
  id: r.stage === 'performing' ? 'wi-performing' : `wi-${r.n}`,
  kind: 'generate', lane: 'gpu', priority: 'interactive',
  state: r.stage === 'waiting' ? 'queued' : r.stage === 'performing' ? 'running' : r.stage === 'checking' ? 'checking' : r.stage === 'failed' ? 'failed' : 'done',
  segment_id: `seg-${r.n}`, take_id: BOOTH_TAKES[`seg-${r.n}`]?.[0]?.id ?? null,
  engine_key: 'fake-tts', model_key: 'fake-1', attempt: 1, infra_attempts: 0,
  progress: r.stage === 'performing' ? 0.4 : null, eta_s: r.stage === 'performing' ? 8 : null, wait: null,
  error: r.stage === 'failed' ? { code: 'worker_error', message: 'The voice engine stopped part-way through the line.' } : null,
  created_at: minute(r.n), started_at: r.stage === 'waiting' ? null : minute(r.n),
  finished_at: r.stage === 'done' || r.stage === 'failed' ? minute(r.n) : null,
}));

export const SESSION_FRAMES: readonly { status: Exclude<SessionStatus, 'ready'>; label: string }[] = [
  { status: 'booting', label: 'Loading' },
  { status: 'no-session', label: 'No session' },
  { status: 'expired', label: 'Session ended' },
  { status: 'unreachable', label: "Can't reach the engine" },
];

/** The gallery's stand-in for the engine: what `fetch` answers for `/api/...` (never the network). */
export function fixtureApi(method: string, path: string): { status: number; body: unknown } {
  const url = path.split('?')[0] ?? path;
  const ok = (body: unknown) => ({ status: 200, body });
  if (method === 'GET') {
    if (url === '/api/v1/state') return ok({ state: STATE_VIEW });
    if (url === '/api/v1/settings') return ok({ settings: SETTINGS_VIEW });
    if (url === '/api/v1/engines') return ok({ engines: ENGINE_VIEWS });
    if (url === '/api/v1/booth/segments') return ok({ segments: BOOTH_SEGMENTS, next_cursor: null, total: BOOTH_SEGMENTS.length });
    const takes = /^\/api\/v1\/segments\/([^/]+)\/takes$/.exec(url);
    if (takes) {
      const list = BOOTH_TAKES[decodeURIComponent(takes[1] ?? '')] ?? [];
      return ok({ takes: list, next_cursor: null, total: list.length });
    }
  }
  return { status: 503, body: { error: 'gallery', message: 'This is the gallery: there is no engine, and nothing is sent.' } };
}

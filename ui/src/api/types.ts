/**
 * Wire types for the VoxPop engine API v1 (docs/SPEC.md §6, §7).
 *
 * The UI's single source of truth for data shapes. The mock server in
 * ui/mock imports it type-only, so canned responses are checked against the
 * same contract. Keep it free of runtime code and DOM types: both tsconfigs
 * (browser and Node) compile it.
 *
 * Covers the M0 views (SPEC §6.16) and the event payloads (§7.3).
 */

export type NoticeLevel = 'info' | 'warn' | 'error';

/** An error body, SPEC §1.5: `{"error", "message"}`, with optional `details`. */
export interface ErrorBody {
  error: string;
  message: string;
  details?: Record<string, unknown>;
}

/** `GET /api/health` (SPEC §6.5): public and unversioned. */
export interface Health {
  ok: boolean;
  app: string;
  version: string;
  state: 'ready' | 'stopping';
  api: { major: number; version: string; base: string }[];
  launch_token: string | null;
}

/** A view object whose fields a screen's unit types (kept for tolerant parsing). */
export type View = Record<string, unknown>;

// ---------------------------------------------------------------------------
// Views (SPEC §6.16, §6.7, §6.8). Every field is present, null when empty
// (§1.4.2); the OpenAPI file types these bodies loosely, so these interfaces
// are the UI's reading of §6 and are checked by tests/client.test.ts.
// ---------------------------------------------------------------------------

export type Instant = string;

/** A line's voice: exactly one of `preset` or `voice_id` (SPEC §6.9). */
export interface Voice {
  preset?: string;
  voice_id?: string;
}

export interface ErrorSummary {
  code: string;
  message: string;
}

export type NqVerdict = 'not_run' | string;

export interface SegmentView {
  id: string;
  space: 'booth' | 'project' | 'lab' | 'client';
  project_id: string | null;
  chapter_id: string | null;
  text: string;
  text_rev: number;
  state: string;
  engine_key: string;
  model_key: string | null;
  voice: Voice;
  circled_take_id: string | null;
  take_count: number;
  attempts: number;
  nq_verdict: NqVerdict;
  last_error: ErrorSummary | null;
  created_at: Instant;
  updated_at: Instant;
}

/** One changed line in a `segments.delta` event: always every field (SPEC §7.3). */
export interface SegmentDelta {
  id: string;
  state: string;
  circled_take_id: string | null;
  nq_verdict: NqVerdict;
  attempts: number;
  take_count: number;
  last_error: ErrorSummary | null;
  text_rev: number;
  updated_at: Instant;
}

export interface TakeNq {
  verdict: NqVerdict;
  score: number | null;
  check_state: 'queued' | 'running' | 'done' | 'failed' | null;
  check_id: string | null;
  judge_id: string | null;
  reason: string | null;
}

export interface TakeView {
  id: string;
  segment_id: string;
  work_item_id: string | null;
  source: 'render' | 'recording';
  attempt: number;
  engine_key: string;
  model_key: string;
  model_rev: string | null;
  voice: Voice;
  env_key: string | null;
  env_lock_sha256: string | null;
  host_version: string | null;
  device: string | null;
  precision: string | null;
  seed: number | null;
  params: Record<string, unknown>;
  passes: { name: string; version: string; generative: boolean; settings: Record<string, unknown> }[];
  generative: boolean;
  spoken_text: string;
  audio_format: 'flac';
  duration_s: number;
  sample_rate: number;
  channels: number;
  audio_bytes: number;
  audio_sha256: string;
  audio_state: 'present' | 'missing';
  qc: { gain_db: number | null; clipped_samples: number | null; peak_dbfs: number | null };
  telemetry: { gen_s: number | null; rtf: number | null; vram_peak_mb: number | null; rss_mb: number | null };
  nq: TakeNq;
  circled: boolean;
  stale: boolean;
  fake: boolean;
  mock: boolean;
  created_at: Instant;
}

export interface WorkItemWait {
  reason: string;
  holder: View | null;
  since: Instant | null;
  eta_s: number | null;
}

export interface WorkItemView {
  id: string;
  kind: string;
  lane: string;
  priority: 'interactive' | 'normal' | 'background';
  state: string;
  segment_id: string | null;
  take_id: string | null;
  engine_key: string;
  model_key: string | null;
  attempt: number;
  infra_attempts: number;
  progress: number | null;
  eta_s: number | null;
  wait: WorkItemWait | null;
  error: ErrorSummary | null;
  created_at: Instant;
  started_at: Instant | null;
  finished_at: Instant | null;
}

export interface LaneView {
  lane: string;
  state: string;
  reason: string | null;
  since: Instant | null;
  active_item_ids: string[];
  queued: number;
  eta_s: number | null;
}

export interface WorkSummary {
  paused: boolean;
  paused_reason: string | null;
  lanes: LaneView[];
  counts: { queued: number; running: number; waiting: number; attention: number };
  eta_s: number | null;
  updated_at: Instant;
}

export interface GpuHostView {
  host_key: string;
  env_key: string | null;
  state: string;
  pid: number | null;
  fake: boolean;
  models: { model_key: string; vram_mb: number | null; loaded_at: Instant | null }[];
  vram_mb: number | null;
  rss_mb: number | null;
  idle_unload_at: Instant | null;
  bound_s: number | null;
}

export interface GpuStatus {
  device: { name: string; total_mb: number; used_mb: number; free_mb: number; sampled_at: Instant } | null;
  lane: LaneView;
  lease: {
    state: string;
    holder: { app: string; pid: number | null; host_key: string | null; purpose: string | null; since: Instant | null } | null;
    waiters: { app: string; since: Instant }[];
    since: Instant | null;
  };
  hosts: GpuHostView[];
  nq: { placement: 'cpu' | 'gpu'; host_state: string | null; judge_id: string | null };
  guard: { state: string; checked_at: Instant | null; apps: { app: string; label: string; vram_mb: number | null; decision: string | null }[] };
  incidents: { open: number; last_id: string | null };
  tier: 'tier1' | 'tier2';
  kernel_log: 'readable' | 'unavailable';
}

export interface IncidentView {
  id: string;
  state: 'open' | 'closed' | string;
  opened_at: Instant;
  closed_at: Instant | null;
  engine_key: string | null;
  host_key: string | null;
  summary: string | null;
  memory_pressure: View | null;
  kernel_log: unknown;
  proceed_unproven_apps: string[];
  work_item_ids: string[];
  folder_win: string | null;
}

export interface EngineModel {
  key: string;
  label: string;
  model_rev: string | null;
  default: boolean;
  lab_only: boolean;
  max_chars: number | null;
  sample_rate: number | null;
}

export interface EngineView {
  key: string;
  label: string;
  kind: 'local' | 'served' | 'cloud';
  host_key: string | null;
  env_key: string | null;
  licence_class: 'production' | 'conditional' | 'evaluation_only';
  pilot: 'baseline' | 'not_yet_piloted' | 'piloted';
  fake: boolean;
  installed: boolean;
  health: { state: 'pass' | 'fail' | 'not_run'; reason: string | null; checked_at: Instant | null; running: boolean };
  models: EngineModel[];
  presets: { key: string; label: string }[];
  params: View[];
  capabilities: View | null;
  install: { size_bytes: number; expected_s: number; notes: string | null } | null;
  paid: { provider: string; mode: string; key_set: boolean } | null;
}

/** SPEC §6.7's M0 settings; other keys may arrive in a minor version. */
export interface Settings {
  close_behaviour: 'keep_running' | 'pause_quit' | 'ask';
  idle_unload_s: number;
  notify_desktop: boolean;
  nq_placement: 'cpu' | 'gpu';
  gpu_guard_decisions: Record<string, 'wait' | 'proceed_unproven'>;
  [key: string]: unknown;
}

/** `GET /api/v1/state` and the `hello` payload (SPEC §6.7). */
export interface StateView {
  app: 'voxpop';
  version: string;
  api_version: string;
  fake: boolean;
  auth: 'launcher' | 'dev_no_auth';
  settings: Settings;
  work: WorkSummary;
  gpu: GpuStatus;
  /** The status chip the engine composed (SPEC 18.8.2). */
  chip?: View | null;
  engines: EngineView[];
  chapters: View[];
  spend: View | null;
}

/** A page of a list route: `{"<key>": [...], "next_cursor", "total"}`. */
export interface Page<T> {
  items: T[];
  next_cursor: string | null;
  total: number;
}

/** The body of POST /api/v1/booth/segments (SPEC §6.9; `LineBody` in the OpenAPI file). */
export interface PerformBody {
  text: string;
  engine_key: string;
  voice: Voice;
  model_key?: string | null;
  params?: Record<string, unknown> | null;
  seed?: number | null;
  when?: 'now' | 'after_chapter' | 'queue' | null;
  fault?: unknown;
  confirm?: { estimate_id: string } | null;
}

// ---------------------------------------------------------------------------
// Server-Sent Events (SPEC §7)
// ---------------------------------------------------------------------------

export interface HelloEvent {
  stream: { id: string; topics: string[]; resync: 'overflow' | null };
  state: StateView;
}

export interface WorkItemProgressEvent {
  id: string;
  state: string;
  progress: number | null;
  eta_s: number | null;
  wait: WorkItemWait | null;
}

export interface NoticeEvent {
  level: NoticeLevel;
  code: string;
  message: string;
  ref: { type: string; id: string } | null;
  alert_key: string | null;
  count: number;
  at: string;
}

/** Event name -> payload for GET /api/v1/events (SPEC §7.3, the M0 events). */
export interface EventPayloads {
  hello: HelloEvent;
  bye: { reason: 'shutdown' };
  settings: { settings: Settings };
  'work.summary': { work: WorkSummary };
  gpu: { gpu: GpuStatus };
  chip: { chip: View };
  work_item: { work_item: WorkItemView };
  'work_item.progress': WorkItemProgressEvent;
  'segments.delta': { topic: string; changes: SegmentDelta[] };
  take: { take: TakeView };
  engine: { engine: EngineView };
  incident: { incident: IncidentView };
  notice: NoticeEvent;
}

export type EventName = keyof EventPayloads;

/** A decoded SSE frame as a discriminated union. */
export type LiveEvent = {
  [K in EventName]: { type: K; data: EventPayloads[K] };
}[EventName];

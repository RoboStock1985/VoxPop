/**
 * Wire types for the VoxPop engine API v1 (docs/SPEC.md §6, §7).
 *
 * The UI's single source of truth for data shapes. The mock server in
 * ui/mock imports it type-only, so canned responses are checked against the
 * same contract. Keep it free of runtime code and DOM types: both tsconfigs
 * (browser and Node) compile it.
 *
 * Only what the shared client needs lives here. The views (WorkSummary,
 * TakeView, EngineView, ...) are added by the units that build their screens;
 * until then the event payloads carry them as opaque objects.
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

/** A view object whose fields the owning screen's unit types. */
export type View = Record<string, unknown>;

// ---------------------------------------------------------------------------
// Server-Sent Events (SPEC §7)
// ---------------------------------------------------------------------------

export interface HelloEvent {
  stream: { id: string; topics: string[]; resync: 'overflow' | null };
  state: View;
}

export interface WorkItemProgressEvent {
  id: string;
  state: string;
  progress: number | null;
  eta_s: number | null;
  wait: unknown;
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
  settings: { settings: View };
  'work.summary': { work: View };
  gpu: { gpu: View };
  work_item: { work_item: View };
  'work_item.progress': WorkItemProgressEvent;
  'segments.delta': { topic: string; changes: View[] };
  take: { take: View };
  engine: { engine: View };
  incident: { incident: View };
  notice: NoticeEvent;
}

export type EventName = keyof EventPayloads;

/** A decoded SSE frame as a discriminated union. */
export type LiveEvent = {
  [K in EventName]: { type: K; data: EventPayloads[K] };
}[EventName];

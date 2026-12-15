/**
 * The status chip's pure logic (SPEC 18.8): the UI's own `connecting` and
 * `offline` chips, which actions are shown, the accessible name and title,
 * the throttled announcement, and the duration wording of 18.8.4.
 * No React here, so the node tests run it.
 */
import type { ChipLike } from '../shell/title';

/** The chip object of 18.8.2, as far as the UI reads it. */
export interface ChipView extends ChipLike {
  eta_s?: number | null;
  since_at?: string | null;
}

/** No live stream for this long and the chip says "Can't reach the engine" (SPEC 18.8.1). */
export const OFFLINE_AFTER_MS = 10_000;
/** At most one announcement this often (SPEC 18.8.7). */
export const ANNOUNCE_GAP_MS = 5_000;

export const OFFLINE_DETAIL = "VoxPop lost its live link to the engine and is reconnecting. Nothing here is current until it's back.";

export const CONNECTING_CHIP: ChipView = { state: 'connecting', reason: null, tone: 'neutral', text: 'Connecting…', gpu_text: null, actions: [] };
export const OFFLINE_CHIP: ChipView = {
  state: 'offline',
  reason: null,
  tone: 'alert',
  text: "Can't reach the engine · retrying",
  detail: OFFLINE_DETAIL,
  gpu_text: null,
  actions: ['retry_now'],
};
/** Shown on an open link before the first state carries a chip. */
export const READY_CHIP: ChipView = { state: 'idle', reason: null, tone: 'neutral', text: 'Ready', gpu_text: null, actions: [] };

/**
 * The chip to show (18.8.1). While the link is not open the engine's last chip may
 * be stale and is ignored: `connecting`, then `offline` once `offline` is true.
 */
export function effectiveChip(linkOpen: boolean, offline: boolean, engineChip: ChipView | null | undefined): ChipView {
  if (!linkOpen) return offline ? OFFLINE_CHIP : CONNECTING_CHIP;
  return engineChip ?? READY_CHIP;
}

export type ActionKey =
  | 'pause'
  | 'resume'
  | 'cancel_run'
  | 'cancel_wait'
  | 'proceed_unproven'
  | 'keep_waiting'
  | 'stop_hung'
  | 'restart_help'
  | 'open_incident'
  | 'retry_now';

/** Labels of 18.8.5; `{app}` is filled in by `actionLabel`. */
const LABELS: Record<ActionKey, string> = {
  pause: 'Pause after this line',
  resume: 'Resume',
  cancel_run: 'Cancel run',
  cancel_wait: 'Stop waiting',
  proceed_unproven: 'Proceed while {app} is loaded (unproven)',
  keep_waiting: 'Keep waiting',
  stop_hung: 'Stop it (may need a WSL restart, which you run)',
  restart_help: 'How to restart WSL',
  open_incident: 'Open the incident note',
  retry_now: 'Retry now',
};

export function isKnownAction(key: string): key is ActionKey {
  return Object.prototype.hasOwnProperty.call(LABELS, key);
}

/** The chip's actions the UI knows, in the engine's order; an unknown key is not shown (SPEC 1.6). */
export function visibleActions(chip: Pick<ChipView, 'actions'>): ActionKey[] {
  const seen = new Set<string>();
  const out: ActionKey[] = [];
  for (const key of chip.actions ?? []) {
    if (typeof key !== 'string' || !isKnownAction(key) || seen.has(key)) continue;
    seen.add(key);
    out.push(key);
  }
  return out;
}

export function actionLabel(key: ActionKey, app?: string | null): string {
  return LABELS[key].replace('{app}', app && app.length > 0 ? app : 'the other app');
}

/** "{text}. {gpu_text}. Details" (SPEC 18.8.7); "GPU —" when the card isn't read. */
export function chipAccessibleName(chip: Pick<ChipView, 'text' | 'gpu_text'>): string {
  return `${chip.text}. ${chip.gpu_text ?? 'GPU —'}. Details`;
}

/** The full text for the `title` attribute: the headline and the GPU figure. */
export function chipTitle(chip: Pick<ChipView, 'text' | 'gpu_text'>): string {
  return `${chip.text} · ${chip.gpu_text ?? 'GPU —'}`;
}

/** `data-chip-*` hooks (SPEC 18.8.7). */
export function chipDataAttrs(chip: ChipView): { 'data-chip-state': string; 'data-chip-reason': string; 'data-chip-tone': string } {
  return { 'data-chip-state': chip.state, 'data-chip-reason': chip.reason ?? '', 'data-chip-tone': String(chip.tone) };
}

export type Dot = 'ring-neutral' | 'pulse' | 'ring-amber' | 'solid-fail';

/** The dot of 18.8.7; an unknown tone reads as neutral. */
export function dotFor(tone: string): Dot {
  if (tone === 'busy') return 'pulse';
  if (tone === 'waiting') return 'ring-amber';
  if (tone === 'alert') return 'solid-fail';
  return 'ring-neutral';
}

/**
 * Announces `text` when `state` or `reason` changes, at most once every 5 s with the
 * latest change winning; a change of figures or wording alone says nothing (18.8.7).
 * The first chip seen is the baseline and is not announced.
 */
export class Announcer {
  private key: string | null = null;
  private lastAt = Number.NEGATIVE_INFINITY;
  private pending: string | null = null;

  private readonly gapMs: number;

  constructor(gapMs: number = ANNOUNCE_GAP_MS) {
    this.gapMs = gapMs;
  }

  /** Feed the chip; returns the text to say now, or null (it may be said later, see `flush`). */
  offer(chip: Pick<ChipView, 'state' | 'reason' | 'text'>, now: number): string | null {
    const key = `${chip.state}|${chip.reason ?? ''}`;
    if (this.key === null) {
      this.key = key;
      return null;
    }
    if (key === this.key) return null;
    this.key = key;
    if (now - this.lastAt >= this.gapMs) {
      this.lastAt = now;
      this.pending = null;
      return chip.text;
    }
    this.pending = chip.text;
    return null;
  }

  /** Milliseconds until the held announcement may be said, or null when nothing is held. */
  delay(now: number): number | null {
    return this.pending === null ? null : Math.max(0, this.lastAt + this.gapMs - now);
  }

  /** Say the held announcement if its time has come. */
  flush(now: number): string | null {
    if (this.pending === null || now - this.lastAt < this.gapMs) return null;
    const text = this.pending;
    this.pending = null;
    this.lastAt = now;
    return text;
  }
}

// --- 18.8.4 durations ---

/** X of 18.8.4: "{m} min", "{h} h" or "{h} h {r} min", half up. */
function span(seconds: number): string {
  const m = Math.floor(seconds / 60 + 0.5);
  if (m < 60) return `${m} min`;
  let h = Math.floor(m / 60);
  let r = Math.floor((m % 60) / 10 + 0.5) * 10;
  if (r === 60) {
    h += 1;
    r = 0;
  }
  return r === 0 ? `${h} h` : `${h} h ${r} min`;
}

export function fmtAbout(seconds: number): string {
  return seconds < 60 ? 'under a minute' : `about ${span(seconds)}`;
}
export function fmtLeft(seconds: number): string {
  return seconds < 60 ? 'under a minute left' : `about ${span(seconds)} left`;
}
export function fmtFor(seconds: number): string {
  return seconds < 60 ? 'under a minute' : span(seconds);
}

/** Seconds from an ISO instant to `now`, or null when it can't be read. */
export function secondsSince(iso: string | null | undefined, now: number): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isFinite(t) ? Math.max(0, (now - t) / 1000) : null;
}

/** Idle-unload countdown "m:ss". */
export function fmtMss(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/** Memory: MiB to one-decimal GB (18.8.4). */
export function gb(mb: number): string {
  return `${(mb / 1024).toFixed(1)} GB`;
}

/** NQ placement in words (SPEC 16). */
export function nqPlacementWords(placement: string): string {
  return placement === 'gpu' ? 'On the GPU' : 'On the CPU, int8';
}

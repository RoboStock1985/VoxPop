/** Pure formatting helpers shared by every screen. */

export function clamp(value: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, value));
}

/** Round to a step (e.g. 0.5 s) without float noise. */
export function roundTo(value: number, step: number): number {
  const decimals = Math.max(0, (step.toString().split('.')[1] ?? '').length);
  return Number((Math.round(value / step) * step).toFixed(decimals));
}

/** Audio length: "4 s", "2.5 s", "1:30". */
export function fmtSeconds(seconds: number): string {
  if (!Number.isFinite(seconds)) return '—';
  if (seconds < 60) {
    const rounded = Math.round(seconds * 10) / 10;
    return `${Number.isInteger(rounded) ? rounded.toFixed(0) : rounded.toFixed(1)} s`;
  }
  return fmtClock(seconds);
}

/** Playback position: "0:07", "12:03". */
export function fmtClock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/** Remaining time: "~45 s", "~3 min", "~1 h 12 min". */
export function fmtEta(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '';
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `~${s} s`;
  const minutes = Math.round(s / 60);
  if (minutes < 60) return `~${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `~${h} h ${m} min` : `~${h} h`;
}

/** Countdown "m:ss" (or "h:mm:ss" for long ones). */
export function fmtCountdown(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const rest = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${rest}` : `${m}:${rest}`;
}

/** Megabytes to "7.6" (GB, one decimal). */
export function fmtGb(mb: number, digits = 1): string {
  return (mb / 1024).toFixed(digits);
}

export function fmtBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function fmtDb(db: number | null | undefined): string {
  if (db === null || db === undefined || !Number.isFinite(db)) return '—';
  return `${db.toFixed(1)} dB`;
}

/** Milliseconds since epoch for an ISO-8601 timestamp, or null. */
export function parseTime(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isNaN(t) ? null : t;
}

export function fmtRelative(iso: string | null | undefined, now: number = Date.now()): string {
  const t = parseTime(iso);
  if (t === null) return '—';
  const diff = Math.max(0, now - t) / 1000;
  if (diff < 45) return 'just now';
  if (diff < 3600) return `${Math.round(diff / 60)} min ago`;
  if (diff < 86_400) return `${Math.round(diff / 3600)} h ago`;
  if (diff < 2 * 86_400) return 'yesterday';
  return new Date(t).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

export function fmtDateTime(iso: string | null | undefined): string {
  const t = parseTime(iso);
  if (t === null) return '—';
  return new Date(t).toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** Local clock time "14:32:05" for log entries (ms since epoch). */
export function fmtTimeOfDay(ms: number): string {
  return new Date(ms).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

export function wordCount(text: string): number {
  const trimmed = text.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** Last path segment of a Windows or POSIX path. */
export function baseName(path: string): string {
  const parts = path.split(/[\\/]/);
  return parts[parts.length - 1] ?? path;
}

/** A random base seed in the 31-bit range. */
export function randomSeed(): number {
  const buf = new Uint32Array(1);
  crypto.getRandomValues(buf);
  return (buf[0] ?? 0) & 0x7fffffff;
}

export const MAX_SEED = 0x7fffffff;

/**
 * Timecode (SPEC 18.7.1): "m:ss" below an hour, "h:mm:ss" from one hour;
 * with `tenths`, "0:04.2". Truncates (a clock never runs ahead of the audio).
 */
export function fmtTimecode(seconds: number, tenths = false): string {
  if (!Number.isFinite(seconds)) return '—';
  const total = Math.max(0, Math.floor(seconds * 10 + 1e-6));
  const whole = Math.floor(total / 10);
  const h = Math.floor(whole / 3600);
  const m = Math.floor((whole % 3600) / 60);
  const s = String(whole % 60).padStart(2, '0');
  const frac = tenths ? `.${total % 10}` : '';
  return h ? `${h}:${String(m).padStart(2, '0')}:${s}${frac}` : `${m}:${s}${frac}`;
}

/** Counts with comma thousands separators: "1,840" (SPEC 18.8.4). */
export function fmtCount(n: number): string {
  return Math.round(n).toLocaleString('en-US');
}

/**
 * Window title from the status chip (SPEC 18.6.3) and the hash routes
 * (SPEC 18.6.2). Pure functions, so the node tests can check them.
 */

export type ChipTone = 'neutral' | 'busy' | 'waiting' | 'alert';

/** The part of the §18.8.2 chip object the shell reads. */
export interface ChipLike {
  state: string;
  reason?: string | null;
  tone: ChipTone | string;
  text: string;
  detail?: string | null;
  gpu_text?: string | null;
  progress?: { done: number; total: number } | null;
  actions?: readonly string[];
}

export const APP_TITLE = 'VoxPop';

/** `document.title` for the chip: alert, then working progress, then paused, else the bare name. */
export function windowTitle(chip: ChipLike | null | undefined): string {
  if (!chip) return APP_TITLE;
  if (chip.tone === 'alert') return `Needs you · ${APP_TITLE}`;
  if (chip.state === 'working' && chip.progress && chip.progress.total > 0) {
    const pct = Math.floor((chip.progress.done / chip.progress.total) * 100);
    return `${Math.min(100, Math.max(0, pct))}% · ${APP_TITLE}`;
  }
  if (chip.state === 'paused') return `Paused · ${APP_TITLE}`;
  return APP_TITLE;
}

export type RoomId = 'booth' | 'voices' | 'projects' | 'lab';
export const ROOM_IDS: readonly RoomId[] = ['booth', 'voices', 'projects', 'lab'];
export const DEFAULT_ROOM: RoomId = 'booth';

/** `#/voices` -> 'voices'. A missing or unknown hash (including the launcher's `#k=`) is the Booth. */
export function roomFromHash(hash: string): RoomId {
  const m = /^#\/([a-z]+)\/?$/.exec(hash);
  const id = m?.[1] as RoomId | undefined;
  return id && ROOM_IDS.includes(id) ? id : DEFAULT_ROOM;
}

export function hashForRoom(room: RoomId): string {
  return `#/${room}`;
}

/** Next tab index for an arrow/Home/End key (wrapping), or null for other keys. */
export function nextTabIndex(key: string, index: number, count: number): number | null {
  if (count === 0) return null;
  switch (key) {
    case 'ArrowRight':
      return (index + 1) % count;
    case 'ArrowLeft':
      return (index - 1 + count) % count;
    case 'Home':
      return 0;
    case 'End':
      return count - 1;
    default:
      return null;
  }
}

/** The unseen-error count on the Messages button: 9+ above nine. */
export function unseenLabel(n: number): string {
  return n > 9 ? '9+' : String(n);
}

/**
 * The Booth's lines, their takes and the interactive work items, keyed by id
 * (SPEC §6.9, §7). Loaded with GET /api/v1/booth/segments and kept live by the
 * SSE `segments.delta`, `take`, `work_item` and `work_item.progress` events.
 *
 * Live events win over REST replies. A reply
 * is a snapshot taken while its request ran, and an event for the same record
 * can overtake it: a fast fake line may already be done when the POST reply is
 * read, and applying the reply then would show it "queued" for good. So take
 * `liveMark()` before sending a request and pass it to the reply appliers; a
 * record that an event touched after the mark is left as the event set it.
 * Deltas are also ordered by `updated_at`: an older one is ignored (SPEC §7.2).
 */
import { create } from 'zustand';
import { api } from '../api/client';
import type { PerformBody, SegmentDelta, SegmentView, TakeView, WorkItemView } from '../api/types';
import { onLiveEvent, onResync, setTopics } from './live';
import { reportError } from './toasts';

let liveSeq = 0;
/** Record id (segment, take or work item) -> `liveSeq` of the last SSE update applied to it. */
const lastLive = new Map<string, number>();

/** The current position in the stream of live updates (read it before sending a request). */
export function liveMark(): number {
  return liveSeq;
}

function touch(id: string): void {
  liveSeq += 1;
  lastLive.set(id, liveSeq);
}

function newerLive(id: string, mark: number): boolean {
  return (lastLive.get(id) ?? -1) > mark;
}

const MAX_WORK_ITEMS = 100;
const PAGE = 50;

function newestFirst(a: SegmentView, b: SegmentView): number {
  return a.created_at < b.created_at ? 1 : a.created_at > b.created_at ? -1 : a.id < b.id ? 1 : -1;
}

function takesNewestFirst(a: TakeView, b: TakeView): number {
  return a.created_at < b.created_at ? 1 : a.created_at > b.created_at ? -1 : a.id < b.id ? 1 : -1;
}

function putTake(list: TakeView[], take: TakeView): TakeView[] {
  const rest = list.filter((t) => t.id !== take.id);
  return [...rest, take].sort(takesNewestFirst);
}

function pruneWorkItems(items: Record<string, WorkItemView>): Record<string, WorkItemView> {
  const ids = Object.keys(items);
  if (ids.length <= MAX_WORK_ITEMS) return items;
  const finished = ids.filter((id) => items[id]?.finished_at).sort((a, b) => (items[a]!.finished_at! < items[b]!.finished_at! ? -1 : 1));
  const next = { ...items };
  for (const id of finished.slice(0, ids.length - MAX_WORK_ITEMS)) delete next[id];
  return next;
}

export interface BoothState {
  byId: Record<string, SegmentView>;
  /** Segment ids, newest first. */
  order: string[];
  takes: Record<string, TakeView[]>;
  workItems: Record<string, WorkItemView>;
  loaded: boolean;
  /** Why the lines could not be loaded (the Booth shows it with a retry). */
  loadError: string | null;
  nextCursor: string | null;
  total: number;

  /** From a `segments.delta`: always applied unless older than what we hold. */
  applyDelta: (d: SegmentDelta) => boolean;
  /** From a `take` event. */
  upsertTake: (t: TakeView) => void;
  /** From a `work_item` event. */
  upsertWorkItem: (w: WorkItemView) => void;
  /** From a `work_item.progress` event. */
  applyProgress: (p: { id: string; state: string; progress: number | null; eta_s: number | null; wait: WorkItemView['wait'] }) => void;
  /** From a REST reply: dropped when an event for that line arrived after `mark`. */
  fromReply: (segment: SegmentView, workItem: WorkItemView | null, mark: number) => void;
  /** Replace the first page; lines an event touched after `mark` are kept as the events left them. */
  setPage: (segments: SegmentView[], nextCursor: string | null, total: number, mark: number, append?: boolean) => void;
  setTakes: (segmentId: string, takes: TakeView[], mark: number) => void;
}

export const useBooth = create<BoothState>()((set, get) => ({
  byId: {},
  order: [],
  takes: {},
  workItems: {},
  loaded: false,
  loadError: null,
  nextCursor: null,
  total: 0,

  applyDelta: (d) => {
    const cur = get().byId[d.id];
    if (!cur) return false;
    if (d.updated_at < cur.updated_at) return true; // older than what we hold: ignore, but the line is known
    touch(d.id);
    set((s) => ({
      byId: {
        ...s.byId,
        [d.id]: {
          ...cur,
          state: d.state,
          circled_take_id: d.circled_take_id,
          nq_verdict: d.nq_verdict,
          attempts: d.attempts,
          take_count: d.take_count,
          last_error: d.last_error,
          text_rev: d.text_rev,
          updated_at: d.updated_at,
        },
      },
    }));
    return true;
  },

  upsertTake: (t) => {
    touch(t.id);
    set((s) => ({ takes: { ...s.takes, [t.segment_id]: putTake(s.takes[t.segment_id] ?? [], t) } }));
  },

  upsertWorkItem: (w) => {
    touch(w.id);
    set((s) => ({ workItems: pruneWorkItems({ ...s.workItems, [w.id]: w }) }));
  },

  applyProgress: (p) => {
    const cur = get().workItems[p.id];
    if (!cur || cur.finished_at) return; // unknown item, or progress that trails its final state
    touch(p.id);
    set((s) => ({ workItems: { ...s.workItems, [p.id]: { ...cur, state: p.state, progress: p.progress, eta_s: p.eta_s, wait: p.wait } } }));
  },

  fromReply: (segment, workItem, mark) => {
    set((s) => {
      const next: Partial<BoothState> = {};
      // A line the store has never seen has had no applicable delta, so the reply is all there is.
      if (!s.byId[segment.id] || !newerLive(segment.id, mark)) {
        next.byId = { ...s.byId, [segment.id]: segment };
        next.order = s.order.includes(segment.id) ? s.order : [segment.id, ...s.order].sort((a, b) => newestFirst((next.byId ?? s.byId)[a]!, (next.byId ?? s.byId)[b]!));
      }
      if (workItem && (!s.workItems[workItem.id] || !newerLive(workItem.id, mark))) {
        next.workItems = pruneWorkItems({ ...s.workItems, [workItem.id]: workItem });
      }
      return next;
    });
  },

  setPage: (segments, nextCursor, total, mark, append = false) => {
    set((s) => {
      const byId = { ...s.byId };
      for (const seg of segments) {
        if (byId[seg.id] && newerLive(seg.id, mark)) continue;
        byId[seg.id] = seg;
      }
      const ids = new Set(append ? s.order : []);
      for (const seg of segments) ids.add(seg.id);
      // A refresh keeps lines that are newer than the page (just performed) and any an event added.
      if (!append) for (const id of s.order) if (newerLive(id, mark) || !s.loaded) ids.add(id);
      const order = [...ids].filter((id) => byId[id]).sort((a, b) => newestFirst(byId[a]!, byId[b]!));
      return { byId, order, loaded: true, loadError: null, nextCursor, total };
    });
  },

  setTakes: (segmentId, takes, mark) => {
    set((s) => {
      const held = s.takes[segmentId] ?? [];
      const keep = held.filter((t) => newerLive(t.id, mark));
      const merged = takes.filter((t) => !keep.some((k) => k.id === t.id)).concat(keep);
      return { takes: { ...s.takes, [segmentId]: merged.sort(takesNewestFirst) } };
    });
  },
}));

/** GET /api/v1/booth/segments: the newest page. */
export async function loadBooth(): Promise<void> {
  const mark = liveMark();
  try {
    const page = await api.boothSegments({ limit: PAGE });
    useBooth.getState().setPage(page.items, page.next_cursor, page.total, mark);
  } catch (err) {
    useBooth.setState({ loadError: err instanceof Error ? err.message : String(err) });
    throw err;
  }
}

/** The next older page, when there is one. */
export async function loadMoreBooth(): Promise<void> {
  const cursor = useBooth.getState().nextCursor;
  if (!cursor) return;
  const mark = liveMark();
  const page = await api.boothSegments({ limit: PAGE, cursor });
  useBooth.getState().setPage(page.items, page.next_cursor, page.total, mark, true);
}

/** GET /api/v1/segments/{id}/takes into the store. */
export async function loadTakes(segmentId: string): Promise<void> {
  const mark = liveMark();
  const page = await api.segmentTakes(segmentId, { limit: PAGE });
  useBooth.getState().setTakes(segmentId, page.items, mark);
}

/** POST /api/v1/booth/segments; the reply is applied under the `liveMark` guard. */
export async function performLine(body: PerformBody): Promise<{ segment: SegmentView; work_item: WorkItemView }> {
  const mark = liveMark();
  const reply = await api.perform(body);
  useBooth.getState().fromReply(reply.segment, reply.work_item, mark);
  return reply;
}

/** POST /api/v1/work-items/{id}/cancel. */
export async function cancelWorkItem(id: string): Promise<void> {
  const mark = liveMark();
  const item = await api.cancelWorkItem(id);
  const cur = useBooth.getState().workItems[id];
  if (!cur || !newerLive(id, mark)) useBooth.setState((s) => ({ workItems: { ...s.workItems, [id]: item } }));
}

const fetching = new Set<string>();

/** A delta for a line we never loaded (made elsewhere): read it once. */
function adoptUnknown(id: string): void {
  if (fetching.has(id)) return;
  fetching.add(id);
  const mark = liveMark();
  api
    .segment(id)
    .then((seg) => useBooth.getState().fromReply(seg, null, mark))
    .catch((err) => reportError(err, 'Could not read a new line'))
    .finally(() => fetching.delete(id));
}

/** After a reconnect: re-read the lines on screen and the takes already loaded. */
async function refresh(): Promise<void> {
  const loadedTakes = Object.keys(useBooth.getState().takes);
  await Promise.all([loadBooth(), ...loadedTakes.map((id) => loadTakes(id))]);
}

let disposer: (() => void) | null = null;

/**
 * Subscribe the store to the live link and the `booth` topic. Idempotent;
 * returns a function that undoes it. Call once at start-up, after bootstrap.
 */
export function initBooth(): () => void {
  if (disposer) return disposer;
  setTopics(['booth']);
  const offs = [
    onLiveEvent('segments.delta', (e) => {
      for (const d of e.data.changes) if (!useBooth.getState().applyDelta(d)) adoptUnknown(d.id);
    }),
    onLiveEvent('take', (e) => useBooth.getState().upsertTake(e.data.take)),
    onLiveEvent('work_item', (e) => useBooth.getState().upsertWorkItem(e.data.work_item)),
    onLiveEvent('work_item.progress', (e) => useBooth.getState().applyProgress(e.data)),
    onResync(refresh),
  ];
  const self = (): void => {
    for (const off of offs) off();
    disposer = null;
  };
  disposer = self;
  return self;
}

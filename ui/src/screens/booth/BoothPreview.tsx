/**
 * The M0 Booth preview (SPEC §18.6.6): pick an engine and voice, type a line,
 * Perform, and see the takes (newest first) with their state, verdict, length,
 * play, cancel and details. Audio goes through the shared player, which streams
 * the take's FLAC as "take (unmastered)" (§6.10).
 */
import { useEffect, useMemo, useState } from 'react';
import { VerdictBadge, type Verdict } from '../../kit/Badge';
import { Button } from '../../kit/Button';
import { EmptyState } from '../../kit/EmptyState';
import { Field } from '../../kit/Field';
import { codePointCount, Select, TextArea } from '../../kit/fields';
import { PopoverButton } from '../../kit/Overlay';
import { PlayButton } from '../../kit/PlayButton';
import { Timecode } from '../../kit/Timecode';
import { installShortcuts } from '../../lib/keyboard';
import { useAction } from '../../lib/useAction';
import { play, toggle, usePlayer } from '../../audio/player';
import type { EngineView, TakeView, WorkItemView } from '../../api/types';
import { cancelWorkItem, initBooth, loadBooth, loadTakes, performLine, useBooth } from '../../state/booth';
import { useServer } from '../../state/server';

/** The parity engine's per-call limit when the engine reports none (SPEC §15). */
export const DEFAULT_LIMIT = 350;

export interface Row {
  key: string;
  takeId: string | null;
  take: TakeView | null;
  item: WorkItemView | null;
  n: number;
}

type Status = { text: string; fail: boolean } | null;

const WAITING = new Set(['queued', 'waiting', 'pending', 'waiting_gpu']);
const PERFORMING = new Set(['running', 'rendering', 'performing']);
const DONE = new Set(['done', 'succeeded', 'finished', 'complete', 'completed']);

/** Words for a work item's state (§12); nothing once it is done. */
export function statusOf(item: WorkItemView | null): Status {
  if (!item) return null;
  const s = item.state;
  if (DONE.has(s)) return null;
  if (WAITING.has(s)) return { text: 'Waiting', fail: false };
  if (PERFORMING.has(s)) return { text: 'Performing', fail: false };
  if (s === 'checking') return { text: 'Checking', fail: false };
  if (s === 'cancelled' || s === 'canceled') return { text: 'Cancelled', fail: false };
  if (s === 'failed' || s === 'error') return { text: `Failed: ${item.error?.message ?? 'unknown reason'}`, fail: true };
  return { text: s, fail: false };
}

export function verdictOf(v: string | undefined): Verdict {
  return v === 'pass' || v === 'listen' || v === 'retry' || v === 'not_measurable' ? v : 'not_run';
}

/** The text counted and sent: NFC (§1.4.1). */
export function nfc(text: string): string {
  return text.normalize('NFC');
}

/** Rows newest first: every take, plus lines whose work has no take yet. */
export function buildRows(
  order: string[],
  takes: Record<string, TakeView[]>,
  workItems: Record<string, WorkItemView>,
  segments: Record<string, { space: string }>,
): Row[] {
  const items = Object.values(workItems);
  const rows: Row[] = [];
  for (const segId of order) {
    if (segments[segId]?.space !== 'booth') continue;
    const segTakes = takes[segId] ?? [];
    const taken = new Set(segTakes.map((t) => t.work_item_id));
    for (const t of segTakes) {
      rows.push({ key: t.id, takeId: t.id, take: t, item: t.work_item_id ? (workItems[t.work_item_id] ?? null) : null, n: 0 });
    }
    for (const w of items) {
      if (w.segment_id === segId && w.kind === 'generate' && !taken.has(w.id) && !w.take_id) {
        rows.push({ key: w.id, takeId: null, take: null, item: w, n: 0 });
      }
    }
  }
  // Number oldest first, display newest first.
  const total = rows.length;
  rows.forEach((r, i) => {
    r.n = total - i;
  });
  return rows;
}

function enginesWithVoices(engines: EngineView[]): EngineView[] {
  return engines.filter((e) => e.installed && e.presets.length > 0);
}

function Details({ take }: { take: TakeView }) {
  const rev = take.model_rev ? take.model_rev.slice(0, 8) : 'none';
  const voice = (take.voice as { preset?: string; voice_id?: string } | null)?.preset ?? (take.voice as { voice_id?: string } | null)?.voice_id ?? 'none'; // the engine sends null for a take made without a recorded voice
  const lines: [string, string][] = [
    ['Engine', take.engine_key],
    ['Model', `${take.model_key} (${rev})`],
    ['Voice', voice],
    ['Seed', take.seed === null ? 'none' : String(take.seed)],
    ['Device', take.device ?? 'none'],
    ['Precision', take.precision ?? 'none'],
    ['Environment lock', take.env_lock_sha256 ? take.env_lock_sha256.slice(0, 12) : 'none'],
    ['Recipe', take.passes.length ? take.passes.map((p) => `${p.name} ${p.version}`).join(', ') : 'none'],
    ['Audio', `${take.audio_format.toUpperCase()}, ${take.sample_rate} Hz, ${take.duration_s.toFixed(1)} s`],
    ['NQ judge', take.nq.judge_id ?? 'none'],
    ['NQ verdict', take.nq.verdict],
    ['NQ reason', take.nq.reason ?? 'none'],
  ];
  return (
    <dl className="grid w-80 grid-cols-[auto_1fr] gap-x-3 gap-y-1 p-2 text-xs">
      {lines.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-ink-3">{k}</dt>
          <dd className="break-words font-mono text-ink">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function TakeRow({ row, selected, onSelect }: { row: Row; selected: boolean; onSelect: () => void }) {
  const player = usePlayer();
  const { take, item } = row;
  const playing = take !== null && player.takeId === take.id && player.playing;
  const status = statusOf(item);
  const active = item !== null && (WAITING.has(item.state) || PERFORMING.has(item.state));
  const [cancel, cancelling] = useAction(() => cancelWorkItem(item!.id), 'Cannot cancel');
  const verdict = verdictOf(take?.nq.verdict);
  const fill = playing ? 'bg-teal-wash' : selected ? 'bg-amber-wash' : '';
  return (
    <li
      data-take-id={take?.id ?? ''}
      data-take-status={item?.state ?? (take ? 'done' : '')}
      data-nq-verdict={take ? verdict : 'not_run'}
      aria-current={selected ? 'true' : undefined}
      onClick={onSelect}
      className={`flex flex-wrap items-center gap-3 rounded-md border border-line px-3 py-2 ${fill}`}
    >
      <span className="w-16 text-sm font-medium">Take {row.n}</span>
      <span className={`min-w-24 text-sm ${status?.fail ? 'text-fail' : 'text-ink-2'}`}>{status?.text ?? ''}</span>
      <VerdictBadge verdict={verdict} title={take?.nq.reason ?? undefined} />
      <span className="w-14 text-sm">{take ? <Timecode seconds={take.duration_s} tenths /> : null}</span>
      <div className="ml-auto flex items-center gap-2">
        {take ? (
          <PlayButton what={`take ${row.n} (unmastered)`} playing={playing} onToggle={() => toggle(take.id)} disabled={take.audio_state === 'missing'} />
        ) : null}
        {active ? (
          <Button size="sm" busy={cancelling} onClick={() => void cancel()}>
            Cancel
          </Button>
        ) : null}
        {take ? (
          <PopoverButton label="Details" size="sm">
            {() => <Details take={take} />}
          </PopoverButton>
        ) : null}
      </div>
    </li>
  );
}

export function BoothPreview() {
  const engines = useServer((s) => s.engines);
  const order = useBooth((s) => s.order);
  const byId = useBooth((s) => s.byId);
  const takes = useBooth((s) => s.takes);
  const workItems = useBooth((s) => s.workItems);
  const withVoices = useMemo(() => enginesWithVoices(engines), [engines]);

  const [engineKey, setEngineKey] = useState('');
  const [voiceKey, setVoiceKey] = useState('');
  const [text, setText] = useState('');
  const [refusal, setRefusal] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  const engine = withVoices.find((e) => e.key === engineKey) ?? withVoices[0] ?? null;
  const voice = engine?.presets.find((p) => p.key === voiceKey) ?? engine?.presets[0] ?? null;
  const model = engine?.models.find((m) => m.default) ?? engine?.models[0] ?? null;
  const limit = model?.max_chars ?? DEFAULT_LIMIT;
  const clean = nfc(text);
  const count = codePointCount(clean);
  const over = count > limit;
  const empty = clean.trim().length === 0;

  useEffect(() => {
    const off = initBooth();
    loadBooth().catch(() => undefined); // loadError is on the store; the list just stays empty
    return off;
  }, []);

  // Read the takes of lines that have some but none loaded yet.
  useEffect(() => {
    for (const id of order) {
      if ((byId[id]?.take_count ?? 0) > 0 && !(id in takes)) void loadTakes(id).catch(() => undefined);
    }
  }, [order, byId, takes]);

  // A take arriving through a delta without a take event: refresh when counts differ.
  useEffect(() => {
    for (const id of order) {
      const seg = byId[id];
      if (seg && id in takes && seg.take_count > (takes[id]?.length ?? 0)) void loadTakes(id).catch(() => undefined);
    }
  }, [order, byId, takes]);

  const rows = useMemo(() => buildRows(order, takes, workItems, byId), [order, takes, workItems, byId]);

  const disabledReason = !engine || !voice ? 'No voice to perform with' : empty ? 'Type a line first' : over ? `The line is over the limit of ${limit} characters` : undefined;

  const [perform, performing] = useAction(async () => {
    if (!engine || !voice || disabledReason) return;
    setRefusal(null);
    try {
      await performLine({ text: clean, engine_key: engine.key, voice: { preset: voice.key }, model_key: model?.key ?? null });
    } catch (err) {
      setRefusal(err instanceof Error ? err.message : String(err));
    }
  }, 'Cannot perform');

  // Keys (SPEC §18.10.3): Ctrl+Enter performs, Space plays, J/K move through takes.
  const rowsRef = useMemo(() => ({ rows, selected, perform, disabled: disabledReason }), [rows, selected, perform, disabledReason]);
  useEffect(
    () =>
      installShortcuts({
        perform: () => {
          if (rowsRef.disabled) return false;
          void rowsRef.perform();
          return true;
        },
        playPause: () => {
          const take = rowsRef.rows.find((r) => r.takeId === rowsRef.selected)?.take ?? rowsRef.rows.find((r) => r.take)?.take;
          if (!take) return false;
          setSelected(take.id);
          toggle(take.id);
          return true;
        },
        nextTake: () => step(1),
        prevTake: () => step(-1),
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rowsRef],
  );
  function step(dir: 1 | -1): boolean {
    const list = rowsRef.rows.filter((r) => r.takeId);
    if (!list.length) return false;
    const i = list.findIndex((r) => r.takeId === rowsRef.selected);
    const next = list[Math.min(list.length - 1, Math.max(0, i < 0 ? 0 : i + dir))]!;
    setSelected(next.takeId);
    void play(next.takeId!);
    return true;
  }

  if (withVoices.length === 0) {
    return <EmptyState icon="mic" title="No voices yet" line="The first voice can be added in M1." />;
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4 p-6">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Engine">
          <Select
            value={engine?.key ?? ''}
            onChange={(e) => {
              setEngineKey(e.currentTarget.value);
              setVoiceKey('');
            }}
          >
            {withVoices.map((e) => (
              <option key={e.key} value={e.key}>
                {e.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Voice">
          <Select value={voice?.key ?? ''} onChange={(e) => setVoiceKey(e.currentTarget.value)}>
            {engine?.presets.map((p) => (
              <option key={p.key} value={p.key}>
                {p.label}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field
        label="Line"
        error={refusal ?? undefined}
        aside={
          <span className={`text-xs tabular-nums ${over ? 'text-fail' : 'text-ink-3'}`} data-over={over || undefined}>
            {count} / {limit}
          </span>
        }
      >
        <TextArea value={text} onChange={(e) => setText(e.currentTarget.value)} aria-invalid={over || undefined} rows={3} />
      </Field>
      <div>
        <Button variant="primary" busy={performing} disabled={Boolean(disabledReason)} title={disabledReason} shortcut="Control+Enter" onClick={() => void perform()}>
          Perform
        </Button>
      </div>
      <ul className="flex flex-col gap-2" aria-label="Takes">
        {rows.map((row) => (
          <TakeRow key={row.key} row={row} selected={row.takeId !== null && row.takeId === selected} onSelect={() => setSelected(row.takeId)} />
        ))}
      </ul>
    </div>
  );
}

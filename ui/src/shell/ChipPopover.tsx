/**
 * The chip's popover body (SPEC 18.8.6): headline, Needs you, Work, GPU memory,
 * GPU lease, Checker, Last incident, Footer. It shows the status snapshot as the
 * stores keep it live and derives no state of its own. Spend arrives with M2/M4b.
 */
import { useEffect, useState, type ReactNode } from 'react';
import { ApiError, api } from '../api/client';
import type { GpuStatus, IncidentView, WorkSummary } from '../api/types';
import { Button } from '../kit/Button';
import { Meter } from '../kit/Meter';
import { ProgressBar } from '../kit/Progress';
import { confirm } from '../kit/Overlay';
import {
  actionLabel,
  dotFor,
  fmtFor,
  fmtLeft,
  fmtMss,
  gb,
  nqPlacementWords,
  secondsSince,
  visibleActions,
  type ActionKey,
  type ChipView,
} from '../lib/chip';
import { fmtCount } from '../lib/format';
import { startLive, stopLive } from '../state/live';
import { useServer } from '../state/server';
import { reportError } from '../state/toasts';
import { useUi } from '../state/ui';

const DOT: Record<string, string> = {
  'ring-neutral': 'border border-ink-3',
  pulse: 'bg-amber reduced:[animation:none]',
  'ring-amber': 'border border-amber',
  'solid-fail': 'bg-fail',
};

export function ChipDot({ tone }: { tone: string }) {
  const dot = dotFor(tone);
  return (
    <>
      {dot === 'pulse' ? <style>{'@keyframes vp-chip-pulse{from{opacity:1}to{opacity:.45}}'}</style> : null}
      <span
        aria-hidden="true"
        className={`inline-block size-2 shrink-0 rounded-full ${DOT[dot]}`}
        style={dot === 'pulse' ? { animation: 'vp-chip-pulse var(--vp-dur-pulse) ease-in-out infinite alternate' } : undefined}
      />
    </>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-1.5 border-t border-line px-3 py-2.5 first:border-t-0">
      <h3 className="text-xs font-semibold tracking-wide text-ink-2 uppercase">{title}</h3>
      {children}
    </section>
  );
}

/** First app the guard found, for the `{app}` of an action. */
function guardApp(gpu: GpuStatus | null): { app: string; vram_mb: number | null } | null {
  const a = gpu?.guard.apps[0];
  return a ? { app: a.label || a.app, vram_mb: a.vram_mb } : null;
}

async function runAction(key: ActionKey, chip: ChipView, gpu: GpuStatus | null, work: WorkSummary | null): Promise<void> {
  try {
    switch (key) {
      case 'retry_now':
        stopLive();
        startLive();
        return;
      case 'pause':
        await api.pauseQueue();
        return;
      case 'resume': {
        const breaker = chip.reason === 'breaker';
        if (breaker) {
          const ok = await confirm({
            title: 'Resume GPU work?',
            body: 'There were recent GPU errors. A test line runs first.',
            confirmLabel: 'Resume',
            cancelLabel: 'Stay paused',
          });
          if (!ok) return;
          await api.resumeGpuLane();
        } else {
          await api.resumeQueue();
        }
        return;
      }
      case 'cancel_wait':
        // Withdrawing the waiting work sends it back to the queue, paused (18.8.5).
        await api.pauseQueue();
        return;
      case 'proceed_unproven': {
        const g = guardApp(gpu);
        if (!g) return;
        const ok = await confirm({
          title: `Start beside ${g.app}?`,
          body: `${g.app} keeps ${g.vram_mb === null ? 'some' : gb(g.vram_mb)} on the GPU. Starting a model beside another app's is unproven here and may crash both. This lowers the risk but can't remove it. VoxPop remembers this for ${g.app}.`,
          confirmLabel: 'Proceed',
          cancelLabel: 'Keep waiting',
          tone: 'danger',
        });
        if (!ok) return;
        const first = gpu?.guard.apps[0];
        if (first) await api.decideGuard(first.app, 'proceed_unproven');
        return;
      }
      case 'keep_waiting':
      case 'stop_hung': {
        const host = gpu?.lease.holder?.host_key ?? gpu?.hosts.find((h) => h.bound_s !== null)?.host_key ?? gpu?.hosts[0]?.host_key;
        if (!host) return;
        if (key === 'stop_hung') {
          const ok = await confirm({
            title: `Stop ${host}?`,
            body: "It's stuck inside a GPU call. Stopping it may leave the GPU needing a WSL restart, which you run.",
            confirmLabel: 'Stop it',
            cancelLabel: 'Keep waiting',
            tone: 'danger',
          });
          if (!ok) return;
        }
        await api.decideHost(host, key === 'stop_hung' ? 'stop' : 'keep_waiting');
        return;
      }
      case 'open_incident': {
        const id = gpu?.incidents.last_id;
        if (id) await api.revealIncident(id);
        return;
      }
      case 'cancel_run':
        // M1b: runs arrive with Projects; nothing in this build can be cancelled this way.
        void work;
        return;
      case 'restart_help':
        return;
    }
  } catch (err) {
    reportError(err instanceof ApiError ? err : err, 'That did not work');
  }
}

function Steps() {
  return (
    <ol className="list-decimal pl-5 text-sm text-ink-2">
      <li>Close the other apps that run in WSL.</li>
      <li>
        In PowerShell, run <code className="text-ink">wsl --shutdown</code>.
      </li>
      <li>Start VoxPop from its desktop icon.</li>
    </ol>
  );
}

function NeedsYou({ chip, gpu, work, now }: { chip: ChipView; gpu: GpuStatus | null; work: WorkSummary | null; now: number }) {
  const [help, setHelp] = useState(false);
  const actions = visibleActions(chip);
  const holder = gpu?.lease.holder;
  const held = secondsSince(holder?.since ?? gpu?.lease.since, now);
  const app = guardApp(gpu)?.app ?? null;
  return (
    <Block title="Needs you">
      {chip.detail ? <p className="text-sm text-ink-2">{chip.detail}</p> : null}
      {chip.reason === 'lease' && holder ? (
        <p className="text-sm text-ink-2">
          {holder.app}
          {holder.purpose ? `, ${holder.purpose}` : ''}
          {holder.pid !== null ? `, pid ${holder.pid}` : ''}
          {held !== null ? `, held for ${fmtFor(held)}` : ''}
          {chip.since_at ? `, VoxPop has waited ${fmtFor(secondsSince(chip.since_at, now) ?? 0)}` : ''}
        </p>
      ) : null}
      {chip.reason === 'foreign_app' && gpu ? (
        <ul className="text-sm text-ink-2">
          {gpu.guard.apps.map((a) => (
            <li key={a.app}>
              {a.label || a.app}
              {a.vram_mb !== null ? `, ${gb(a.vram_mb)} on the GPU` : ''}
            </li>
          ))}
        </ul>
      ) : null}
      {actions.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {actions.map((key, i) => (
            <Button
              key={key}
              size="sm"
              variant={i === 0 ? 'primary' : 'secondary'}
              onClick={() => (key === 'restart_help' ? setHelp((v) => !v) : void runAction(key, chip, gpu, work))}
            >
              {actionLabel(key, app)}
            </Button>
          ))}
        </div>
      ) : null}
      {help ? <Steps /> : null}
    </Block>
  );
}

function WorkBlock({ work, now }: { work: WorkSummary; now: number }) {
  void now;
  const gpuLane = work.lanes.find((l) => l.lane === 'gpu');
  const cpuLane = work.lanes.find((l) => l.lane === 'cpu');
  return (
    <Block title="Work">
      {gpuLane ? (
        <div className="flex flex-col gap-1 text-sm">
          <span>
            GPU lane: {gpuLane.state}
            {gpuLane.queued > 0 ? `, ${fmtCount(gpuLane.queued)} queued` : ''}
            {gpuLane.eta_s !== null ? `, ${fmtLeft(gpuLane.eta_s)}` : ''}
          </span>
          {gpuLane.active_item_ids.length > 0 ? <ProgressBar label="GPU lane" /> : null}
        </div>
      ) : null}
      {work.counts.waiting > 0 ? <span className="text-sm text-ink-2">{fmtCount(work.counts.waiting)} waiting</span> : null}
      {cpuLane && (cpuLane.queued > 0 || cpuLane.active_item_ids.length > 0) ? (
        <span className="text-sm">CPU lane: {cpuLane.state}{cpuLane.queued > 0 ? `, ${fmtCount(cpuLane.queued)} queued` : ''}</span>
      ) : null}
    </Block>
  );
}

function MemoryBlock({ gpu, now }: { gpu: GpuStatus | null; now: number }) {
  const dev = gpu?.device ?? null;
  const ours = gpu?.hosts.reduce((sum, h) => sum + (h.vram_mb ?? 0), 0) ?? 0;
  const other = dev ? Math.max(0, dev.used_mb - ours) : 0;
  const rows = (gpu?.hosts ?? []).flatMap((h) => h.models.map((m) => ({ host: h, model: m })));
  return (
    <Block title="GPU memory">
      {dev ? (
        <Meter
          label="GPU memory"
          total={dev.total_mb}
          parts={[
            { name: 'other apps', amount: other, tone: 'ink-3' },
            { name: 'VoxPop', amount: ours, tone: 'amber' },
          ]}
        />
      ) : (
        <span className="text-sm text-ink-2">Not measured</span>
      )}
      {rows.map(({ host, model }) => {
        const left = host.idle_unload_at ? (Date.parse(host.idle_unload_at) - now) / 1000 : null;
        return (
          <div key={`${host.host_key}/${model.model_key}`} className="flex justify-between gap-2 text-sm">
            <span className="truncate">
              {model.model_key} · {host.host_key} · {host.state}
            </span>
            <span className="shrink-0 text-ink-2 tabular">
              {model.vram_mb !== null ? gb(model.vram_mb) : '—'}
              {left !== null && left > 0 ? ` · unloads in ${fmtMss(left)}` : ''}
            </span>
          </div>
        );
      })}
    </Block>
  );
}

function leaseLine(gpu: GpuStatus | null): string {
  const lease = gpu?.lease;
  if (!lease || !lease.holder) return 'Free';
  const app = lease.holder.app;
  const base = app === 'voxpop' || app === 'VoxPop' ? `Held by VoxPop${lease.holder.purpose ? ` (${lease.holder.purpose})` : ''}` : `Held by ${app}`;
  return base + lease.waiters.map((w) => ` · ${w.app} waiting`).join('');
}

function LastIncident({ gpu, now }: { gpu: GpuStatus | null; now: number }) {
  const id = gpu?.incidents.last_id ?? null;
  const [incident, setIncident] = useState<IncidentView | null>(null);
  useEffect(() => {
    let live = true;
    setIncident(null);
    if (id) api.incident(id).then((i) => live && setIncident(i), () => undefined);
    return () => {
      live = false;
    };
  }, [id]);
  const age = secondsSince(incident?.opened_at, now);
  if (!id || !incident || age === null || age > 86_400) return null;
  return (
    <Block title="Last incident">
      <span className="text-sm text-ink-2">
        {new Date(incident.opened_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })} · {incident.id}
      </span>
      <div>
        <Button size="sm" variant="secondary" onClick={() => void api.revealIncident(id).catch((e) => reportError(e, 'Could not open the incident note'))}>
          {actionLabel('open_incident')}
        </Button>
      </div>
    </Block>
  );
}

/** The popover body. `chip` is what the button shows, including the UI's own states. */
export function ChipPopover({ chip, now = Date.now() }: { chip: ChipView; now?: number }) {
  const gpu = useServer((s) => s.gpu);
  const work = useServer((s) => s.work);
  const setSettingsOpen = useUi((s) => s.setSettingsOpen);
  const link = chip.state === 'connecting' || chip.state === 'offline';
  const since = link ? null : secondsSince(chip.since_at, now);
  const needs = chip.tone === 'waiting' || chip.tone === 'alert';
  const busy = !!work && (work.counts.queued > 0 || work.counts.running > 0 || work.counts.waiting > 0);
  return (
    <div className="flex w-[400px] max-w-[calc(100vw-32px)] flex-col text-sm text-ink">
      <section className="flex flex-col gap-1 px-3 py-2.5">
        <h3 className="sr-only">Status</h3>
        <p className="flex items-start gap-2 font-semibold">
          <span className="mt-1.5">
            <ChipDot tone={String(chip.tone)} />
          </span>
          <span className="min-w-0 break-words">{chip.text}</span>
        </p>
        {since !== null ? <p className="text-ink-2">for {fmtFor(since)}</p> : null}
      </section>
      {link ? (
        <Block title="Needs you">
          {chip.detail ? <p className="text-ink-2">{chip.detail}</p> : null}
          <div>
            <Button size="sm" variant="primary" onClick={() => void runAction('retry_now', chip, null, null)}>
              {actionLabel('retry_now')}
            </Button>
          </div>
        </Block>
      ) : (
        <>
          {needs ? <NeedsYou chip={chip} gpu={gpu} work={work} now={now} /> : null}
          {busy && work ? <WorkBlock work={work} now={now} /> : null}
          <MemoryBlock gpu={gpu} now={now} />
          <Block title="GPU lease">
            <span>{leaseLine(gpu)}</span>
          </Block>
          <Block title="Checker (NQ)">
            <span>
              {nqPlacementWords(gpu?.nq.placement ?? 'cpu')}
              {gpu?.nq.judge_id ? `, ${gpu.nq.judge_id}` : ''}
              {gpu?.nq.host_state ? `, ${gpu.nq.host_state}` : ''}
              {work && work.counts.waiting > 0 ? `, ${fmtCount(work.counts.waiting)} waiting` : ''}
            </span>
          </Block>
          <LastIncident gpu={gpu} now={now} />
          <footer className="flex gap-2 border-t border-line px-3 py-2.5">
            <Button size="sm" variant="quiet" onClick={() => setSettingsOpen(true)}>
              GPU settings
            </Button>
            <Button size="sm" variant="quiet" onClick={() => document.querySelector<HTMLElement>('[title="Messages"]')?.click()}>
              Messages
            </Button>
          </footer>
        </>
      )}
    </div>
  );
}

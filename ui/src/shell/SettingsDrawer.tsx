/**
 * The Settings drawer (SPEC 18.9.1-18.9.3, M0): Engines, Paths, General,
 * Advanced > GPU and About. Every control saves on change; a refusal toasts
 * and the control returns to the engine's value (the store is only updated
 * from the engine's answer). Only a `pass` health reads "Ready" (SPEC 1.5.4).
 */
import { useEffect, useState } from 'react';
import type { ReactNode, RefObject } from 'react';
import { api, isRecord } from '../api/client';
import type { EngineView, StateView } from '../api/types';
import { Badge, FakeModeBadge, LicenceBadge, PilotBadge } from '../kit/Badge';
import { Button } from '../kit/Button';
import { Drawer } from '../kit/Drawer';
import { Switch } from '../kit/Switch';
import { useAction } from '../lib/useAction';
import { applyMotion, useUi } from '../state/ui';
import { fetchState, loadSettings, saveSettings, useServer } from '../state/server';

// ---- pure helpers (kept here: one file) ----

/** SPEC 1.5.4: only `pass` reads "Ready". */
export function healthText(h: EngineView['health'] | null | undefined): string {
  const state = String(h?.state ?? 'not_run');
  const reason = h?.reason ?? null;
  if (h?.running) return 'Checking…';
  switch (state) {
    case 'pass':
      return 'Ready';
    case 'fail':
      return `Problem: ${reason ?? 'unknown'}`;
    case 'not_measurable':
      return `Couldn't check: ${reason ?? 'unknown'}`;
    default:
      return 'Not checked yet';
  }
}

export function roleText(e: EngineView): string {
  if (e.key.startsWith('faster_whisper') || e.key.includes('whisper')) return 'Checker (NQ)';
  if (e.licence_class === 'evaluation_only') return 'Lab only';
  return 'Narration';
}

function revisionOf(e: EngineView): string | null {
  const m = e.models?.find((x) => x.default) ?? e.models?.[0];
  const rev = m?.model_rev;
  return rev ? rev.slice(0, 8) : null;
}

function str(v: unknown): string | null {
  return typeof v === 'string' && v ? v : null;
}

// ---- layout bits ----

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mb-6">
      <h3 className="mb-2 text-md font-semibold text-ink">{title}</h3>
      <div className="flex flex-col gap-2">{children}</div>
    </section>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline gap-3 text-sm">
      <span className="w-40 shrink-0 text-ink-2">{label}</span>
      <span className="min-w-0 flex-1 break-words text-ink">{children}</span>
    </div>
  );
}

function Mono({ children }: { children: ReactNode }) {
  return <span className="font-mono text-xs">{children}</span>;
}

// ---- Engines ----

function EngineRow({ e, fake }: { e: EngineView; fake: boolean }) {
  const [check, busy] = useAction(async () => {
    const view = await api.checkEngine(e.key);
    useServer.getState().upsertEngine(view);
  }, 'Engine check');
  const extra = e as unknown as Record<string, unknown>;
  const missing = typeof extra['weights_missing'] === 'number' ? (extra['weights_missing'] as number) : null;
  const rev = revisionOf(e);
  const ready = e.health?.state === 'pass' && !e.health.running;
  return (
    <div className="rounded-md border border-line bg-raised p-3" data-engine={e.key}>
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <span className="font-medium text-ink">{e.label}</span>
        <Badge look="plain">{roleText(e)}</Badge>
        <LicenceBadge licence={e.licence_class} />
        {e.pilot === 'not_yet_piloted' ? <PilotBadge /> : null}
        {fake || e.fake ? <FakeModeBadge /> : null}
      </div>
      <Row label="Installed">
        {e.installed ? 'Installed' : <>Not installed — run <Mono>setup/setup-engine.sh {e.key}</Mono></>}
      </Row>
      <Row label="Health">
        <span className={ready ? 'text-ink' : 'text-ink-2'}>{healthText(e.health)}</span>
      </Row>
      {missing !== null ? (
        <Row label="Weights">{missing === 0 ? 'Weights verified' : `${missing} weight files missing`}</Row>
      ) : null}
      {rev ? (
        <Row label="Revision">
          <Mono>{rev}</Mono>
        </Row>
      ) : null}
      <div className="mt-2">
        <Button size="sm" busy={busy || !!e.health?.running} onClick={() => void check()}>
          Check again
        </Button>
      </div>
    </div>
  );
}

// ---- Paths ----

const PATH_LABELS: [string, string][] = [
  ['library_win', 'Library'],
  ['home_win', 'App home'],
  ['models_win', 'Model cache'],
  ['logs_win', 'Logs'],
];

function PathRow({ label, value, source }: { label: string; value: string; source: string | null }) {
  const [copy] = useAction(async () => {
    await navigator.clipboard.writeText(value);
  }, 'Copy');
  return (
    <div className="flex items-baseline gap-3 text-sm">
      <span className="w-40 shrink-0 text-ink-2">{label}</span>
      <span className="min-w-0 flex-1 break-all">
        <Mono>{value}</Mono>
        {source ? <span className="ml-2 text-xs text-ink-3">({source})</span> : null}
      </span>
      <Button size="sm" variant="quiet" icon="copy" onClick={() => void copy()}>
        Copy
      </Button>
    </div>
  );
}

// ---- the drawer ----

export interface SettingsDrawerProps {
  open: boolean;
  onClose: () => void;
  returnFocusTo?: RefObject<HTMLElement | null>;
}

export function SettingsDrawer({ open, onClose, returnFocusTo }: SettingsDrawerProps) {
  const settings = useServer((s) => s.settings);
  const engines = useServer((s) => s.engines);
  const gpu = useServer((s) => s.gpu);
  const fake = useServer((s) => s.fake);
  const version = useServer((s) => s.version);
  const localMotion = useUi((s) => s.reduceMotion);
  const [state, setState] = useState<StateView | null>(null);
  const [advanced, setAdvanced] = useState(false);

  // Read /state, /settings and /engines each time the drawer opens.
  useEffect(() => {
    if (!open) return;
    let live = true;
    void (async () => {
      try {
        const [st, , list] = await Promise.all([fetchState(), loadSettings(), api.engines()]);
        if (!live) return;
        setState(st);
        for (const e of list) useServer.getState().upsertEngine(e);
      } catch {
        /* the live store still shows what the engine last sent */
      }
    })();
    return () => {
      live = false;
    };
  }, [open]);

  // Follow the engine's stored value for reduce motion, when it has one.
  const stored = settings && typeof settings['reduce_motion'] === 'boolean' ? (settings['reduce_motion'] as boolean) : null;
  useEffect(() => {
    if (stored !== null) applyMotion(stored);
  }, [stored]);

  const [setMotion, motionBusy] = useAction(async (on: boolean) => {
    if (stored !== null) await saveSettings({ reduce_motion: on });
    else useUi.getState().setReduceMotion(on);
  }, 'Reduce motion');
  const [forget, forgetBusy] = useAction(async (app: string) => {
    useServer.getState().setGpu(await api.decideGuard(app, 'wait'));
  }, 'Forget choice');

  const anyState = (state ?? {}) as unknown as Record<string, unknown>;
  const pathsRec = isRecord(anyState['paths']) ? anyState['paths'] : null;
  const paths = pathsRec
    ? PATH_LABELS.flatMap(([k, label]) => {
        const v = str(pathsRec[k]);
        return v ? [{ label, value: v, source: k === 'library_win' ? str(pathsRec['library_source']) : null }] : [];
      })
    : [];

  const decisions = Object.entries(settings?.gpu_guard_decisions ?? {}).filter(([, d]) => d === 'proceed_unproven');
  const idleS = typeof settings?.idle_unload_s === 'number' ? settings.idle_unload_s : null;
  const placement = settings?.nq_placement ?? gpu?.nq.placement ?? 'cpu';
  const schema = typeof anyState['schema_version'] === 'number' ? (anyState['schema_version'] as number) : null;
  const apiVersion = str(state?.api_version);
  const leaseDir = str(anyState['lease_dir']) ?? str(pathsRec?.['lease_dir']);

  return (
    <Drawer open={open} onClose={onClose} title="Settings" returnFocusTo={returnFocusTo}>
      <Section title="Engines">
        {engines.length === 0 ? <p className="text-sm text-ink-2">No engines reported.</p> : null}
        {engines.map((e) => (
          <EngineRow key={e.key} e={e} fake={fake} />
        ))}
      </Section>

      {paths.length > 0 ? (
        <Section title="Paths">
          {paths.map((p) => (
            <PathRow key={p.label} {...p} />
          ))}
        </Section>
      ) : null}

      <Section title="General">
        <Switch
          label="Reduce motion"
          checked={stored ?? localMotion}
          busy={motionBusy}
          onChange={(on) => void setMotion(on)}
        />
        <p className="text-xs text-ink-3">VoxPop also follows Windows' animation setting.</p>
      </Section>

      <section className="mb-6">
        <h3 className="mb-2 text-md font-semibold text-ink">
          <button
            type="button"
            aria-expanded={advanced}
            onClick={() => setAdvanced(!advanced)}
            className="inline-flex items-center gap-2 text-md font-semibold"
          >
            Advanced
          </button>
        </h3>
        {advanced ? (
          <div className="flex flex-col gap-2">
            <h4 className="text-sm font-medium text-ink-2">GPU</h4>
            <Row label="Engines on the card">One at a time</Row>
            <Row label="The checker runs on">
              {placement === 'gpu' ? 'The GPU (fp16)' : 'The CPU (int8), provisional until the M0 probe'}
            </Row>
            {idleS !== null ? <Row label="Idle engines unload after">{idleS % 60 === 0 ? `${idleS / 60} min` : `${idleS} s`}</Row> : null}
            <Row label="Always kept free">{"3 GB of GPU memory and 4 GB of RAM"}</Row>
            <Row label="Error breaker">Pauses GPU work after 3 errors in 10 min</Row>
            <Row label="Apps you allowed">
              {decisions.length === 0 ? (
                'None'
              ) : (
                <span className="flex flex-col gap-1">
                  {decisions.map(([app]) => (
                    <span key={app} className="flex items-center gap-2">
                      <span>{`${app}: proceed while loaded (unproven)`}</span>
                      <Button size="sm" variant="quiet" busy={forgetBusy} onClick={() => void forget(app)}>
                        Forget
                      </Button>
                    </span>
                  ))}
                </span>
              )}
            </Row>
            {leaseDir ? (
              <Row label="GPU lease directory">
                <Mono>{leaseDir}</Mono>
              </Row>
            ) : null}
          </div>
        ) : null}
      </section>

      <Section title="About">
        <Row label="Version">{`VoxPop ${state?.version ?? version ?? ''}`.trim()}</Row>
        {apiVersion ? <Row label="Engine API">{`Engine API ${apiVersion}`}</Row> : null}
        {schema !== null ? <Row label="Database">{`Database schema ${schema}`}</Row> : null}
        <Row label="Mode">{fake ? 'Fake workers' : 'Real engines'}</Row>
        <Row label="Component gallery">
          <a className="text-amber underline" href="/gallery.html" target="_blank" rel="noopener">
            Component gallery
          </a>
        </Row>
        <Row label="Licence">VoxPop's own licence: private</Row>
      </Section>
    </Drawer>
  );
}

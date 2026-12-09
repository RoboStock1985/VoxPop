import type { ReactNode } from 'react';
import { Icon } from './Icon';
import type { IconName } from './icons';

const BASE = 'inline-flex h-5 shrink-0 items-center gap-1 rounded-sm px-1.5 text-xs font-medium whitespace-nowrap';

export type BadgeLook = 'pass' | 'amber' | 'fail' | 'plain' | 'dashed' | 'surface';
const LOOK: Record<BadgeLook, string> = {
  pass: 'bg-pass-wash text-ink',
  amber: 'bg-amber-wash text-ink',
  fail: 'bg-fail-wash text-ink',
  plain: 'border border-dashed border-line-strong text-ink-2',
  dashed: 'border border-dashed border-line-strong text-ink-2',
  surface: 'bg-surface border border-line-strong text-ink',
};
const ICON_TONE: Partial<Record<BadgeLook, string>> = { pass: 'text-pass', amber: 'text-amber', fail: 'text-fail' };

interface BadgeProps {
  look?: BadgeLook;
  icon?: IconName;
  /** The reason, where there is one. */
  title?: string;
  children: ReactNode;
}

/** 20 px tall, radius sm, text-xs 500: icon and word (SPEC 18.7.3). */
export function Badge({ look = 'surface', icon, title, children }: BadgeProps) {
  return (
    <span className={`${BASE} ${LOOK[look]}`} title={title}>
      {icon ? <Icon name={icon} size={14} className={ICON_TONE[look]} /> : null}
      {children}
    </span>
  );
}

export type Verdict = 'pass' | 'listen' | 'retry' | 'not_run' | 'not_measurable';
const VERDICTS: Record<Verdict, { word: string; icon: IconName; look: BadgeLook }> = {
  pass: { word: 'Pass', icon: 'check', look: 'pass' },
  listen: { word: 'Listen', icon: 'headphones', look: 'amber' },
  retry: { word: 'Retry', icon: 'retry', look: 'fail' },
  not_run: { word: 'Not checked', icon: 'minus', look: 'dashed' },
  not_measurable: { word: "Couldn't check", icon: 'warning', look: 'dashed' },
};

export function VerdictBadge({ verdict, title }: { verdict: Verdict; title?: string }) {
  const v = VERDICTS[verdict];
  return (
    <Badge look={v.look} icon={v.icon} title={title}>
      {v.word}
    </Badge>
  );
}

export type Licence = 'production' | 'conditional' | 'evaluation_only';
const LICENCES: Record<Licence, { word: string; icon: IconName; look: BadgeLook }> = {
  production: { word: 'Commercial use OK', icon: 'check', look: 'surface' },
  conditional: { word: 'Conditions apply', icon: 'info', look: 'surface' },
  evaluation_only: { word: 'Testing only', icon: 'warning', look: 'amber' },
};

export function LicenceBadge({ licence, title }: { licence: Licence; title?: string }) {
  const l = LICENCES[licence];
  return (
    <Badge look={l.look} icon={l.icon} title={title}>
      {l.word}
    </Badge>
  );
}

/** "Not yet piloted" (M1) and "Fake workers" badges. */
export function PilotBadge({ title }: { title?: string }) {
  return (
    <Badge look="surface" icon="info" title={title}>
      Not yet piloted
    </Badge>
  );
}
export function FakeModeBadge({ title }: { title?: string }) {
  return (
    <Badge look="dashed" icon="gpu" title={title}>
      Fake workers
    </Badge>
  );
}

/** A keyboard key cap. */
export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="inline-flex h-5 min-w-5 items-center justify-center rounded-sm border border-line-strong bg-surface px-1 font-mono text-xs text-ink-2">
      {children}
    </kbd>
  );
}

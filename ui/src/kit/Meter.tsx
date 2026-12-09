import { fmtGb } from '../lib/format';

export interface MeterPart {
  /** Words for the aria-label, e.g. "other apps". */
  name: string;
  /** Same unit as `total` (MiB). */
  amount: number;
  /** Tailwind background class; defaults by position. */
  tone?: 'ink-3' | 'amber' | 'sunken' | 'teal' | 'fail';
}

const FILL: Record<NonNullable<MeterPart['tone']>, string> = {
  'ink-3': 'bg-ink-3',
  amber: 'bg-amber',
  sunken: 'bg-sunken',
  teal: 'bg-teal',
  fail: 'bg-fail',
};

/**
 * A stacked bar (SPEC 18.7.1). Parts are drawn in order; what is left of `total` is free (sunken).
 * `role="img"` with every part named in words, memory in GB (SPEC 18.8.4).
 */
export function Meter({ parts, total, label, className }: { parts: MeterPart[]; total: number; label: string; className?: string }) {
  const safeTotal = total > 0 ? total : 1;
  const used = parts.reduce((sum, p) => sum + Math.max(0, p.amount), 0);
  const free = Math.max(0, total - used);
  const words = [...parts.map((p) => `${p.name} ${fmtGb(p.amount)} GB`), `free ${fmtGb(free)} GB`].join(', ');
  return (
    <div
      role="img"
      aria-label={`${label}: ${words}, of ${fmtGb(total)} GB`}
      className={className ? `vp-meter ${className}` : 'vp-meter'}
    >
      {parts.map((p) => (
        <span
          key={p.name}
          className={FILL[p.tone ?? 'ink-3']}
          style={{ width: `${Math.min(100, (Math.max(0, p.amount) / safeTotal) * 100)}%` }}
        />
      ))}
    </div>
  );
}

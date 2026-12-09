import { fmtCount } from '../lib/format';

interface ProgressBarProps {
  /** Omit for indeterminate (SPEC 18.3.4). */
  value?: number;
  max?: number;
  /** Accessible name. */
  label: string;
  className?: string;
}

/** A 4 px sunken track with an amber fill (SPEC 18.7.1). */
export function ProgressBar({ value, max = 100, label, className }: ProgressBarProps) {
  const determinate = value !== undefined && max > 0;
  const v = determinate ? Math.min(max, Math.max(0, value)) : 0;
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuenow={determinate ? v : undefined}
      aria-valuetext={determinate ? `${fmtCount(v)} of ${fmtCount(max)}` : 'Working'}
      data-indeterminate={determinate ? undefined : ''}
      className={className ? `vp-progress ${className}` : 'vp-progress'}
    >
      <span style={determinate ? { width: `${(v / max) * 100}%` } : undefined} />
    </div>
  );
}

/** The busy arc (`.vp-spinner`); a static arc under reduced motion. */
export function Spinner({ label }: { label?: string }) {
  return label ? (
    <span role="status" aria-label={label} className="vp-spinner" />
  ) : (
    <span aria-hidden="true" className="vp-spinner" />
  );
}

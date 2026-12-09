import { Spinner } from './Button';

interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  disabled?: boolean;
  /** Save in flight: disabled and a spinner. */
  busy?: boolean;
  className?: string;
}

/** On/off switch with its label (SPEC 18.7.1): role="switch" with aria-checked. */
export function Switch({ checked, onChange, label, disabled, busy, className }: SwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-busy={busy || undefined}
      disabled={disabled || busy}
      onClick={() => onChange(!checked)}
      className={`group inline-flex min-h-6 items-center gap-2.5 text-md text-ink disabled:cursor-not-allowed disabled:opacity-50 ${className ?? ''}`}
    >
      <span
        aria-hidden="true"
        className={`relative inline-block h-5 w-9 shrink-0 rounded-full border border-line-strong transition-colors duration-[var(--vp-dur-fast)] ${
          checked ? 'bg-amber border-transparent' : 'bg-sunken'
        }`}
      >
        <span
          className={`absolute top-0.5 size-3.5 rounded-full transition-[left] duration-[var(--vp-dur-fast)] ${
            checked ? 'left-[18px] bg-amber-ink' : 'left-0.5 bg-ink-3'
          }`}
        />
      </span>
      <span>{label}</span>
      {busy ? <Spinner /> : null}
    </button>
  );
}

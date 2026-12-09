import { useRef } from 'react';
import type { KeyboardEvent } from 'react';
import { Icon } from './Icon';
import type { IconName } from './icons';

export interface SegmentedOption<V extends string> {
  value: V;
  label: string;
  icon?: IconName;
  title?: string;
  disabled?: boolean;
}

interface SegmentedProps<V extends string> {
  value: V;
  options: readonly SegmentedOption<V>[];
  onChange: (value: V) => void;
  /** Accessible name of the group. */
  label: string;
  size?: 'sm' | 'md';
  disabled?: boolean;
  className?: string;
}

/**
 * One-of-N choice (SPEC 18.7.1): a radiogroup of radio buttons with a roving
 * tabindex. Arrow keys move and select, wrapping; Home and End jump; disabled
 * options are skipped.
 */
export function Segmented<V extends string>({ value, options, onChange, label, size = 'sm', disabled, className }: SegmentedProps<V>) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const enabled = (i: number) => !disabled && !options[i]?.disabled;
  const selected = options.findIndex((o) => o.value === value);
  // The tab stop: the selected option, else the first enabled one.
  const stop = selected >= 0 && enabled(selected) ? selected : options.findIndex((_, i) => enabled(i));

  const go = (i: number) => {
    onChange(options[i]!.value);
    refs.current[i]?.focus();
  };
  const step = (from: number, dir: 1 | -1) => {
    const n = options.length;
    for (let k = 1; k <= n; k++) {
      const i = (((from + dir * k) % n) + n) % n;
      if (enabled(i)) return i;
    }
    return -1;
  };
  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>, index: number) => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    let next = -1;
    switch (e.key) {
      case 'ArrowRight':
      case 'ArrowDown':
        next = step(index, 1);
        break;
      case 'ArrowLeft':
      case 'ArrowUp':
        next = step(index, -1);
        break;
      case 'Home':
        next = options.findIndex((_, i) => enabled(i));
        break;
      case 'End':
        for (let i = options.length - 1; i >= 0 && next < 0; i--) if (enabled(i)) next = i;
        break;
      default:
        return;
    }
    e.preventDefault();
    if (next >= 0) go(next);
  };

  const height = size === 'md' ? 'h-8 px-3 text-md' : 'h-7 px-2.5 text-sm';
  return (
    <div role="radiogroup" aria-label={label} className={`inline-flex flex-wrap gap-1 rounded-md bg-sunken p-0.5 ${className ?? ''}`}>
      {options.map((o, i) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={on}
            tabIndex={i === stop ? 0 : -1}
            disabled={!enabled(i)}
            title={o.title}
            className={`inline-flex min-w-6 items-center justify-center gap-1.5 rounded-sm font-medium select-none transition-colors duration-[var(--vp-dur-fast)] disabled:cursor-not-allowed disabled:opacity-40 ${height} ${
              on ? 'bg-raised text-ink' : 'text-ink-2 hover:bg-hover hover:text-ink'
            }`}
            onClick={() => onChange(o.value)}
            onKeyDown={(e) => onKeyDown(e, i)}
          >
            {o.icon ? <Icon name={o.icon} /> : null}
            <span>{o.label}</span>
          </button>
        );
      })}
    </div>
  );
}

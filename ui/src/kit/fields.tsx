import { useEffect, useState } from 'react';
import type { InputHTMLAttributes, ReactNode, Ref, SelectHTMLAttributes, TextareaHTMLAttributes } from 'react';
import { Icon } from './Icon';
import { useFieldIds } from './Field';

const CONTROL =
  'w-full rounded-md border bg-sunken text-ink placeholder:text-ink-3 px-3 text-md ' +
  'disabled:opacity-40 disabled:cursor-not-allowed';
const BORDER_OK = 'border-line-strong';
const BORDER_BAD = 'border-fail';

/** The shared wiring: id, aria-describedby and aria-invalid from the surrounding Field and an own `error`. */
function useWiring(props: { id?: string; error?: string; 'aria-describedby'?: string }) {
  const field = useFieldIds();
  const invalid = Boolean(props.error) || Boolean(field?.invalid);
  const describedBy = [props['aria-describedby'], field?.describedBy].filter(Boolean).join(' ') || undefined;
  return {
    id: props.id ?? field?.id,
    'aria-invalid': invalid || undefined,
    'aria-describedby': describedBy,
    className: `${CONTROL} ${invalid ? BORDER_BAD : BORDER_OK}`,
    invalid,
  };
}

function ErrorLine({ error }: { error?: string }) {
  return error ? (
    <p role="alert" className="mt-1 text-xs text-fail">
      {error}
    </p>
  ) : null;
}

interface TextInputProps extends InputHTMLAttributes<HTMLInputElement> {
  /** Message shown under the field; marks it invalid. */
  error?: string;
  ref?: Ref<HTMLInputElement>;
}

export function TextInput({ error, className, ref, ...rest }: TextInputProps) {
  const w = useWiring({ ...rest, error });
  const { invalid: _i, className: base, ...wire } = w;
  return (
    <div>
      <input type="text" {...rest} {...wire} ref={ref} className={`${base} h-8 ${className ?? ''}`} />
      <ErrorLine error={error} />
    </div>
  );
}

/** Code points, not UTF-16 units. */
export function codePointCount(text: string): number {
  let n = 0;
  for (const _ of text) n += 1;
  return n;
}

interface TextAreaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  error?: string;
  /** Show the code-point count under the field. */
  showCount?: boolean;
  ref?: Ref<HTMLTextAreaElement>;
}

/** Grows with its content up to 8 rows, then scrolls. */
export function TextArea({ error, showCount, className, value, defaultValue, onChange, ref, ...rest }: TextAreaProps) {
  const w = useWiring({ ...rest, error });
  const { invalid: _i, className: base, ...wire } = w;
  const [own, setOwn] = useState(String(defaultValue ?? ''));
  const text = value !== undefined ? String(value) : own;
  const rows = Math.min(8, Math.max(rest.rows ?? 3, text.split('\n').length));
  return (
    <div>
      <textarea
        {...rest}
        {...wire}
        ref={ref}
        rows={rows}
        value={text}
        onChange={(e) => {
          setOwn(e.currentTarget.value);
          onChange?.(e);
        }}
        className={`${base} max-h-[calc(8*20px+16px)] resize-y py-2 leading-5 ${className ?? ''}`}
      />
      {showCount ? (
        <p className="mt-1 text-right text-xs text-ink-3 tabular-nums">{codePointCount(text).toLocaleString('en-US')} characters</p>
      ) : null}
      <ErrorLine error={error} />
    </div>
  );
}

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  error?: string;
  ref?: Ref<HTMLSelectElement>;
}

/** The native `<select>`. */
export function Select({ error, className, children, ref, ...rest }: SelectProps) {
  const w = useWiring({ ...rest, error });
  const { invalid: _i, className: base, ...wire } = w;
  return (
    <div>
      <select {...rest} {...wire} ref={ref} className={`${base} h-8 ${className ?? ''}`}>
        {children}
      </select>
      <ErrorLine error={error} />
    </div>
  );
}

interface NumberFieldProps {
  value: number | null;
  onCommit: (value: number) => void;
  min: number;
  max: number;
  step?: number;
  label?: string;
  id?: string;
  placeholder?: string;
  unit?: ReactNode;
  disabled?: boolean;
  className?: string;
  error?: string;
}

/**
 * Number input that keeps its own text while typing and commits only valid
 * values, on blur or Enter (LyreBird controls.tsx behaviour).
 */
export function NumberField({ value, onCommit, min, max, step = 1, label, id, placeholder, unit, disabled, className, error }: NumberFieldProps) {
  const [text, setText] = useState(value === null ? '' : String(value));
  const [focused, setFocused] = useState(false);
  useEffect(() => {
    if (!focused) setText(value === null ? '' : String(value));
  }, [value, focused]);
  const parsed = text.trim() === '' ? null : Number(text);
  const outOfRange = parsed !== null && (!Number.isFinite(parsed) || parsed < min || parsed > max);
  const w = useWiring({ id, error: error ?? (outOfRange ? `Enter a number from ${min} to ${max}` : undefined) });
  const message = error ?? (outOfRange ? `Enter a number from ${min} to ${max}` : undefined);
  const { invalid: _i, className: base, ...wire } = w;
  const commit = () => {
    if (parsed !== null && !outOfRange && parsed !== value) onCommit(parsed);
    if (outOfRange || parsed === null) setText(value === null ? '' : String(value));
  };
  return (
    <div className={className}>
      <div className="flex items-center gap-2">
        <input
          {...wire}
          type="number"
          inputMode="decimal"
          className={`${base} h-8 tabular-nums`}
          aria-label={label}
          min={min}
          max={max}
          step={step}
          value={text}
          placeholder={placeholder}
          disabled={disabled}
          onFocus={() => setFocused(true)}
          onChange={(e) => setText(e.currentTarget.value)}
          onBlur={() => {
            setFocused(false);
            commit();
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter') commit();
          }}
        />
        {unit ? <span className="shrink-0 text-sm text-ink-3">{unit}</span> : null}
      </div>
      <ErrorLine error={message} />
    </div>
  );
}

interface SearchFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'value' | 'onChange'> {
  value: string;
  onChange: (value: string) => void;
  /** Accessible name when no Field label surrounds it. */
  label?: string;
  ref?: Ref<HTMLInputElement>;
}

/** A search box: leading magnifier, clear button while it has text, Esc clears. */
export function SearchField({ value, onChange, label = 'Search', className, ref, ...rest }: SearchFieldProps) {
  const field = useFieldIds();
  return (
    <div className={`relative ${className ?? ''}`}>
      <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-3">
        <Icon name="search" size={16} />
      </span>
      <input
        {...rest}
        ref={ref}
        id={rest.id ?? field?.id}
        type="search"
        role="searchbox"
        aria-label={field ? undefined : label}
        aria-describedby={field?.describedBy}
        value={value}
        onChange={(e) => onChange(e.currentTarget.value)}
        onKeyDown={(e) => {
          rest.onKeyDown?.(e);
          if (e.key === 'Escape' && value) {
            e.preventDefault();
            onChange('');
          }
        }}
        className={`${CONTROL} ${BORDER_OK} h-8 pl-8 pr-8 [&::-webkit-search-cancel-button]:hidden`}
      />
      {value ? (
        <button
          type="button"
          aria-label="Clear search"
          title="Clear search"
          onClick={() => onChange('')}
          className="absolute right-1.5 top-1/2 flex size-5 -translate-y-1/2 items-center justify-center rounded-sm text-ink-3 hover:text-ink"
        >
          <Icon name="close" size={14} />
        </button>
      ) : null}
    </div>
  );
}

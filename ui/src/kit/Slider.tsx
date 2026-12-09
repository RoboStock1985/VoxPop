import type { CSSProperties } from 'react';
import { IconButton } from './Button';
import { Field, useFieldIds } from './Field';

interface SliderProps {
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (value: number) => void;
  label: string;
  /** Unit for the readout and `aria-valuetext`, e.g. "dB" or "%". */
  unit?: string;
  /** Marks a tick and offers "Reset to {default}" while the value differs. */
  defaultValue?: number;
  /** Formats the number for the readout (default: as is). */
  format?: (value: number) => string;
  hint?: string;
  id?: string;
  disabled?: boolean;
  className?: string;
}

const pct = (v: number, min: number, max: number) => (max > min ? (Math.min(max, Math.max(min, v)) - min) / (max - min) : 0);

/**
 * The native range input (SPEC 18.7.1): arrows one step, Page Up/Down ten
 * (via `step`-sized jumps handled by the browser), Home/End. Wrapped in a Field
 * whose aside holds the readout and the reset button.
 */
export function Slider({ value, min, max, step, onChange, label, unit, defaultValue, format, hint, id, disabled, className }: SliderProps) {
  const text = `${(format ?? String)(value)}${unit ? ` ${unit}` : ''}`;
  const differs = defaultValue !== undefined && value !== defaultValue;
  const defText = defaultValue === undefined ? '' : `${(format ?? String)(defaultValue)}${unit ? ` ${unit}` : ''}`;
  const style = {
    '--vp-f': pct(value, min, max),
    '--vp-def': defaultValue === undefined ? undefined : pct(defaultValue, min, max),
  } as CSSProperties;
  return (
    <Field
      label={label}
      htmlFor={id}
      hint={hint}
      className={className}
      aside={
        <span className="flex items-center gap-1">
          <output className="text-sm text-ink tabular">{text}</output>
          {differs ? (
            <IconButton
              icon="close"
              size="sm"
              label={`Reset to ${defText}`}
              disabled={disabled}
              onClick={() => onChange(defaultValue)}
            />
          ) : null}
        </span>
      }
    >
      <SliderInput {...{ value, min, max, step, onChange, disabled, style, text, hasDefault: defaultValue !== undefined }} />
    </Field>
  );
}

function SliderInput(p: {
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  disabled?: boolean;
  style: CSSProperties;
  text: string;
  hasDefault: boolean;
}) {
  const ids = useFieldIds();
  return (
    <div className="vp-slider" data-has-default={p.hasDefault || undefined} style={p.style}>
      <input
        id={ids?.id}
        type="range"
        aria-describedby={ids?.describedBy}
        aria-valuetext={p.text}
        min={p.min}
        max={p.max}
        step={p.step}
        value={p.value}
        disabled={p.disabled}
        onChange={(e) => p.onChange(Number(e.currentTarget.value))}
        onKeyDown={(e) => {
          // Page Up/Down move ten steps (the native jump is a tenth of the range, which differs).
          if (e.key !== 'PageUp' && e.key !== 'PageDown') return;
          e.preventDefault();
          const dir = e.key === 'PageUp' ? 1 : -1;
          p.onChange(Math.min(p.max, Math.max(p.min, p.value + dir * 10 * p.step)));
        }}
      />
    </div>
  );
}

import { useEffect, useRef } from 'react';
import type { InputHTMLAttributes, ReactNode, Ref } from 'react';

interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'children'> {
  /** Visible label; omit only with an `aria-label`. */
  label?: ReactNode;
  indeterminate?: boolean;
  ref?: Ref<HTMLInputElement>;
}

/** The native checkbox (SPEC 18.7.1); checked and indeterminate fill amber (see `.vp-check`). */
export function Checkbox({ label, indeterminate, className, ref, ...rest }: CheckboxProps) {
  const inner = useRef<HTMLInputElement | null>(null);
  useEffect(() => {
    if (inner.current) inner.current.indeterminate = Boolean(indeterminate);
  }, [indeterminate]);
  const input = (
    <input
      {...rest}
      type="checkbox"
      className={`vp-check ${className ?? ''}`}
      ref={(el) => {
        inner.current = el;
        if (typeof ref === 'function') ref(el);
        else if (ref) ref.current = el;
      }}
    />
  );
  if (label === undefined) return input;
  return (
    <label className="inline-flex min-h-6 items-center gap-2 text-md text-ink">
      {input}
      <span>{label}</span>
    </label>
  );
}

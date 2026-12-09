import { createContext, useContext, useId } from 'react';
import type { ReactNode } from 'react';

interface FieldIds {
  id: string;
  describedBy: string | undefined;
  invalid: boolean;
}

const FieldContext = createContext<FieldIds | null>(null);

/** The ids a control inside a `Field` should use (id, aria-describedby, aria-invalid); null outside one. */
export function useFieldIds(): FieldIds | null {
  return useContext(FieldContext);
}

interface FieldProps {
  label: ReactNode;
  /** Id of the control, when it differs from the generated one. */
  htmlFor?: string;
  hint?: ReactNode;
  /** Error message shown under the control; marks the field invalid. */
  error?: ReactNode;
  /** Right side of the label row: a readout or a reset button. */
  aside?: ReactNode;
  className?: string;
  children: ReactNode;
}

/**
 * A visible `<label>`, the control, then hint and error linked to the control
 * by `aria-describedby` (SPEC 18.7.1). Controls built from kit/fields.tsx pick
 * up the ids through context; others can call `useFieldIds`.
 */
export function Field({ label, htmlFor, hint, error, aside, className, children }: FieldProps) {
  const generated = useId();
  const id = htmlFor ?? generated;
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(' ') || undefined;
  return (
    <FieldContext.Provider value={{ id, describedBy, invalid: Boolean(error) }}>
      <div className={`flex flex-col gap-1.5 ${className ?? ''}`}>
        <div className="flex min-h-5 items-end justify-between gap-2">
          <label htmlFor={id} className="text-sm font-medium text-ink-2">
            {label}
          </label>
          {aside}
        </div>
        {children}
        {hint ? (
          <p id={hintId} className="text-xs text-ink-3">
            {hint}
          </p>
        ) : null}
        {error ? (
          <p id={errorId} className="text-xs text-fail">
            {error}
          </p>
        ) : null}
      </div>
    </FieldContext.Provider>
  );
}

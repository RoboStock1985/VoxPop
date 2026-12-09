import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';

/**
 * Where a failed action is reported. The toast store (a later unit) installs
 * its own reporter at start-up with `setActionErrorReporter`; until then
 * failures go to the console, so this module has no dependency on app state.
 */
type ErrorReporter = (err: unknown, context?: string) => void;
let reportError: ErrorReporter = (err, context) => {
  console.error(context ? `VoxPop: ${context}` : 'VoxPop: action failed', err);
};

export function setActionErrorReporter(reporter: ErrorReporter): void {
  reportError = reporter;
}

/**
 * Wraps an async action for a button: `busy` is true while the request is in
 * flight (so the button can disable itself), re-entry is ignored, and any
 * failure is shown as a readable toast prefixed with `errorContext`.
 */
export function useAction<A extends unknown[]>(
  fn: (...args: A) => Promise<unknown>,
  errorContext?: string,
): [(...args: A) => Promise<void>, boolean] {
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const mounted = useRef(true);
  const latest = useRef(fn);
  useLayoutEffect(() => {
    latest.current = fn;
  });

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const run = useCallback(
    async (...args: A) => {
      if (inFlight.current) return;
      inFlight.current = true;
      setBusy(true);
      try {
        await latest.current(...args);
      } catch (err) {
        reportError(err, errorContext);
      } finally {
        inFlight.current = false;
        if (mounted.current) setBusy(false);
      }
    },
    [errorContext],
  );

  return [run, busy];
}

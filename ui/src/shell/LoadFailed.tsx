import { useAction } from '../lib/useAction';

interface LoadFailedProps {
  /** What could not be loaded, e.g. "the styles". */
  what: string;
  message: string;
  retry: () => Promise<void>;
}

/** Inline "could not load X" with the reason and a retry button (instead of an endless "Loading..."). */
export function LoadFailed({ what, message, retry }: LoadFailedProps) {
  const [run, busy] = useAction(retry, `Could not load ${what}`);
  return (
    <div className="flex flex-col items-start gap-3" role="alert">
      <p className="text-sm">
        Could not load {what}: {message}
      </p>
      <button type="button" className="vp-btn" data-size="sm" disabled={busy} aria-busy={busy} onClick={() => void run()}>
        Try again
      </button>
    </div>
  );
}

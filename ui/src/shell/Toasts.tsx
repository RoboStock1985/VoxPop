/**
 * Toast stack (bottom right) and the message log that keeps every message
 * after its toast fades (SPEC §18.6.5). The log is a plain panel here; the
 * shell unit anchors it to the Messages button.
 */
import { useEffect } from 'react';
import { fmtTimeOfDay } from '../lib/format';
import { useToasts, type ToastLevel } from '../state/toasts';
import { useUi } from '../state/ui';

const LEVEL_LABEL: Record<ToastLevel, string> = { info: 'Info', success: 'Done', warn: 'Warning', error: 'Error' };

export function Toasts() {
  const toasts = useToasts((s) => s.toasts);
  const dismiss = useToasts((s) => s.dismiss);
  return (
    <div
      className="pointer-events-none fixed right-4 bottom-4 z-40 flex w-[400px] max-w-[calc(100vw-32px)] flex-col gap-3"
      aria-live="polite"
      aria-relevant="additions"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          role={t.level === 'error' ? 'alert' : 'status'}
          className="vp-toast pointer-events-auto flex gap-3"
          data-level={t.level}
        >
          <div className="min-w-0 flex-1">
            <p className="break-words">
              <span className="sr-only">{LEVEL_LABEL[t.level]}: </span>
              {t.message}
            </p>
            {t.actions.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-3">
                {t.actions.slice(0, 2).map((a) => (
                  <button
                    key={a.label}
                    type="button"
                    className="vp-btn"
                    data-size="sm"
                    onClick={() => {
                      a.run();
                      dismiss(t.id);
                    }}
                  >
                    {a.label}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
          <button type="button" className="vp-btn" data-variant="ghost" data-size="sm" aria-label="Dismiss" onClick={() => dismiss(t.id)}>
            x
          </button>
        </div>
      ))}
    </div>
  );
}

export function NoticeLog() {
  const open = useUi((s) => s.logOpen);
  const setOpen = useUi((s) => s.setLogOpen);
  const log = useToasts((s) => s.log);
  const markSeen = useToasts((s) => s.markLogSeen);

  useEffect(() => {
    if (open) markSeen();
  }, [open, log, markSeen]);

  if (!open) return null;
  return (
    <aside
      className="vp-card fixed right-4 bottom-14 z-30 flex max-h-[min(560px,calc(100vh-140px))] w-[480px] max-w-[calc(100vw-32px)] flex-col"
      aria-label="Message log"
    >
      <header className="flex items-center gap-3 px-4 pt-3 pb-2">
        <h2 className="flex-1 font-semibold">Messages</h2>
        <button type="button" className="vp-btn" data-variant="ghost" data-size="sm" aria-label="Close" onClick={() => setOpen(false)}>
          x
        </button>
      </header>
      <ol className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
        {log.length === 0 ? (
          <li>No messages yet. Errors, warnings and engine notices collect here.</li>
        ) : (
          log.map((t) => (
            <li key={t.id} className="flex gap-3 py-2" data-level={t.level}>
              <p className="min-w-0 flex-1 break-words">{t.message}</p>
              <time className="shrink-0 font-mono text-[13px]" dateTime={new Date(t.at).toISOString()}>
                {fmtTimeOfDay(t.at)}
              </time>
            </li>
          ))
        )}
      </ol>
    </aside>
  );
}

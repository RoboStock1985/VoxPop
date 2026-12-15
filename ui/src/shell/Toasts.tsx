/**
 * Toast stack (bottom right) and the message log that keeps every message
 * after its toast fades (SPEC §18.6.5). The log is a plain panel here; the
 * shell unit anchors it to the Messages button.
 */
import { Button, IconButton } from '../kit/Button';
import { Icon } from '../kit/Icon';
import type { IconName } from '../kit/icons';
import { useToasts, type ToastLevel } from '../state/toasts';

export const LEVEL_ICON: Record<ToastLevel, IconName> = { info: 'info', success: 'check', warn: 'warning', error: 'warning' };
/** The 3 px bar and icon colour per level: ink-3, pass, amber, fail. */
export const LEVEL_BAR: Record<ToastLevel, string> = { info: 'bg-ink-3', success: 'bg-pass', warn: 'bg-amber', error: 'bg-fail' };
export const LEVEL_TEXT: Record<ToastLevel, string> = { info: 'text-ink-3', success: 'text-pass', warn: 'text-amber', error: 'text-fail' };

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
          className="pointer-events-auto relative flex gap-3 overflow-hidden rounded-md bg-raised py-3 pr-2 pl-4 text-sm text-ink shadow-raised"
          data-level={t.level}
        >
          <span className={`absolute inset-y-0 left-0 w-[3px] ${LEVEL_BAR[t.level]}`} aria-hidden="true" />
          <Icon name={LEVEL_ICON[t.level]} size={18} className={`mt-0.5 ${LEVEL_TEXT[t.level]}`} />
          <div className="min-w-0 flex-1">
            <p className="break-words">
              <span className="sr-only">{LEVEL_LABEL[t.level]}: </span>
              {t.message}
            </p>
            {t.actions.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-2">
                {t.actions.slice(0, 2).map((a) => (
                  <Button
                    key={a.label}
                    size="sm"
                    onClick={() => {
                      a.run();
                      dismiss(t.id);
                    }}
                  >
                    {a.label}
                  </Button>
                ))}
              </div>
            ) : null}
          </div>
          <IconButton icon="close" label="Dismiss" size="sm" onClick={() => dismiss(t.id)} />
        </div>
      ))}
    </div>
  );
}

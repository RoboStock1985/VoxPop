/**
 * The Messages button and the message log popover (SPEC 18.6.5): every toast
 * is kept here, newest first, the last 100. The button shows the number of
 * unseen errors (9+ above nine); opening the log marks them seen.
 */
import { useId, type CSSProperties } from 'react';
import { Icon } from '../kit/Icon';
import { fmtTimeOfDay } from '../lib/format';
import { useToasts } from '../state/toasts';
import { unseenLabel } from './title';
import { LEVEL_ICON, LEVEL_TEXT } from './Toasts';

export function MessageLog() {
  const raw = useId();
  const id = `pop-${raw.replace(/[^a-zA-Z0-9_-]/g, '')}`;
  const anchor = `--${id}`;
  const log = useToasts((s) => s.log);
  const unseen = useToasts((s) => s.unseenErrors);
  const markSeen = useToasts((s) => s.markLogSeen);
  const label = unseen > 0 ? `Messages, ${unseen} unseen error${unseen === 1 ? '' : 's'}` : 'Messages';
  return (
    <>
      <button
        type="button"
        {...({ popoverTarget: id } as object)}
        className="vp-btn relative inline-flex h-8 w-8 items-center justify-center rounded-md text-ink-2 hover:text-ink"
        data-variant="quiet"
        aria-label={label}
        title="Messages"
        style={{ anchorName: anchor } as CSSProperties}
      >
        <Icon name="messages" />
        {unseen > 0 ? (
          <span className="absolute -top-1 -right-1 min-w-4 rounded-full bg-fail px-1 text-center text-[11px] leading-4 font-semibold text-fail-ink">
            {unseenLabel(unseen)}
          </span>
        ) : null}
      </button>
      <div
        id={id}
        popover="auto"
        className="vp-popover"
        style={{ positionAnchor: anchor } as CSSProperties}
        onToggle={(e) => {
          if ((e as unknown as ToggleEvent).newState === 'open') markSeen();
        }}
      >
        <div className="vp-popover-frame w-[480px] max-w-[calc(100vw-32px)]" role="region" aria-label="Message log">
          <h2 className="px-3 pt-2 pb-1 text-sm font-semibold text-ink">Messages</h2>
          <ol className="max-h-[min(480px,calc(100vh-120px))] overflow-y-auto px-3 pb-2">
            {log.length === 0 ? (
              <li className="py-2 text-sm text-ink-2">No messages yet. Errors, warnings and engine notices collect here.</li>
            ) : (
              log.map((t) => (
                <li key={t.id} className="flex gap-2 py-1.5 text-sm text-ink" data-level={t.level}>
                  <Icon name={LEVEL_ICON[t.level]} size={16} className={`mt-0.5 ${LEVEL_TEXT[t.level]}`} />
                  <p className="min-w-0 flex-1 break-words">{t.message}</p>
                  <time className="shrink-0 font-mono text-[13px] text-ink-3" dateTime={new Date(t.at).toISOString()}>
                    {fmtTimeOfDay(t.at)}
                  </time>
                </li>
              ))
            )}
          </ol>
        </div>
      </div>
    </>
  );
}

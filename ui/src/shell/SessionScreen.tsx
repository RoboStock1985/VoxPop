/**
 * Full-window screens shown instead of the app while there is no usable
 * session or the engine cannot be reached (SPEC §18.6.4). Plain markup with
 * `vp-` classes; the kit's primitives replace the buttons when they land.
 */
import { Button, Spinner } from '../kit/Button';
import { BOOT_RETRY_MS, bootstrap } from '../state/bootstrap';
import { useSession, type SessionStatus } from '../state/session';

interface Copy {
  title: string;
  lines: string[];
}

const COPY: Record<Exclude<SessionStatus, 'ready'>, Copy> = {
  booting: { title: 'Loading', lines: [] },
  'no-session': {
    title: 'Open VoxPop from its desktop icon',
    lines: [
      'This window has no session with the engine.',
      'Start VoxPop from the desktop icon, or from the tray menu (Open VoxPop), and it opens a signed-in window for you.',
    ],
  },
  expired: {
    title: 'Session ended',
    lines: [
      'The engine no longer accepts this window, usually because it restarted.',
      'Reopen VoxPop from the desktop icon or the tray menu. Your work is safe.',
    ],
  },
  unreachable: {
    title: "Can't reach the engine",
    lines: ["The VoxPop engine isn't answering. If you quit it from the tray, start it again from the desktop icon."],
  },
};

export function SessionScreen({ status }: { status: Exclude<SessionStatus, 'ready'> }) {
  const detail = useSession((s) => s.detail);
  const copy = COPY[status];
  return (
    <div className="flex h-full items-center justify-center p-8">
      <section className="w-full max-w-[560px] rounded-lg bg-raised text-ink shadow-raised" data-status={status} aria-live="polite">
        <header className="flex items-center gap-3 px-6 pt-6 pb-4">
          <img src="/voxpop.svg" width={48} height={48} alt="" />
          <span className="text-lg font-semibold">VoxPop</span>
        </header>
        <div className="flex flex-col gap-4 px-6 pb-6">
          <h1 className="flex items-center gap-3 text-xl font-semibold">
            {status === 'booting' ? <Spinner /> : null}
            {copy.title}
          </h1>
          {copy.lines.map((line) => (
            <p key={line} className="text-ink-2">
              {line}
            </p>
          ))}
          {detail ? <p className="rounded-md bg-sunken p-3 font-mono text-[13px] break-words">{detail}</p> : null}
          {status === 'unreachable' ? (
            <div className="flex items-center gap-4">
              <Button variant="primary" onClick={() => void bootstrap()}>
                Retry now
              </Button>
              <span className="text-sm text-ink-2">Retrying every {BOOT_RETRY_MS / 1000} s.</span>
            </div>
          ) : null}
          {status === 'expired' || status === 'no-session' ? (
            <div>
              <Button onClick={() => window.location.reload()}>Reload this window</Button>
            </div>
          ) : null}
        </div>
      </section>
    </div>
  );
}

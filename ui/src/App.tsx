/**
 * The shell (SPEC 18.6): session screens until the engine session is ready,
 * then the top bar, the rooms (kept mounted, hidden when not selected), the
 * Settings drawer, toasts, and the window title taken from the status chip.
 */
import { useEffect, useRef } from 'react';
import { Drawer } from './kit/Drawer';
import { installShortcuts } from './lib/keyboard';
import { BoothPreview } from './screens/booth/BoothPreview';
import { SessionScreen } from './shell/SessionScreen';
import { TopBar, ROOM_TABS, useChip } from './shell/TopBar';
import { Toasts } from './shell/Toasts';
import { roomFromHash, windowTitle } from './shell/title';
import { bootstrap, readNonce } from './state/bootstrap';
import { useSession } from './state/session';
import { useUi } from './state/ui';

/** Follow the hash; a launcher `#k=` fragment is not a route (bootstrap removes it first). */
function useHashRoute(): void {
  useEffect(() => {
    const sync = () => {
      if (readNonce()) return;
      useUi.getState().setRoom(roomFromHash(window.location.hash));
    };
    sync();
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);
}

function Shell() {
  const room = useUi((s) => s.room);
  const settingsOpen = useUi((s) => s.settingsOpen);
  const setSettingsOpen = useUi((s) => s.setSettingsOpen);
  const chip = useChip();
  const gear = useRef<HTMLElement | null>(null);

  useEffect(() => {
    document.title = windowTitle(chip);
  }, [chip]);

  useEffect(
    () =>
      installShortcuts({
        closeOverlay: () => {
          if (!useUi.getState().settingsOpen) return false;
          useUi.getState().setSettingsOpen(false);
          return true;
        },
        toggleSettings: () => {
          const ui = useUi.getState();
          ui.setSettingsOpen(!ui.settingsOpen);
        },
      }),
    [],
  );

  return (
    <div className="flex h-full flex-col bg-bg text-ink">
      <TopBar chip={chip} />
      <main className="min-h-0 flex-1 overflow-hidden">
        {ROOM_TABS.map((tab) => (
          <section
            key={tab.id}
            id={`room-${tab.id}`}
            role="tabpanel"
            aria-labelledby={`tab-${tab.id}`}
            hidden={tab.id !== room}
            className="h-full overflow-y-auto"
          >
            {tab.id === 'booth' ? <BoothPreview /> : null}
          </section>
        ))}
      </main>
      <Drawer open={settingsOpen} onClose={() => setSettingsOpen(false)} title="Settings" returnFocusTo={gear}>
        <p className="text-sm text-ink-2">Settings arrive with the Settings drawer unit.</p>
      </Drawer>
      <Toasts />
    </div>
  );
}

export function App() {
  const status = useSession((s) => s.status);
  useEffect(() => {
    void bootstrap();
  }, []);
  useHashRoute();
  useEffect(() => {
    if (status !== 'ready') document.title = windowTitle(null);
  }, [status]);
  if (status !== 'ready') return <SessionScreen status={status} />;
  return <Shell />;
}

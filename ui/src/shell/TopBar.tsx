/**
 * The top bar (SPEC 18.6.1): brand, room tabs (roving tabindex), status chip,
 * Messages and Settings. Search and the breadcrumb arrive with Projects (M1b).
 */
import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { IconButton } from '../kit/Button';
import { useLink } from '../state/live';
import { useServer } from '../state/server';
import { useUi } from '../state/ui';
import { effectiveChip, type ChipView } from '../lib/chip';
import { MessageLog } from './MessageLog';
import { StatusChip } from './StatusChip';
import { nextTabIndex, type RoomId } from './title';

/** Rooms present in the build; the rest of ROOM_IDS land with their milestones. */
export const ROOM_TABS: readonly { id: RoomId; label: string }[] = [{ id: 'booth', label: 'Booth' }];

/** No live stream for this long and the chip says "Can't reach the engine" (SPEC 18.8.3). */
export const OFFLINE_AFTER_MS = 10_000;

export function useChip(): ChipView {
  const link = useLink((s) => s.status);
  const engineChip = useServer((s) => s.chip);
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    if (link === 'open') {
      setOffline(false);
      return;
    }
    const t = window.setTimeout(() => setOffline(true), OFFLINE_AFTER_MS);
    return () => window.clearTimeout(t);
  }, [link]);
  return effectiveChip(link === 'open', offline, engineChip as ChipView | null);
}

function RoomTabs() {
  const room = useUi((s) => s.room);
  const setRoom = useUi((s) => s.setRoom);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKeyDown = (e: KeyboardEvent, index: number) => {
    const next = nextTabIndex(e.key, index, ROOM_TABS.length);
    if (next === null) return;
    e.preventDefault();
    const tab = ROOM_TABS[next];
    if (!tab) return;
    setRoom(tab.id);
    refs.current[next]?.focus();
  };
  return (
    <div role="tablist" aria-label="Rooms" className="flex h-full items-stretch gap-1">
      {ROOM_TABS.map((tab, i) => {
        const selected = tab.id === room;
        return (
          <button
            key={tab.id}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`tab-${tab.id}`}
            aria-selected={selected}
            aria-controls={`room-${tab.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => setRoom(tab.id)}
            onKeyDown={(e) => onKeyDown(e, i)}
            className={`border-b-2 px-3 text-sm font-medium ${selected ? 'border-amber text-ink' : 'border-transparent text-ink-2 hover:text-ink'}`}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}

export function TopBar({ chip }: { chip: ChipView }) {
  const fake = useServer((s) => s.fake);
  const settingsOpen = useUi((s) => s.settingsOpen);
  const setSettingsOpen = useUi((s) => s.setSettingsOpen);
  return (
    <header className="flex h-[var(--vp-topbar-h,48px)] shrink-0 items-center gap-4 border-b border-line bg-surface px-4">
      <div className="flex items-center gap-2">
        <img src="/voxpop-small.svg" width={20} height={20} alt="" />
        <span className="text-[15px] font-semibold text-ink">VoxPop</span>
      </div>
      <RoomTabs />
      <div className="flex-1" />
      <StatusChip chip={chip as ChipView} fake={fake} />
      <MessageLog />
      <IconButton
        icon="settings"
        label="Settings"
        shortcut="Ctrl+,"
        pressed={settingsOpen}
        onClick={() => setSettingsOpen(!settingsOpen)}
      />
    </header>
  );
}

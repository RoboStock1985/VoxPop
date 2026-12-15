/**
 * The status chip (SPEC 18.8.7): a 28 px pill in the top bar that opens the
 * popover. The caller passes the chip to show (`effectiveChip` in lib/chip.ts).
 */
import { useEffect, useId, useRef, useState, type CSSProperties } from 'react';
import { Announcer, chipAccessibleName, chipDataAttrs, chipTitle, type ChipView } from '../lib/chip';
import { ChipDot, ChipPopover } from './ChipPopover';

/** A visually hidden `role="status"` region that says `text` when state or reason changes, throttled. */
function Announce({ chip }: { chip: ChipView }) {
  const [said, setSaid] = useState('');
  const announcer = useRef(new Announcer());
  useEffect(() => {
    const a = announcer.current;
    const now = Date.now();
    const say = a.offer(chip, now);
    if (say !== null) setSaid(say);
    const wait = a.delay(now);
    if (wait === null) return;
    const t = window.setTimeout(() => {
      const late = a.flush(Date.now());
      if (late !== null) setSaid(late);
    }, wait);
    return () => window.clearTimeout(t);
  }, [chip]);
  return (
    <span role="status" className="sr-only">
      {said}
    </span>
  );
}

export function StatusChip({ chip, fake = false }: { chip: ChipView; fake?: boolean }) {
  const raw = useId();
  const id = `pop-${raw.replace(/[^a-zA-Z0-9_-]/g, '')}`;
  const anchor = `--${id}`;
  const [open, setOpen] = useState(false);
  const alert = chip.tone === 'alert';
  return (
    <>
      <button
        type="button"
        {...({ popovertarget: id } as object)}
        {...chipDataAttrs(chip)}
        aria-label={chipAccessibleName(chip)}
        title={chipTitle(chip)}
        style={{ anchorName: anchor } as CSSProperties}
        className={`inline-flex h-7 max-w-[min(520px,40vw)] items-center gap-2 rounded-full border bg-surface px-3 text-sm text-ink tabular ${alert ? 'border-fail/50' : 'border-line'}`}
      >
        <ChipDot tone={String(chip.tone)} />
        <span className="min-w-0 truncate">{chip.text}</span>
        <span aria-hidden="true" className="h-3.5 w-px shrink-0 bg-line" />
        <span className="shrink-0 whitespace-nowrap text-ink-2">{chip.gpu_text ?? 'GPU —'}</span>
        {fake ? <span className="shrink-0 whitespace-nowrap rounded-sm border border-dashed border-line-strong px-1.5 text-xs text-ink-2">Fake workers</span> : null}
      </button>
      <div
        id={id}
        popover="auto"
        className="vp-popover"
        style={{ positionAnchor: anchor, positionArea: 'block-end span-inline-start' } as CSSProperties}
        onToggle={(e) => setOpen((e as unknown as ToggleEvent).newState === 'open')}
      >
        <div className="vp-popover-frame">
          <div className="max-h-[min(640px,calc(100vh-80px))] overflow-y-auto">{open ? <ChipPopover chip={chip} /> : null}</div>
        </div>
      </div>
      <Announce chip={chip} />
    </>
  );
}

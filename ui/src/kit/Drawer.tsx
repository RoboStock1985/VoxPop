import { useEffect, useId, useRef } from 'react';
import type { ReactNode, RefObject } from 'react';
import { IconButton } from './Button';

interface DrawerProps {
  open: boolean;
  onClose: () => void;
  title: string;
  /** Where focus goes on close; default is whatever had focus when it opened. */
  returnFocusTo?: RefObject<HTMLElement | null>;
  children: ReactNode;
}

/**
 * Non-modal side panel (SPEC 18.9.1): `<aside role="dialog" aria-modal="false">`
 * docked right under the top bar, no backdrop, layer 30. Opening focuses the
 * heading; Esc is handled by the global key handler (lib/keyboard.ts), which
 * calls `onClose`; the close button does the same. Focus returns on close.
 */
export function Drawer({ open, onClose, title, returnFocusTo, children }: DrawerProps) {
  const titleId = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const opener = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    heading.current?.focus();
    return () => {
      const el = returnFocusTo?.current ?? opener.current;
      if (el?.isConnected) el.focus();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  if (!open) return null;
  return (
    <aside role="dialog" aria-modal="false" aria-labelledby={titleId} className="vp-drawer">
      <header className="flex items-center gap-2 border-b border-line px-5 py-3">
        <h2 id={titleId} ref={heading} tabIndex={-1} className="min-w-0 flex-1 truncate text-lg font-semibold">
          {title}
        </h2>
        <IconButton icon="close" label="Close" shortcut="Esc" onClick={onClose} />
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
    </aside>
  );
}

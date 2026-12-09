/**
 * Overlays built on the platform (SPEC 18.7.1): a native <dialog> for modal
 * forms and confirmations, and the Popover API with CSS anchor positioning for
 * menus. Nothing here opens on its own.
 */
import { useEffect, useId, useRef } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { Button, IconButton } from './Button';
import type { ButtonSize, ButtonVariant } from './Button';
import { Icon } from './Icon';
import type { IconName } from './icons';

export type ModalWidth = 400 | 560 | 720;

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  icon?: IconName;
  width?: ModalWidth;
  /** Unsaved edits: Esc asks "Discard changes?" first. */
  dirty?: boolean;
  children: ReactNode;
  footer?: ReactNode;
}

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** A modal the owner opened (a form or a confirmation). Backdrop clicks do nothing. */
export function Modal({ open, onClose, title, icon, width = 560, dirty = false, children, footer }: ModalProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const titleId = useId();
  const dirtyRef = useRef(dirty);
  dirtyRef.current = dirty;

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      d.showModal();
      const target = d.querySelector<HTMLElement>('[data-autofocus]') ?? d.querySelector<HTMLElement>(`:scope .vp-modal-body ${FOCUSABLE}`);
      target?.focus();
    }
    if (!open && d.open) d.close();
  }, [open]);

  const restoreFocus = () => {
    const el = opener.current;
    opener.current = null;
    if (el?.isConnected) el.focus();
  };

  return (
    <dialog
      ref={ref}
      className="vp-dialog"
      aria-labelledby={titleId}
      onCancel={(e) => {
        // Esc. With unsaved edits, ask first; closing then goes through onClose.
        if (!dirtyRef.current) return;
        e.preventDefault();
        void confirm({ title: 'Discard changes?', body: 'Your edits will be lost.', confirmLabel: 'Discard', tone: 'danger' }).then((ok) => {
          if (ok) onClose();
        });
      }}
      onClose={() => {
        restoreFocus();
        onClose();
      }}
    >
      {open ? (
        <div className="vp-dialog-frame" style={{ width }}>
          <header className="flex items-center gap-2 px-5 pt-4 pb-3">
            {icon ? <Icon name={icon} className="text-amber" /> : null}
            <h2 id={titleId} className="min-w-0 flex-1 truncate text-lg font-semibold">
              {title}
            </h2>
            <IconButton icon="close" label="Close" size="sm" onClick={() => {
                // Same path as Esc: with dirty edits the cancel event is prevented and the discard question asks.
                if (ref.current?.dispatchEvent(new Event('cancel', { cancelable: true })) !== false) onClose();
              }} />
          </header>
          <div className="vp-modal-body min-h-0 flex-1 overflow-y-auto px-5 py-3">{children}</div>
          {footer ? <footer className="flex flex-wrap items-center justify-end gap-3 border-t border-line px-5 py-3">{footer}</footer> : null}
        </div>
      ) : null}
    </dialog>
  );
}

export interface ConfirmOptions {
  title: string;
  body?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  /** `danger`: the confirm button is red and focus starts on the safe choice. */
  tone?: 'default' | 'danger';
}

function ConfirmView({ opts, done }: { opts: ConfirmOptions; done: (ok: boolean) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const bodyId = useId();
  const danger = opts.tone === 'danger';
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    d.showModal();
    d.querySelector<HTMLElement>('[data-autofocus]')?.focus();
  }, []);
  return (
    <dialog
      ref={ref}
      className="vp-dialog"
      role="alertdialog"
      aria-labelledby={titleId}
      aria-describedby={opts.body ? bodyId : undefined}
      onCancel={() => done(false)}
    >
      <div className="vp-dialog-frame" style={{ width: 400 }}>
        <div className="px-5 pt-4 pb-3">
          <h2 id={titleId} className="text-lg font-semibold">
            {opts.title}
          </h2>
          {opts.body ? (
            <div id={bodyId} className="mt-2 text-md text-ink-2">
              {opts.body}
            </div>
          ) : null}
        </div>
        <footer className="flex justify-end gap-3 border-t border-line px-5 py-3">
          <Button data-autofocus={danger ? '' : undefined} onClick={() => done(false)}>
            {opts.cancelLabel ?? 'Cancel'}
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} data-autofocus={danger ? undefined : ''} onClick={() => done(true)}>
            {opts.confirmLabel ?? 'OK'}
          </Button>
        </footer>
      </div>
    </dialog>
  );
}

/** Ask the owner to confirm; resolves true on confirm, false on cancel or Esc. Focus returns to where it was. */
export function confirm(opts: ConfirmOptions): Promise<boolean> {
  return new Promise((resolve) => {
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const host = document.createElement('div');
    document.body.appendChild(host);
    const root = createRoot(host);
    const done = (ok: boolean) => {
      root.unmount();
      host.remove();
      if (before?.isConnected) before.focus();
      resolve(ok);
    };
    root.render(<ConfirmView opts={opts} done={done} />);
  });
}

interface PopoverButtonProps {
  label: string;
  icon?: IconName;
  variant?: ButtonVariant;
  size?: ButtonSize;
  title?: string;
  disabled?: boolean;
  /** Called each time the popover opens (load data on demand here). */
  onOpen?: () => void;
  panelClassName?: string;
  /** Receives `close` so an item can dismiss the popover. */
  children: (close: () => void) => ReactNode;
}

/** A button that opens an anchored popover below it. */
export function PopoverButton({ label, icon, variant, size = 'sm', title, disabled, onOpen, panelClassName, children }: PopoverButtonProps) {
  const raw = useId();
  const id = `pop-${raw.replace(/[^a-zA-Z0-9_-]/g, '')}`;
  const anchor = `--${id}`;
  const panelRef = useRef<HTMLDivElement>(null);
  const close = () => panelRef.current?.hidePopover();
  return (
    <>
      <Button
        // popovertarget makes Chrome set aria-expanded itself.
        {...({ popoverTarget: id } as object)}
        variant={variant}
        size={size}
        icon={icon}
        title={title}
        disabled={disabled}
        style={{ anchorName: anchor } as CSSProperties}
      >
        {label}
      </Button>
      <div
        ref={panelRef}
        id={id}
        popover="auto"
        className={`vp-popover ${panelClassName ?? ''}`}
        style={{ positionAnchor: anchor } as CSSProperties}
        onToggle={(e) => {
          if ((e as unknown as ToggleEvent).newState === 'open') onOpen?.();
        }}
      >
        {/* Scroll inside the frame, not on the popover itself. */}
        <div className="vp-popover-frame">
          <div className="max-h-[360px] overflow-y-auto p-1">{children(close)}</div>
        </div>
      </div>
    </>
  );
}

export { PopoverButton as Popover };

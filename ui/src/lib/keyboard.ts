/**
 * Global keyboard shortcuts (SPEC §18.10). One handler, one key map, one pure
 * decision function:
 *   resolveKey(key, context) -> action | null
 *
 * Single-key shortcuts never fire while typing, never take a focused control's
 * own Space/Enter, and never fire with Ctrl/Alt/Meta held. Only the chords in
 * the map (Ctrl+, Ctrl+Enter Ctrl+K) use Ctrl. While a modal dialog is open it
 * owns the keyboard. A handler that returns `false` declines the key.
 */

export type Scope = 'booth' | 'review' | 'lab';
export type Action =
  | 'closeOverlay' | 'toggleSettings' | 'perform' | 'playPause' | 'nextTake' | 'prevTake'
  | 'search' | 'help'
  | 'triageAccept' | 'triageReject' | 'triageRedo' | 'triageEdit' | 'triageComment' | 'triageAudition' | 'triagePlay';

export interface KeyBinding {
  /** `KeyboardEvent.key`, lower case for letters. */
  key: string;
  ctrl?: boolean;
  action: Action;
  /** 'everywhere' applies in every scope. */
  scope: Scope | 'everywhere';
  /** Works while typing in a field (chords and Esc only). */
  whileTyping?: boolean;
  /** Milestone that wires it. */
  milestone: string;
}

/** The §18.10.3 key map. Keep in step with the SPEC table. */
export const KEY_MAP: readonly KeyBinding[] = [
  { key: 'Escape', action: 'closeOverlay', scope: 'everywhere', whileTyping: true, milestone: 'M0' },
  { key: ',', ctrl: true, action: 'toggleSettings', scope: 'everywhere', whileTyping: true, milestone: 'M0' },
  { key: 'Enter', ctrl: true, action: 'perform', scope: 'booth', whileTyping: true, milestone: 'M0' },
  { key: ' ', action: 'playPause', scope: 'booth', milestone: 'M0' },
  { key: 'j', action: 'nextTake', scope: 'booth', milestone: 'M0' },
  { key: 'k', action: 'prevTake', scope: 'booth', milestone: 'M0' },
  { key: 'k', ctrl: true, action: 'search', scope: 'everywhere', whileTyping: true, milestone: 'M1b' },
  { key: '?', action: 'help', scope: 'everywhere', milestone: 'M1' },
  // Review triage (PLAN §4.3): Space plays, J/K move, Enter accepts.
  { key: ' ', action: 'triagePlay', scope: 'review', milestone: 'M1c' },
  { key: 'j', action: 'nextTake', scope: 'review', milestone: 'M1c' },
  { key: 'k', action: 'prevTake', scope: 'review', milestone: 'M1c' },
  { key: 'Enter', action: 'triageAccept', scope: 'review', milestone: 'M1c' },
  { key: 'x', action: 'triageReject', scope: 'review', milestone: 'M1c' },
  { key: 'r', action: 'triageRedo', scope: 'review', milestone: 'M1c' },
  { key: 'e', action: 'triageEdit', scope: 'review', milestone: 'M1c' },
  { key: 'c', action: 'triageComment', scope: 'review', milestone: 'M1c' },
  { key: 'a', action: 'triageAudition', scope: 'review', milestone: 'M1c' },
  { key: 'p', action: 'triagePlay', scope: 'review', milestone: 'M1c' },
];

export interface KeyContext {
  scope: Scope;
  /** Focus is in a text field (see `isTyping`). */
  typing: boolean;
  /** Focus is on a control that uses Space/Enter itself (see `activatesOnSpace`). */
  onControl: boolean;
  /** A modal dialog is open. */
  modalOpen: boolean;
  /** A popover is open (it closes itself on Esc). */
  popoverOpen: boolean;
}

export interface KeyInput {
  key: string;
  ctrlKey?: boolean;
  altKey?: boolean;
  metaKey?: boolean;
  defaultPrevented?: boolean;
  isComposing?: boolean;
}

/** Decide what a key press means. Pure. */
export function resolveKey(input: KeyInput, ctx: KeyContext): Action | null {
  if (input.defaultPrevented || input.isComposing) return null;
  if (ctx.modalOpen) return null;
  const key = input.key.length === 1 ? input.key.toLowerCase() : input.key;
  const ctrl = Boolean(input.ctrlKey || input.metaKey);
  if (key === 'Escape') return ctx.popoverOpen || input.altKey || ctrl ? null : 'closeOverlay';
  for (const b of KEY_MAP) {
    if (b.key !== key || Boolean(b.ctrl) !== ctrl) continue;
    if (b.scope !== 'everywhere' && b.scope !== ctx.scope) continue;
    if (input.altKey) continue;
    if (ctx.typing && !b.whileTyping) continue;
    // Plain Space and Enter belong to a focused control.
    if (!b.ctrl && (key === ' ' || key === 'Enter') && ctx.onControl) continue;
    return b.action;
  }
  return null;
}

export type ShortcutHandlers = Partial<Record<Action, () => boolean | void>>;

export function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  const tag = target.tagName;
  if (tag === 'TEXTAREA' || tag === 'SELECT') return true;
  if (tag !== 'INPUT') return false;
  const type = (target as HTMLInputElement).type;
  return !['button', 'checkbox', 'radio', 'range', 'submit', 'reset'].includes(type);
}

export function activatesOnSpace(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.closest(
    'button, a[href], input, select, textarea, summary, [role="button"], [role="switch"], [role="tab"], '
    + '[role="radio"], [role="checkbox"], [role="slider"], [role="option"], [role="menuitem"]',
  ) !== null;
}

/** Install the global handler; returns the uninstaller. `scope` is read on each key. */
export function installShortcuts(handlers: ShortcutHandlers, scope: () => Scope = () => 'booth'): () => void {
  const listener = (e: KeyboardEvent): void => {
    const action = resolveKey(e, {
      scope: scope(),
      typing: isTyping(e.target),
      onControl: activatesOnSpace(e.target),
      modalOpen: document.querySelector('dialog:modal') !== null,
      popoverOpen: document.querySelector(':popover-open') !== null,
    });
    const run = action ? handlers[action] : undefined;
    if (run && run() !== false) e.preventDefault();
  };
  window.addEventListener('keydown', listener);
  return () => window.removeEventListener('keydown', listener);
}

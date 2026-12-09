import { useId } from 'react';
import type { ButtonHTMLAttributes, ReactNode, Ref } from 'react';
import { Icon } from './Icon';
import type { IconName } from './icons';

export type ButtonVariant = 'primary' | 'secondary' | 'quiet' | 'danger';
export type ButtonSize = 'sm' | 'md' | 'lg';

interface CommonProps {
  variant?: ButtonVariant;
  size?: ButtonSize;
  /** Request in flight: disabled, aria-busy, the icon becomes a spinner. */
  busy?: boolean;
  /** Toggle state (sets aria-pressed; raised fill with ink). */
  pressed?: boolean;
  /** Keys, e.g. "Ctrl+Enter": sets aria-keyshortcuts and is added to the title. */
  shortcut?: string;
  ref?: Ref<HTMLButtonElement>;
}

const SIZE: Record<ButtonSize, string> = {
  sm: 'h-7 px-2.5 text-sm gap-1.5',
  md: 'h-8 px-3 text-md gap-2',
  lg: 'h-10 px-4 text-lg gap-2',
};
const SQUARE: Record<ButtonSize, string> = { sm: 'size-7', md: 'size-8', lg: 'size-10' };

const VARIANT: Record<ButtonVariant, string> = {
  primary: 'bg-amber text-amber-ink hover:bg-amber-hover border border-transparent',
  secondary: 'bg-surface text-ink border border-line-strong hover:bg-hover',
  quiet: 'bg-transparent text-ink-2 hover:text-ink hover:bg-hover border border-transparent',
  danger: 'bg-surface text-fail border border-fail hover:bg-fail-wash',
};
const PRESSED = 'bg-raised text-ink border border-line-strong hover:bg-raised';

const BASE =
  'inline-flex shrink-0 items-center justify-center rounded-md font-medium select-none ' +
  'transition-colors duration-[var(--vp-dur-fast)] disabled:opacity-40 disabled:cursor-not-allowed';

/** Class list for a button; shared with PlayButton. */
export function buttonClasses(
  variant: ButtonVariant,
  size: ButtonSize,
  pressed: boolean | undefined,
  square: boolean,
  extra?: string,
  look?: string,
): string {
  const parts = [BASE, square ? SQUARE[size] : SIZE[size], look ?? (pressed ? PRESSED : VARIANT[variant])];
  if (extra) parts.push(extra);
  return parts.join(' ');
}

/** Title text: the label or reason, with the shortcut appended. */
export function titleWith(title: string | undefined, shortcut: string | undefined): string | undefined {
  if (!shortcut) return title;
  return title ? `${title} (${shortcut})` : `(${shortcut})`;
}

export function Spinner() {
  return <span className="vp-spinner" aria-hidden="true" />;
}

interface ButtonProps extends CommonProps, Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
  icon?: IconName;
  /** The wait or cost on the button, drawn as " · {note}"; text comes from SPEC 10 / 5, never invented. */
  note?: string;
  children?: ReactNode;
}

/**
 * The button (SPEC 18.7.1-18.7.2). `type="button"` unless told otherwise. A
 * disabled button says why in its `title`.
 */
export function Button({
  variant = 'secondary',
  size = 'md',
  icon,
  busy = false,
  pressed,
  note,
  shortcut,
  className,
  disabled,
  type = 'button',
  title,
  children,
  ref,
  ...rest
}: ButtonProps) {
  const noteId = useId();
  const describedBy = [rest['aria-describedby'], note ? noteId : undefined].filter(Boolean).join(' ') || undefined;
  return (
    <button
      {...rest}
      ref={ref}
      type={type}
      className={buttonClasses(variant, size, pressed, false, className)}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      aria-pressed={pressed}
      aria-keyshortcuts={shortcut}
      aria-describedby={describedBy}
      title={titleWith(title, shortcut)}
    >
      {busy ? <Spinner /> : icon ? <Icon name={icon} /> : null}
      {children !== undefined && children !== null ? <span>{children}</span> : null}
      {note ? (
        <span id={noteId} className="font-normal opacity-80 max-[480px]:basis-full">
          {' · '}
          {note}
        </span>
      ) : null}
    </button>
  );
}

interface IconButtonProps extends CommonProps, Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children' | 'title'> {
  icon: IconName;
  /** Accessible name; also the tooltip. */
  label: string;
  /** Why it is disabled, shown in place of the label as the tooltip. */
  disabledReason?: string;
}

/** Square icon-only button; `label` is both aria-label and title. */
export function IconButton({
  icon,
  label,
  variant = 'quiet',
  size = 'md',
  busy = false,
  pressed,
  shortcut,
  disabledReason,
  className,
  disabled,
  type = 'button',
  ref,
  ...rest
}: IconButtonProps) {
  return (
    <button
      {...rest}
      ref={ref}
      type={type}
      className={buttonClasses(variant, size, pressed, true, className)}
      disabled={disabled || busy}
      aria-label={label}
      title={titleWith(disabled && disabledReason ? disabledReason : label, shortcut)}
      aria-busy={busy || undefined}
      aria-pressed={pressed}
      aria-keyshortcuts={shortcut}
    >
      {busy ? <Spinner /> : <Icon name={icon} />}
    </button>
  );
}

import type { ButtonHTMLAttributes, Ref } from 'react';
import { buttonClasses, type ButtonSize } from './Button';
import { Icon } from './Icon';

interface PlayButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children' | 'title' | 'onToggle'> {
  /** What plays, e.g. "line 12": the label reads "Play line 12" / "Pause line 12". */
  what: string;
  playing: boolean;
  onToggle: () => void;
  size?: ButtonSize;
  ref?: Ref<HTMLButtonElement>;
}

/**
 * Play/pause toggle (SPEC 18.7.1): secondary with a teal icon at rest, a teal
 * fill with a teal-ink icon while playing.
 */
export function PlayButton({ what, playing, onToggle, size = 'md', className, disabled, type = 'button', ref, ...rest }: PlayButtonProps) {
  const label = `${playing ? 'Pause' : 'Play'} ${what}`;
  const look = playing
    ? 'bg-teal text-teal-ink border border-transparent hover:bg-teal-hover'
    : 'bg-surface text-teal border border-line-strong hover:bg-hover';
  const classes = buttonClasses('secondary', size, undefined, true, className, look);
  return (
    <button
      {...rest}
      ref={ref}
      type={type}
      className={classes}
      disabled={disabled}
      aria-pressed={playing}
      aria-label={label}
      title={label}
      onClick={onToggle}
    >
      <Icon name={playing ? 'pause' : 'play'} />
    </button>
  );
}

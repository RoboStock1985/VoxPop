import { memo } from 'react';
import { ICON_PATHS, type IconName } from './icons';

interface IconProps {
  name: IconName;
  /** Pixel size; the stroke scales so it is 1.75 at 20 px. */
  size?: number;
  className?: string;
  /** Accessible name; without it the icon is decorative (aria-hidden). */
  title?: string;
}

/** An inline SVG icon in currentColor: 24-unit viewBox, round caps and joins (SPEC §18.5.5). */
export const Icon = memo(function Icon({ name, size = 20, className, title }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75 * (20 / size)}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className ? `shrink-0 ${className}` : 'shrink-0'}
      role={title ? 'img' : undefined}
      aria-hidden={title ? undefined : true}
      focusable="false"
    >
      {title ? <title>{title}</title> : null}
      {ICON_PATHS[name].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
});

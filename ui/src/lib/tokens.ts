/**
 * Design tokens (SPEC 18.3, 18.2). The values live in `index.css` (`@theme static`);
 * this module holds no colour literal. Code that needs a token reads it from the
 * document with `cssVar('--color-amber')`.
 */

/** The computed value of a CSS custom property on <html>, trimmed ('' if unset). */
export function cssVar(name: string, el?: Element): string {
  const target = el ?? document.documentElement;
  return getComputedStyle(target).getPropertyValue(name).trim();
}

/** Motion durations in milliseconds, for code that must mirror the CSS tokens. */
export const MOTION_MS = {
  press: 80,
  fast: 140,
  enter: 200,
  pulse: 1600,
  indeterminate: 1400,
  spin: 900,
} as const;

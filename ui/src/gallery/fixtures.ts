/** Gallery fixtures (SPEC 18.11.1): fixed data, British text from the plan; no API is called. */
import type { IconName } from '../kit/icons';
import type { Verdict, Licence } from '../kit/Badge';

export const BOOK_TITLE = 'The Long Quiet';
export const READING_PARAGRAPH =
  'Night came in off the estuary like a slow tide of ink. The lamps along the quay were lit one by one, ' +
  'and in the narrow rooms above the chandlers the last of the daylight was folded away like a map no one would need again.';

export const COLOUR_TOKENS = [
  'bg', 'surface', 'raised', 'sunken', 'hover', 'line', 'line-strong', 'ink', 'ink-2', 'ink-3',
  'amber', 'amber-hover', 'amber-ink', 'teal', 'teal-hover', 'teal-ink', 'pass', 'fail', 'fail-ink',
  'onair', 'onair-ink', 'onair-off', 'backdrop', 'amber-wash', 'teal-wash', 'pass-wash', 'fail-wash',
] as const;

export const TYPE_SCALE = [
  { name: 'text-xs', px: 12 },
  { name: 'text-sm', px: 13 },
  { name: 'text-md', px: 14 },
  { name: 'text-lg', px: 16 },
  { name: 'text-xl', px: 20 },
  { name: 'text-2xl', px: 24 },
  { name: 'text-3xl', px: 32 },
] as const;

export const SPACING_STEPS = [1, 2, 3, 4, 6, 8, 12, 16] as const;
export const RADII = [
  { name: 'sm', px: 4 },
  { name: 'md', px: 6 },
  { name: 'lg', px: 10 },
  { name: 'full', px: 9999 },
] as const;
export const CONTROL_HEIGHTS = [
  { name: 'sm', px: 28 },
  { name: 'md', px: 32 },
  { name: 'lg', px: 40 },
] as const;

export const MOTION_TOKENS = [
  { name: 'press', ms: 80 },
  { name: 'fast', ms: 140 },
  { name: 'enter', ms: 200 },
  { name: 'pulse', ms: 1600 },
  { name: 'indeterminate', ms: 1400 },
  { name: 'spin', ms: 900 },
] as const;
export const EASINGS = ['ease-out', 'ease-in', 'ease-in-out'] as const;

export const ICON_SIZES = [16, 24, 32, 48, 64, 128, 256] as const;
export const APP_ICONS = [
  { name: 'voxpop.svg', src: '/voxpop.svg' },
  { name: 'voxpop-small.svg', src: '/voxpop-small.svg' },
] as const;

export const ICON_NAMES: readonly IconName[] = [
  'play', 'pause', 'stop', 'close', 'check', 'cross', 'minus', 'plus', 'warning', 'info',
  'chevron-down', 'chevron-right', 'settings', 'search', 'mic', 'headphones', 'retry', 'reset',
  'folder', 'copy', 'external', 'more', 'gpu', 'clock', 'messages', 'keyboard',
];

export const ENGINES = [
  { id: 'fake-tts', label: 'Fake workers' },
  { id: 'voxcpm2', label: 'VoxCPM2' },
  { id: 'kokoro', label: 'Kokoro' },
] as const;

export const FIXTURE_PATHS = {
  library: 'D:\VoxPop\Library',
  models: '\\wsl.localhost\Ubuntu\home\dave\voxpop\models',
} as const;

export const NOTE_LIMIT = 40;
export const NOTE_AT_LIMIT = 'Night came in off the estuary like a slow tide';
export const NOTE_OVER_LIMIT = 'Night came in off the estuary like a slow tide of ink, quietly.';

export const VERDICTS: readonly Verdict[] = ['pass', 'listen', 'retry', 'not_run', 'not_measurable'];
export const LICENCES: readonly Licence[] = ['production', 'conditional', 'evaluation_only'];

export const SEGMENT_OPTIONS = [
  { value: 'line', label: 'Line' },
  { value: 'paragraph', label: 'Paragraph' },
  { value: 'chapter', label: 'Chapter' },
] as const;

/** Memory in MiB (RTX 5090: 32 GB). */
export const MEMORY_METER = {
  totalMb: 32768,
  parts: [
    { name: 'other apps', amount: 4915, tone: 'ink-3' as const },
    { name: 'VoxPop', amount: 11878, tone: 'amber' as const },
  ],
};

export const SPEND_LEVELS = [50, 85, 100] as const;

/**
 * The M0 icon set (SPEC §18.5.5): 24-unit viewBox, stroked paths in currentColor.
 * Path rule: absolute commands only (M L H V C Q A Z), every number within 0..24.
 */
export const ICON_PATHS = {
  play: ['M7 4.5 L19 12 L7 19.5 Z'],
  pause: ['M8 5 V19', 'M16 5 V19'],
  stop: ['M6 6 H18 V18 H6 Z'],
  close: ['M5 5 L19 19', 'M19 5 L5 19'],
  check: ['M4.5 12.5 L9.5 17.5 L19.5 7'],
  cross: ['M6 6 L18 18', 'M18 6 L6 18'],
  minus: ['M5 12 H19'],
  plus: ['M12 5 V19', 'M5 12 H19'],
  warning: ['M12 3.5 L22 20.5 H2 Z', 'M12 10 V14.5', 'M12 17.5 V17.6'],
  info: ['M12 3 A9 9 0 1 0 12 21 A9 9 0 1 0 12 3 Z', 'M12 11 V16.5', 'M12 7.5 V7.6'],
  'chevron-down': ['M6 9 L12 15 L18 9'],
  'chevron-right': ['M9 6 L15 12 L9 18'],
  settings: [
    'M4 7 H20',
    'M4 12 H20',
    'M4 17 H20',
    'M9 5 V9',
    'M15 10 V14',
    'M8 15 V19',
  ],
  search: ['M10.5 3.5 A7 7 0 1 0 10.5 17.5 A7 7 0 1 0 10.5 3.5 Z', 'M15.5 15.5 L20.5 20.5'],
  mic: [
    'M9 4 Q9 2.5 12 2.5 Q15 2.5 15 4 V11 Q15 14.5 12 14.5 Q9 14.5 9 11 Z',
    'M5.5 11 Q5.5 17.5 12 17.5 Q18.5 17.5 18.5 11',
    'M12 17.5 V21.5',
  ],
  headphones: [
    'M4 17 V12 A8 8 0 0 1 20 12 V17',
    'M4 14 H7 V20 H4 Z',
    'M17 14 H20 V20 H17 Z',
  ],
  retry: ['M19.5 12 A7.5 7.5 0 1 1 17.3 6.7', 'M18 3 V7.5 H13.5'],
  reset: ['M4.5 12 A7.5 7.5 0 1 0 6.7 6.7', 'M6 3 V7.5 H10.5'],
  folder: ['M3 6.5 Q3 5 4.5 5 H9.5 L12 8 H19.5 Q21 8 21 9.5 V17.5 Q21 19 19.5 19 H4.5 Q3 19 3 17.5 Z'],
  copy: ['M8.5 8.5 H19 V20 H8.5 Z', 'M5 15.5 V4 H15.5'],
  external: ['M13 4 H20 V11', 'M20 4 L10.5 13.5', 'M18 14.5 V19 Q18 20 17 20 H5 Q4 20 4 19 V7 Q4 6 5 6 H9.5'],
  more: ['M5 12 V12.1', 'M12 12 V12.1', 'M19 12 V12.1'],
  gpu: [
    'M3 7 H21 V17 H3 Z',
    'M7 17 V20',
    'M12 17 V20',
    'M16 17 V20',
    'M9.5 12 A2.5 2.5 0 1 0 14.5 12 A2.5 2.5 0 1 0 9.5 12 Z',
  ],
  clock: ['M12 3 A9 9 0 1 0 12 21 A9 9 0 1 0 12 3 Z', 'M12 7 V12 L15.5 14'],
  messages: ['M4 5 H20 V16 H11 L6.5 20 V16 H4 Z', 'M8 9.5 H16', 'M8 12.5 H13'],
  keyboard: [
    'M2.5 6.5 H21.5 V17.5 H2.5 Z',
    'M6 10 V10.1',
    'M10 10 V10.1',
    'M14 10 V10.1',
    'M18 10 V10.1',
    'M7 14 H17',
  ],
} as const satisfies Record<string, readonly string[]>;

export type IconName = keyof typeof ICON_PATHS;

export const ICON_NAMES = Object.keys(ICON_PATHS) as IconName[];

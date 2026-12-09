import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { ICON_NAMES, ICON_PATHS } from '../src/kit/icons.ts';

const M0 = [
  'play', 'pause', 'stop', 'close', 'check', 'cross', 'minus', 'plus', 'warning', 'info',
  'chevron-down', 'chevron-right', 'settings', 'search', 'mic', 'headphones', 'retry', 'reset',
  'folder', 'copy', 'external', 'more', 'gpu', 'clock', 'messages', 'keyboard',
];

describe('icons', () => {
  it('has every M0 name', () => {
    for (const n of M0) assert.ok(n in ICON_PATHS, `missing icon ${n}`);
  });

  for (const name of ICON_NAMES) {
    it(`${name}: absolute commands only, numbers within 0..24`, () => {
      const paths: readonly string[] = ICON_PATHS[name];
      assert.ok(paths.length > 0);
      for (const d of paths) {
        assert.match(d, /^[MLHVCQAZ0-9 .]+$/, `bad characters in ${d}`);
        assert.ok(/^M/.test(d), 'starts with M');
        for (const n of d.match(/[0-9]+(?:\.[0-9]+)?|\.[0-9]+/g) ?? []) {
          const v = Number(n);
          assert.ok(v >= 0 && v <= 24, `${n} out of range in ${d}`);
        }
      }
    });
  }
});

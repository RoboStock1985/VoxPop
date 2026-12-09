import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  baseName,
  clamp,
  fmtBytes,
  fmtClock,
  fmtCountdown,
  fmtEta,
  fmtGb,
  fmtSeconds,
  fmtTimecode,
  MAX_SEED,
  plural,
  randomSeed,
  roundTo,
  wordCount,
} from '../src/lib/format.ts';

describe('format helpers', () => {
  it('rounds to a step without float noise', () => {
    assert.equal(roundTo(2.26, 0.5), 2.5);
    assert.equal(roundTo(0.1 + 0.2, 0.1), 0.3);
    assert.equal(roundTo(17.4, 1), 17);
    assert.equal(clamp(150, 1, 120), 120);
  });

  it('formats lengths, clocks, ETAs and countdowns', () => {
    assert.equal(fmtSeconds(4), '4 s');
    assert.equal(fmtSeconds(2.5), '2.5 s');
    assert.equal(fmtSeconds(90), '1:30');
    assert.equal(fmtClock(7.9), '0:07');
    assert.equal(fmtClock(723), '12:03');
    assert.equal(fmtEta(null), '');
    assert.equal(fmtEta(44.6), '~45 s');
    assert.equal(fmtEta(185), '~3 min');
    assert.equal(fmtEta(4320), '~1 h 12 min');
    assert.equal(fmtEta(3600), '~1 h');
    assert.equal(fmtCountdown(61.2), '1:02');
    assert.equal(fmtCountdown(3725), '1:02:05');
    assert.equal(fmtGb(7782), '7.6');
    assert.equal(fmtBytes(1536), '2 KB');
    assert.equal(fmtBytes(5 * 1024 * 1024), '5.0 MB');
  });

  it('counts words, pluralises and takes base names of both path styles', () => {
    assert.equal(wordCount('  heavy   oak door  '), 3);
    assert.equal(wordCount(''), 0);
    assert.equal(plural(1, 'job'), '1 job');
    assert.equal(plural(3, 'take'), '3 takes');
    assert.equal(baseName('C:\\Users\\me\\Music\\x.wav'), 'x.wav');
    assert.equal(baseName('/mnt/c/a/b.flac'), 'b.flac');
  });

  it('rolls seeds in the 31-bit range', () => {
    for (let i = 0; i < 200; i++) {
      const s = randomSeed();
      assert.ok(Number.isInteger(s) && s >= 0 && s <= MAX_SEED);
    }
  });

  it('formats timecodes', () => {
    assert.equal(fmtTimecode(0), '0:00');
    assert.equal(fmtTimecode(4.2, true), '0:04.2');
    assert.equal(fmtTimecode(4.29, true), '0:04.2');
    assert.equal(fmtTimecode(59.99), '0:59');
    assert.equal(fmtTimecode(60), '1:00');
    assert.equal(fmtTimecode(723), '12:03');
    assert.equal(fmtTimecode(3599.9), '59:59');
    assert.equal(fmtTimecode(3600), '1:00:00');
    assert.equal(fmtTimecode(3725.5, true), '1:02:05.5');
    assert.equal(fmtTimecode(-3), '0:00');
    assert.equal(fmtTimecode(Number.NaN), '—');
  });
});

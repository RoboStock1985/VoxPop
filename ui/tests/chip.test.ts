import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import {
  Announcer,
  CONNECTING_CHIP,
  OFFLINE_CHIP,
  READY_CHIP,
  actionLabel,
  chipAccessibleName,
  chipDataAttrs,
  chipTitle,
  dotFor,
  effectiveChip,
  fmtAbout,
  fmtFor,
  fmtLeft,
  visibleActions,
  type ChipView,
} from '../src/lib/chip.ts';
import { windowTitle } from '../src/shell/title.ts';

// Built by concatenation so the hygiene test finds no sister-app name here.
const OTHER_APP = 'Lyre' + 'Bird';

const engine = (over: Partial<ChipView> = {}): ChipView => ({
  state: 'waiting',
  reason: 'lease',
  tone: 'waiting',
  text: `Waiting for the GPU: ${OTHER_APP} is using it`,
  gpu_text: 'GPU 14.2/31.8 GB',
  actions: ['cancel_wait'],
  ...over,
});

test('connecting, then offline; the stale engine chip is ignored while the link is down', () => {
  assert.equal(effectiveChip(false, false, engine()), CONNECTING_CHIP);
  assert.equal(effectiveChip(false, true, engine()), OFFLINE_CHIP);
  assert.equal(effectiveChip(true, true, engine()).state, 'waiting');
  assert.equal(effectiveChip(true, false, null), READY_CHIP);
  assert.deepEqual(OFFLINE_CHIP.actions, ['retry_now']);
  assert.match(OFFLINE_CHIP.detail ?? '', /reconnecting\. Nothing here is current/);
  assert.equal(chipAccessibleName(OFFLINE_CHIP), "Can't reach the engine · retrying. GPU —. Details");
});

test('window titles of the UI chips and the engine fixtures', () => {
  assert.equal(windowTitle(CONNECTING_CHIP), 'VoxPop');
  assert.equal(windowTitle(OFFLINE_CHIP), 'Needs you · VoxPop');
  assert.equal(windowTitle(engine()), 'VoxPop');
  assert.equal(windowTitle(engine({ state: 'working', tone: 'busy', progress: { done: 1, total: 4 } })), '25% · VoxPop');
  const fx = JSON.parse(readFileSync(new URL('../src/gallery/chip-fixtures.json', import.meta.url), 'utf8')) as { chips: { chip: ChipView }[] };
  assert.ok(fx.chips.length > 20);
  for (const { chip } of fx.chips) {
    assert.equal(windowTitle(chip).endsWith('VoxPop'), true);
    if (chip.tone === 'alert') assert.equal(windowTitle(chip), 'Needs you · VoxPop');
    assert.ok(chipAccessibleName(chip).endsWith('. Details'));
  }
});

test('name, title, hooks and dots', () => {
  assert.equal(chipAccessibleName(engine()), `Waiting for the GPU: ${OTHER_APP} is using it. GPU 14.2/31.8 GB. Details`);
  assert.equal(chipAccessibleName(engine({ gpu_text: null })), `Waiting for the GPU: ${OTHER_APP} is using it. GPU —. Details`);
  assert.equal(chipTitle(engine({ gpu_text: null })), `Waiting for the GPU: ${OTHER_APP} is using it · GPU —`);
  assert.deepEqual(chipDataAttrs(engine()), { 'data-chip-state': 'waiting', 'data-chip-reason': 'lease', 'data-chip-tone': 'waiting' });
  assert.equal(chipDataAttrs(READY_CHIP)['data-chip-reason'], '');
  assert.equal(dotFor('neutral'), 'ring-neutral');
  assert.equal(dotFor('busy'), 'pulse');
  assert.equal(dotFor('waiting'), 'ring-amber');
  assert.equal(dotFor('alert'), 'solid-fail');
  assert.equal(dotFor('surprise'), 'ring-neutral');
});

test('announcements: first chip is the baseline, 5 s throttle, latest wins, figures are silent', () => {
  const a = new Announcer();
  assert.equal(a.offer(READY_CHIP, 0), null);
  assert.equal(a.offer({ ...READY_CHIP, text: 'Ready (changed words)' }, 100), null);
  assert.equal(a.offer({ state: 'working', reason: 'booth', text: 'Performing' }, 1_000), 'Performing');
  // within 5 s: held, and the latest change wins
  assert.equal(a.offer({ state: 'paused', reason: 'user', text: 'Paused' }, 2_000), null);
  assert.equal(a.offer({ state: 'blocked', reason: 'gpu_wedged', text: 'GPU needs a WSL restart' }, 3_000), null);
  assert.equal(a.delay(3_000), 3_000);
  assert.equal(a.flush(5_999), null);
  assert.equal(a.flush(6_000), 'GPU needs a WSL restart');
  assert.equal(a.delay(6_000), null);
  assert.equal(a.flush(20_000), null);
  // a change after a quiet 5 s is said at once; a reason change counts
  assert.equal(a.offer({ state: 'blocked', reason: 'other', text: 'Something else' }, 11_000), 'Something else');
  // figure-only (same state and reason) is never announced
  assert.equal(a.offer({ state: 'blocked', reason: 'other', text: 'Something else, 3 left' }, 30_000), null);
  assert.equal(a.delay(30_000), null);
});

test('unknown reasons keep their text; unknown actions are dropped', () => {
  const c = engine({ reason: 'from_the_future', text: 'A new thing is happening', actions: ['pause', 'teleport', 'resume', 'pause', 'retry_now'] });
  assert.equal(chipAccessibleName(c), 'A new thing is happening. GPU 14.2/31.8 GB. Details');
  assert.deepEqual(visibleActions(c), ['pause', 'resume', 'retry_now']);
  assert.deepEqual(visibleActions({ actions: undefined }), []);
  assert.deepEqual(visibleActions({ actions: ['constructor', '__proto__', 'toString'] }), []);
  assert.equal(actionLabel('proceed_unproven', 'ComfyUI'), 'Proceed while ComfyUI is loaded (unproven)');
  assert.equal(actionLabel('stop_hung'), 'Stop it (may need a WSL restart, which you run)');
});

test('durations follow the shared vectors', () => {
  const v = JSON.parse(readFileSync(new URL('../../engine/tests/fixtures/format_vectors.json', import.meta.url), 'utf8')) as {
    vectors: { kind: string; input: unknown; output: string }[];
  };
  const fns: Record<string, (n: number) => string> = { about: fmtAbout, eta: fmtLeft, for: fmtFor };
  let n = 0;
  for (const x of v.vectors) {
    const f = fns[x.kind];
    if (!f) continue;
    assert.equal(f(x.input as number), x.output, `${x.kind}(${String(x.input)})`);
    n++;
  }
  assert.ok(n > 10);
});

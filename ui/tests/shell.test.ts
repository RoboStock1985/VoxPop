import assert from 'node:assert/strict';
import { test } from 'node:test';
import { hashForRoom, nextTabIndex, roomFromHash, unseenLabel, windowTitle, type ChipLike } from '../src/shell/title.ts';

const chip = (over: Partial<ChipLike>): ChipLike => ({ state: 'idle', tone: 'neutral', text: 'Ready', ...over });

test('window title follows the chip', () => {
  assert.equal(windowTitle(null), 'VoxPop');
  assert.equal(windowTitle(chip({})), 'VoxPop');
  assert.equal(windowTitle(chip({ state: 'blocked', tone: 'alert' })), 'Needs you · VoxPop');
  assert.equal(windowTitle(chip({ state: 'working', tone: 'busy', progress: { done: 312, total: 1840 } })), '16% · VoxPop');
  assert.equal(windowTitle(chip({ state: 'working', tone: 'busy', progress: null })), 'VoxPop');
  assert.equal(windowTitle(chip({ state: 'paused', tone: 'waiting' })), 'Paused · VoxPop');
  assert.equal(windowTitle(chip({ state: 'paused', tone: 'alert' })), 'Needs you · VoxPop');
});

test('hash routes', () => {
  assert.equal(roomFromHash(''), 'booth');
  assert.equal(roomFromHash('#k=abc'), 'booth');
  assert.equal(roomFromHash('#/nowhere'), 'booth');
  assert.equal(roomFromHash('#/lab'), 'lab');
  assert.equal(hashForRoom('voices'), '#/voices');
});

test('tab keys wrap and jump', () => {
  assert.equal(nextTabIndex('ArrowRight', 2, 3), 0);
  assert.equal(nextTabIndex('ArrowLeft', 0, 3), 2);
  assert.equal(nextTabIndex('Home', 2, 3), 0);
  assert.equal(nextTabIndex('End', 0, 3), 2);
  assert.equal(nextTabIndex('a', 0, 3), null);
});

test('unseen error count caps at 9+', () => {
  assert.equal(unseenLabel(3), '3');
  assert.equal(unseenLabel(10), '9+');
});

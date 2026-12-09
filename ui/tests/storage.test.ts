import assert from 'node:assert/strict';
import { beforeEach, describe, it } from 'node:test';
import { loadJson, saveJson } from '../src/lib/storage.ts';

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null;

beforeEach(() => window.localStorage.clear());

describe('saved values', () => {
  it('stores under the voxpop. prefix and reads them back', () => {
    saveJson('booth.draft', { text: 'Hello' });
    assert.equal(window.localStorage.getItem('voxpop.booth.draft'), JSON.stringify({ text: 'Hello' }));
    assert.deepEqual(loadJson('booth.draft', isRecord), { text: 'Hello' });
  });

  it('does not adopt LyreBird or MusicPrompter keys (no legacy migration)', () => {
    window.localStorage.setItem('lyrebird.studio', JSON.stringify({ kind: 'sfx' }));
    window.localStorage.setItem('musicprompter.studio', JSON.stringify({ kind: 'sfx' }));
    assert.equal(loadJson('studio', isRecord), null);
    assert.notEqual(window.localStorage.getItem('lyrebird.studio'), null);
    assert.notEqual(window.localStorage.getItem('musicprompter.studio'), null);
  });

  it('ignores a value the guard rejects or that is not JSON', () => {
    window.localStorage.setItem('voxpop.x', '"a string"');
    assert.equal(loadJson('x', isRecord), null);
    window.localStorage.setItem('voxpop.x', '{broken');
    assert.equal(loadJson('x', isRecord), null);
  });
});

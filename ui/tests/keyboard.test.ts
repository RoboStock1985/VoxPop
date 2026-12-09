import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { KEY_MAP, resolveKey, type KeyContext, type Scope } from '../src/lib/keyboard.ts';

const SCOPES: Scope[] = ['booth', 'review', 'lab'];
const base = (scope: Scope): KeyContext => ({ scope, typing: false, onControl: false, modalOpen: false, popoverOpen: false });
const press = (b: { key: string; ctrl?: boolean }) => ({ key: b.key, ctrlKey: Boolean(b.ctrl) });

describe('key map', () => {
  it('has no clash within a scope (scope plus everywhere)', () => {
    for (const scope of SCOPES) {
      const seen = new Map<string, string>();
      for (const b of KEY_MAP.filter((x) => x.scope === 'everywhere' || x.scope === scope)) {
        const id = `${b.ctrl ? 'ctrl+' : ''}${b.key}`;
        assert.equal(seen.get(id), undefined, `${id} used twice in ${scope}: ${seen.get(id)} and ${b.action}`);
        seen.set(id, b.action);
      }
    }
  });

  it('resolves every binding in its scope', () => {
    for (const b of KEY_MAP) {
      const scopes = b.scope === 'everywhere' ? SCOPES : [b.scope];
      for (const scope of scopes) assert.equal(resolveKey(press(b), base(scope)), b.action, `${b.key} in ${scope}`);
    }
  });

  it('does not resolve scoped bindings in other scopes', () => {
    for (const b of KEY_MAP.filter((x) => x.scope !== 'everywhere')) {
      for (const scope of SCOPES.filter((s) => s !== b.scope)) {
        const own = KEY_MAP.some((x) => x.key === b.key && Boolean(x.ctrl) === Boolean(b.ctrl) && (x.scope === 'everywhere' || x.scope === scope));
        if (!own) assert.equal(resolveKey(press(b), base(scope)), null, `${b.key} leaked into ${scope}`);
      }
    }
  });

  it('matches the SPEC M0 keys', () => {
    const b = base('booth');
    assert.equal(resolveKey({ key: 'Escape' }, b), 'closeOverlay');
    assert.equal(resolveKey({ key: ',', ctrlKey: true }, b), 'toggleSettings');
    assert.equal(resolveKey({ key: 'Enter', ctrlKey: true }, b), 'perform');
    assert.equal(resolveKey({ key: ' ' }, b), 'playPause');
    assert.equal(resolveKey({ key: 'J' }, b), 'nextTake');
    assert.equal(resolveKey({ key: 'k' }, b), 'prevTake');
  });
});

describe('typing and modifiers', () => {
  it('typing never triggers Space or J/K or any plain key', () => {
    for (const scope of SCOPES) {
      for (const b of KEY_MAP.filter((x) => !x.whileTyping)) {
        assert.equal(resolveKey(press(b), { ...base(scope), typing: true }), null, `${b.key} fired while typing in ${scope}`);
      }
      for (const key of [' ', 'j', 'k', 'J', 'K']) assert.equal(resolveKey({ key }, { ...base(scope), typing: true }), null);
    }
  });

  it('chords and Esc still work while typing', () => {
    const t = { ...base('booth'), typing: true };
    assert.equal(resolveKey({ key: ',', ctrlKey: true }, t), 'toggleSettings');
    assert.equal(resolveKey({ key: 'Enter', ctrlKey: true }, t), 'perform');
    assert.equal(resolveKey({ key: 'Escape' }, t), 'closeOverlay');
    assert.equal(resolveKey({ key: 'Enter', ctrlKey: true }, { ...t, scope: 'review' }), null);
  });

  it('plain keys ignore Ctrl, Alt and Meta', () => {
    for (const mod of ['ctrlKey', 'altKey', 'metaKey'] as const) {
      for (const key of [' ', 'j', 'k', '?']) {
        const r = resolveKey({ key, [mod]: true }, base('booth'));
        assert.ok(r === null || r === 'search', `${key}+${mod} gave ${r}`);
      }
    }
  });

  it('a focused control keeps its own Space and Enter', () => {
    assert.equal(resolveKey({ key: ' ' }, { ...base('booth'), onControl: true }), null);
    assert.equal(resolveKey({ key: 'Enter' }, { ...base('review'), onControl: true }), null);
    assert.equal(resolveKey({ key: 'j' }, { ...base('booth'), onControl: true }), 'nextTake');
    assert.equal(resolveKey({ key: 'Enter', ctrlKey: true }, { ...base('booth'), onControl: true }), 'perform');
  });

  it('ignores handled and composing events', () => {
    assert.equal(resolveKey({ key: 'j', defaultPrevented: true }, base('booth')), null);
    assert.equal(resolveKey({ key: 'j', isComposing: true }, base('booth')), null);
  });

  it('a modal owns the keyboard; an open popover keeps Esc', () => {
    for (const key of ['Escape', ' ', 'j']) assert.equal(resolveKey({ key }, { ...base('booth'), modalOpen: true }), null);
    assert.equal(resolveKey({ key: 'Escape' }, { ...base('booth'), popoverOpen: true }), null);
  });
});

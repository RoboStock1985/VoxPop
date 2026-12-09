import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, it } from 'node:test';

const UI = join(import.meta.dirname, '..');
const FONTS = join(UI, 'src/assets/fonts');

interface LockFile { path: string; archive_path: string; bytes: number; sha256: string }
interface LockFont {
  family: string;
  version: string;
  archive_url: string;
  archive_sha256: string;
  licence: string;
  licence_file: string;
  files: LockFile[];
}
const lock = JSON.parse(readFileSync(join(FONTS, 'fonts.lock.json'), 'utf8')) as {
  schema: number;
  fonts: LockFont[];
};
const css = readFileSync(join(UI, 'src/index.css'), 'utf8');
const lockedPaths = lock.fonts.flatMap((f) => f.files.map((x) => x.path)).sort();

describe('vendored fonts', () => {
  it('lock has schema 1 and the two families', () => {
    assert.equal(lock.schema, 1);
    assert.deepEqual(lock.fonts.map((f) => f.family), ['Inter', 'JetBrains Mono']);
    assert.equal(lockedPaths.length, 4);
    for (const f of lock.fonts) {
      assert.match(f.archive_sha256, /^[0-9a-f]{64}$/);
      assert.match(f.archive_url, /^https:\/\/github\.com\/(rsms\/inter|JetBrains\/JetBrainsMono)\/releases\//);
    }
  });

  it('every file matches the lock size and SHA-256', () => {
    for (const f of lock.fonts) {
      for (const x of f.files) {
        const buf = readFileSync(join(FONTS, x.path));
        assert.equal(buf.length, x.bytes, `${x.path} size`);
        assert.equal(createHash('sha256').update(buf).digest('hex'), x.sha256, `${x.path} sha256`);
        assert.ok(x.bytes > 0);
      }
    }
  });

  it('licence files are present and are the OFL 1.1', () => {
    for (const f of lock.fonts) {
      assert.equal(f.licence, 'OFL-1.1');
      const text = readFileSync(join(FONTS, f.licence_file), 'utf8');
      assert.ok(text.includes('SIL Open Font License, Version 1.1'), f.licence_file);
    }
  });

  it('no unlocked font files are vendored', () => {
    const found: string[] = [];
    for (const dir of readdirSync(FONTS)) {
      const full = join(FONTS, dir);
      if (!statSync(full).isDirectory()) continue;
      for (const name of readdirSync(full)) if (/\.(woff2?|ttf|otf)$/i.test(name)) found.push(`${dir}/${name}`);
    }
    assert.deepEqual(found.sort(), lockedPaths);
  });

  it('@font-face urls name exactly the locked files, all local', () => {
    const urls = [...css.matchAll(/@font-face\s*\{[^}]*?url\(\s*['"]?([^'")]+)['"]?\s*\)/g)].map((m) => m[1]!);
    assert.equal(urls.length, 4);
    for (const u of urls) assert.ok(u.startsWith('./assets/fonts/'), `local: ${u}`);
    assert.deepEqual(urls.map((u) => u.slice('./assets/fonts/'.length)).sort(), lockedPaths);
  });

  it('no remote url in index.css or index.html', () => {
    for (const text of [css, readFileSync(join(UI, 'index.html'), 'utf8')]) {
      assert.ok(!/url\(\s*['"]?(https?:)?\/\//i.test(text), 'remote url()');
      assert.ok(!/@import\s+(url\()?['"]?(https?:)?\/\//i.test(text), 'remote @import');
      assert.ok(!/fonts\.(googleapis|gstatic)\.com/.test(text));
    }
  });
});

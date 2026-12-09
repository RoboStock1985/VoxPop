import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, it } from 'node:test';

const UI = join(import.meta.dirname, '..');
const css = readFileSync(join(UI, 'src/index.css'), 'utf8');

function themeBlock(): string {
  const start = css.indexOf('@theme static {');
  assert.ok(start >= 0, 'index.css has an @theme static block');
  const end = css.indexOf('\n}', start);
  return css.slice(start, end);
}

const theme = themeBlock();
const decls = new Map<string, string>();
for (const m of theme.matchAll(/^\s*(--[\w-]+):\s*(.+?);\s*$/gm)) decls.set(m[1]!, m[2]!);

type Rgb = [number, number, number];

function parseColour(value: string): Rgb {
  const hex = /^#([0-9a-f]{6})$/i.exec(value);
  if (hex) {
    const n = parseInt(hex[1]!, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  throw new Error(`cannot parse colour ${value}`);
}

function colour(name: string): Rgb {
  const v = decls.get(name);
  assert.ok(v, `${name} is defined`);
  return parseColour(v);
}

/** A tone's wash blended over a base, as the browser's color-mix would (sRGB). */
function wash(tone: string, base: Rgb): Rgb {
  const v = decls.get(`--color-${tone}-wash`);
  const m = /^color-mix\(in srgb, var\((--color-[\w-]+)\) (\d+)%, transparent\)$/.exec(v ?? '');
  assert.ok(m, `${tone}-wash is a color-mix over transparent`);
  assert.equal(m[1], `--color-${tone}`);
  const a = Number(m[2]) / 100;
  const t = colour(m[1]!);
  return [0, 1, 2].map((i) => t[i]! * a + base[i]! * (1 - a)) as Rgb;
}

function lum([r, g, b]: Rgb): number {
  const f = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
}

function ratio(a: Rgb, b: Rgb): number {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}

const SURFACES = ['bg', 'surface', 'raised', 'sunken', 'hover'];

const LISTED = [
  'bg', 'surface', 'raised', 'sunken', 'hover', 'line', 'line-strong', 'ink', 'ink-2', 'ink-3',
  'amber', 'amber-hover', 'amber-ink', 'teal', 'teal-hover', 'teal-ink', 'pass', 'fail',
  'fail-ink', 'onair', 'onair-ink', 'onair-off', 'backdrop', 'amber-wash', 'teal-wash',
  'pass-wash', 'fail-wash',
];

describe('colour tokens', () => {
  it('defines every listed token and no other --color-* token', () => {
    const found = [...decls.keys()].filter((k) => k.startsWith('--color-')).sort();
    assert.deepEqual(found, LISTED.map((n) => `--color-${n}`).sort());
  });

  it('text and icon pairs over every surface meet their ratio', () => {
    const cases: [string, number][] = [
      ['ink', 4.5], ['ink-2', 4.5], ['ink-3', 4.5], ['amber', 4.5], ['teal', 4.5],
      ['pass', 4.5], ['fail', 4.5], ['line-strong', 3],
    ];
    for (const [fg, need] of cases) {
      for (const s of SURFACES) {
        const r = ratio(colour(`--color-${fg}`), colour(`--color-${s}`));
        assert.ok(r >= need, `${fg} on ${s}: ${r.toFixed(2)} < ${need}`);
      }
    }
  });

  it('ink pairs on their fills meet 4.5', () => {
    for (const [fg, bg] of [['amber-ink', 'amber'], ['teal-ink', 'teal'], ['fail-ink', 'fail'], ['onair-ink', 'onair']]) {
      const r = ratio(colour(`--color-${fg}`), colour(`--color-${bg}`));
      assert.ok(r >= 4.5, `${fg} on ${bg}: ${r.toFixed(2)}`);
    }
  });

  it('the lit tally stands out from surface at 3:1', () => {
    assert.ok(ratio(colour('--color-onair'), colour('--color-surface')) >= 3);
  });

  it('washes over surface and raised keep text at 4.5 and the tone icon at 3', () => {
    for (const tone of ['amber', 'teal', 'pass', 'fail']) {
      for (const baseName of ['surface', 'raised']) {
        const w = wash(tone, colour(`--color-${baseName}`));
        for (const ink of ['ink', 'ink-2']) {
          const r = ratio(colour(`--color-${ink}`), w);
          assert.ok(r >= 4.5, `${ink} on ${tone}-wash/${baseName}: ${r.toFixed(2)}`);
        }
        const icon = ratio(colour(`--color-${tone}`), w);
        assert.ok(icon >= 3, `${tone} icon on its wash/${baseName}: ${icon.toFixed(2)}`);
      }
    }
  });
});

describe('other tokens', () => {
  it('type, radius, motion and layer tokens are present', () => {
    const want: Record<string, string> = {
      '--text-md': '14px', '--text-md--line-height': '20px', '--text-3xl--line-height': '40px',
      '--radius-md': '6px', '--radius-full': '9999px', '--spacing': '4px',
      '--vp-dur-press': '80ms', '--vp-dur-fast': '140ms', '--vp-dur-enter': '200ms',
      '--vp-dur-pulse': '1600ms', '--vp-dur-indeterminate': '1400ms', '--vp-dur-spin': '900ms',
      '--ease-out': 'cubic-bezier(0.2, 0, 0, 1)', '--vp-z-drawer': '30', '--vp-z-toasts': '40',
    };
    for (const [k, v] of Object.entries(want)) assert.equal(decls.get(k), v, k);
  });

  it('no text size is under 12px', () => {
    for (const [k, v] of decls) {
      if (/^--text-[\w]+$/.test(k)) assert.ok(parseInt(v, 10) >= 12, k);
    }
  });

  it('reduced motion switches animations off', () => {
    assert.match(css, /\[data-motion='reduce'\][^{]*\{[^}]*animation: none !important/);
    assert.match(css, /@custom-variant reduced /);
  });
});

function walk(dir: string, out: string[]): string[] {
  for (const name of readdirSync(dir)) {
    if (name === 'node_modules' || name === 'dist') continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else if (/\.(ts|tsx)$/.test(name)) out.push(p);
  }
  return out;
}

describe('no hex colour in TypeScript', () => {
  it('holds in every .ts and .tsx file under ui/', () => {
    const bad: string[] = [];
    for (const f of walk(UI, [])) {
      const text = readFileSync(f, 'utf8');
      for (const m of text.matchAll(/#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b/g)) {
        bad.push(`${f}: ${m[0]}`);
      }
    }
    assert.deepEqual(bad, []);
  });
});

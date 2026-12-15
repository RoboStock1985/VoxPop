/**
 * The M0 slice through the page (SPEC §9.10, e2e form): a line performed in the Booth preview
 * on the fake engine, launcher auth, headless Chrome. Perform -> arbiter -> fake TTS host -> fake
 * NQ worker -> FLAC take with provenance -> events -> the take's row -> muted playback; then the
 * fault variant and a clean stop (steps 1-9). The T0 twin is engine/tests/scenarios/test_slice.py.
 *
 *   npm run build && npm run e2e
 */
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { after, before, describe, it } from 'node:test';
import type { Browser, BrowserContext, Page } from 'playwright-core';
import { Engine, e2ePort, launchChrome, openPage, runWsl, until, untrackedInRepo, type WatchedPage } from './harness.ts';

const LINE = 'It was a bright cold day in April, and the clocks were striking thirteen.';
const PORT = e2ePort();

interface Take {
  id: string;
  segment_id: string;
  engine_key: string;
  model_key: string;
  model_rev: string;
  env_lock_sha256: string | null;
  device: string | null;
  precision: string | null;
  seed: number | null;
  params: Record<string, unknown>;
  passes: { name: string; generative: boolean }[];
  spoken_text: string;
  sample_rate: number;
  duration_s: number;
  audio_format: string;
  nq: { verdict: string; check_id: string | null; judge_id: string | null; reason: string | null };
}

interface WorkItem {
  id: string;
  kind: string;
  state: string;
  segment_id: string;
}

let engine: Engine;
let browser: Browser;
let context: BrowserContext;
let watched: WatchedPage;
let page: Page;
let untrackedBefore: string[] = [];

/** One frame per `event:`/`data:` pair of the engine's event stream, read from Node. */
class Stream {
  readonly events: { name: string; data: Record<string, any> }[] = [];
  private readonly abort = new AbortController();

  constructor(url: string, secret: string) {
    void this.read(url, secret);
  }

  private async read(url: string, secret: string): Promise<void> {
    try {
      const res = await fetch(url, { headers: { 'X-VP-Launcher': secret }, signal: this.abort.signal });
      const decoder = new TextDecoder();
      let buffer = '';
      for await (const chunk of res.body as unknown as AsyncIterable<Uint8Array>) {
        buffer += decoder.decode(chunk, { stream: true });
        let cut: number;
        while ((cut = buffer.indexOf('\n\n')) >= 0) {
          const frame = buffer.slice(0, cut);
          buffer = buffer.slice(cut + 2);
          const name = /^event: (.+)$/m.exec(frame)?.[1];
          const data = /^data: (.+)$/m.exec(frame)?.[1];
          if (name && data) this.events.push({ name, data: JSON.parse(data) as Record<string, any> });
        }
      }
    } catch {
      // closed by close()
    }
  }

  close(): void {
    this.abort.abort();
  }
}

/** The FLAC STREAMINFO block: sample rate and total samples (RFC 9639 §8.2). */
function flacInfo(bytes: Buffer): { rate: number; samples: number } {
  assert.equal(bytes.toString('latin1', 0, 4), 'fLaC');
  const rate = (bytes[18]! << 12) | (bytes[19]! << 4) | (bytes[20]! >> 4);
  const samples = (bytes[21]! & 0x0f) * 2 ** 32 + bytes.readUInt32BE(22);
  return { rate, samples };
}

async function audioOf(takeId: string, headers: Record<string, string> = {}): Promise<{ res: Response; body: Buffer }> {
  const res = await fetch(`${engine.url}/api/v1/takes/${takeId}/audio`, { headers: { 'X-VP-Launcher': engine.secret!, ...headers } });
  return { res, body: Buffer.from(await res.arrayBuffer()) };
}

/** Types `text` into the Line field and presses Perform. */
async function performInPage(text: string): Promise<void> {
  const line = page.getByRole('textbox', { name: 'Line' });
  await line.fill(text);
  const perform = page.getByRole('button', { name: 'Perform' });
  await until('the Perform button to be enabled', async () => perform.isEnabled());
  await perform.click();
}

async function takeOf(segmentId: string): Promise<Take> {
  const takes = await until(`a checked take of ${segmentId}`, async () => {
    const list = (await engine.api<{ takes: Take[] }>('GET', `/api/v1/segments/${segmentId}/takes`)).takes;
    return list.length === 1 && list[0]!.nq.check_id ? list : null;
  }, 60_000);
  return takes[0]!;
}

describe('slice: one line from the Booth page to a played, checked FLAC take', () => {
  before(async () => {
    untrackedBefore = await untrackedInRepo();
    engine = await Engine.start({ port: PORT, auth: 'launcher' });
    browser = await launchChrome();
    context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    // The player's <audio> element is never in the page; keep a handle on each one that plays.
    await context.addInitScript(() => {
      const w = window as unknown as { __vpAudio: HTMLMediaElement[] };
      w.__vpAudio = [];
      const play = HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play = function (this: HTMLMediaElement) {
        if (!w.__vpAudio.includes(this)) w.__vpAudio.push(this);
        return play.call(this);
      };
    });
    const nonce = randomBytes(16).toString('hex');
    await engine.api('POST', '/api/v1/admin/nonces', { nonce });
    watched = await openPage(context, `${engine.url}/#k=${nonce}`);
    page = watched.page;
    await page.getByRole('tablist', { name: 'Rooms' }).waitFor();
  });

  after(async () => {
    await context?.close().catch(() => undefined);
    await browser?.close().catch((err: unknown) => console.warn(`[e2e] closing Chrome: ${String(err)}`));
    if (engine) {
      const stopped = await engine.stop('stdin');
      assert.deepEqual(stopped.leftovers, [], 'no engine or GPU worker process may outlive the engine');
      assert.ok(stopped.graceful, `stdin EOF must stop the engine with exit 0 (exit ${engine.exitCode})`);
      assert.equal(engine.exitReason, 'stdin_eof');
      // Source files other units add meanwhile are not ours; data files an engine wrote would be.
      const added = (await untrackedInRepo()).filter((f) => !untrackedBefore.includes(f) && !/\.(tsx?|py|json|sh|md|tsbuildinfo)$/.test(f));
      assert.deepEqual(added, [], 'a run must write nothing into the repo');
    }
  });

  it('performs the line, makes one checked FLAC take, shows it and plays it', async () => {
    const stream = new Stream(`${engine.url}/api/v1/events?topics=booth`, engine.secret!);
    try {
      // A fresh engine starts with its queue paused (§4); the chip says so and offers Resume.
      const chip = page.locator('[data-chip-state]');
      await until('the paused chip', async () => (await chip.getAttribute('data-chip-state')) === 'paused');
      await chip.click();
      await page.getByRole('button', { name: 'Resume' }).click();
      await until('the chip to leave "paused"', async () => (await chip.getAttribute('data-chip-state')) !== 'paused');
      await page.keyboard.press('Escape');

      // 1. perform the line on chatterbox-en with its built-in voice and default settings
      assert.equal(await page.getByRole('combobox', { name: 'Engine' }).inputValue(), 'chatterbox');
      await performInPage(LINE);

      // The row shows up (waiting or performing), then the take with its verdict.
      const row = page.locator('li[data-take-status]').first();
      try {
        await row.waitFor({ timeout: 20_000 });
        await until('the take row with a passing check', async () => {
          return (await row.getAttribute('data-take-id')) !== '' && (await row.getAttribute('data-nq-verdict')) === 'pass';
        }, 60_000);
      } catch (err) {
        const seen = await page.locator('body').innerText({ timeout: 5_000 }).catch(() => '(no page)');
        throw new Error(`${err instanceof Error ? err.message : String(err)}
page: ${seen.slice(0, 600)}
problems: ${watched.problems.join(' | ')}
${engine.logTail(20)}`);
      }
      const takeId = (await row.getAttribute('data-take-id'))!;

      // 2. the work item's events arrive in order; the ledger has one enter/exit pair for it
      await until('the take event twice (made, then checked)', () => stream.events.filter((e) => e.name === 'take').length >= 2);
      const segment = (await engine.api<{ segments: { id: string; text: string }[] }>('GET', '/api/v1/booth/segments')).segments.find((s) => s.text === LINE);
      assert.ok(segment, 'the Booth lists the line');
      const items = stream.events.filter((e) => e.name === 'work_item').map((e) => e.data['work_item'] as WorkItem).filter((w) => w.segment_id === segment.id && w.kind === 'generate');
      assert.ok(items.length > 0, 'work_item events for the line arrived');
      const item = items[0]!;
      const states = items.map((w) => w.state);
      assert.ok(['queued', 'waiting'].includes(states[0]!), `the item starts queued: ${states.join(', ')}`);
      assert.ok(states.includes('dispatched') && states.at(-1) === 'done', `the generation is dispatched and ends done: ${states.join(', ')}`);
      const names = stream.events.map((e) => e.name).filter((n) => n === 'work_item' || n === 'take');
      assert.ok(names.indexOf('take') > names.indexOf('work_item'), 'the take event comes after the work item began');
      const ledger = (await engine.ledger()).filter((e) => e.reqId.startsWith(item.id));
      assert.deepEqual(ledger.map((e) => e.kind), ['enter', 'exit'], 'one enter and exit pair for the generation');

      // 3. exactly one take, with its provenance
      const take = await takeOf(segment.id);
      assert.equal(take.id, takeId);
      assert.equal(take.engine_key, 'chatterbox');
      assert.equal(take.model_key, 'chatterbox-en');
      assert.equal(take.model_rev, '0'.repeat(40));
      assert.ok(take.env_lock_sha256 === null || /^[0-9a-f]{64}$/.test(take.env_lock_sha256));
      assert.equal(take.device, 'cuda'); // errata: the fake host reports the device it pretends to be
      assert.equal(take.precision, 'fake');
      assert.equal(typeof take.seed, 'number');
      assert.ok(Object.keys(take.params).length > 0, 'params_resolved holds the settings');
      assert.ok(Array.isArray(take.passes) && take.passes.every((p) => typeof p.generative === 'boolean'));
      assert.equal(take.spoken_text, LINE);

      // 4. the audio is FLAC and decodes to what the host reported
      const { res, body } = await audioOf(take.id);
      assert.equal(res.status, 200);
      assert.ok(res.headers.get('content-type')?.startsWith('audio/flac'));
      const info = flacInfo(body);
      assert.equal(info.rate, take.sample_rate);
      assert.ok(Math.abs(info.samples / info.rate - take.duration_s) <= 1 / info.rate, 'duration matches the header');
      const work = await runWsl(['find', `${engine.homeWsl}/work/takes`, '-name', '*.flac']);
      assert.equal(work.stdout.split('\n').filter(Boolean).length, 1, `one FLAC under work/takes: ${work.stdout}`);

      // 5. no temporary WAV and no .part file is left
      const tmp = await runWsl(['/bin/bash', '-c', 'find "$1" \\( -name "*.wav" -o -name "*.part" \\) 2>/dev/null || true', 'x', `${engine.homeWsl}/tmp`]);
      assert.equal(tmp.stdout.trim(), '');

      // 6. one NQ check by the fake judge: the exact-match state
      assert.equal(take.nq.verdict, 'pass');
      assert.ok(take.nq.check_id && take.nq.judge_id);

      // 7. Range is honoured, and the page's player plays the take (muted)
      const ranged = await audioOf(take.id, { Range: 'bytes=0-99' });
      assert.equal(ranged.res.status, 206);
      assert.equal(ranged.body.length, 100);
      assert.equal(ranged.res.headers.get('content-range'), `bytes 0-99/${body.length}`);
      assert.equal(ranged.res.headers.get('accept-ranges'), 'bytes');
      await row.getByRole('button', { name: /^Play take 1/ }).click();
      await until('the player to advance', async () => page.evaluate(() => {
        const a = (window as unknown as { __vpAudio: HTMLMediaElement[] }).__vpAudio[0];
        return a !== undefined && a.currentTime > 0;
      }), 20_000);
      await until('the take to end', async () => page.evaluate(() => (window as unknown as { __vpAudio: HTMLMediaElement[] }).__vpAudio[0]!.ended), 30_000);
    } finally {
      stream.close();
    }
  });

  it('the fault variant: a garbled take is made and its check says so, without the marker in any text', async () => {
    await performInPage(`${LINE} {{fault:garble}}`);
    const segments = await until('the second line in the Booth', async () => {
      const list = (await engine.api<{ segments: { id: string; text: string }[] }>('GET', '/api/v1/booth/segments')).segments;
      return list.length === 2 ? list : null;
    });
    const second = segments.find((s) => s.text.includes('{{fault:garble}}') || s.text !== LINE);
    assert.ok(second);
    const take = await takeOf(second.id);
    assert.ok(['listen', 'retry', 'fail'].includes(take.nq.verdict), `a non-pass verdict, got ${take.nq.verdict}`);
    assert.ok(!take.spoken_text.includes('{{fault:'));
    const detail = (await engine.api<{ take: Take }>('GET', `/api/v1/takes/${take.id}`)).take;
    assert.ok(!JSON.stringify(detail.nq).includes('{{fault:'));
    const words = (t: string) => t.toLowerCase().match(/[a-z0-9']+/g);
    assert.deepEqual(words(take.spoken_text), words(LINE));
    // The page shows the second take's non-pass badge.
    await until('the garbled take row to show its verdict', async () => {
      const rows = page.locator('li[data-take-id]:not([data-take-id=""])');
      const verdicts = await rows.evaluateAll((els) => els.map((e) => e.getAttribute('data-nq-verdict')));
      return verdicts.length === 2 && verdicts.includes('pass') && verdicts.some((v) => v !== 'pass');
    });
    assert.deepEqual(watched.problems.filter((p) => p.startsWith('uncaught:')), []);
  });

  it('is idle at the end: the lease is free and the chip is quiet', async () => {
    // Step 9's lease probe: no section is open, so a fresh LOCK_EX|LOCK_NB succeeds at once. The
    // harness removes the engine's directories inside stop(), so the probe runs before it.
    const lock = `${engine.homeWsl.replace(/\/home$/, '')}/lease/nvidia0.lock`;
    const probe = await runWsl(['/bin/bash', '-c', '[ ! -e "$1" ] || flock -n -x "$1" -c true', 'x', lock]);
    assert.equal(probe.code, 0, `the lease file must be free: ${probe.stderr}`);
    await until('an idle chip', async () => (await page.locator('[data-chip-state]').getAttribute('data-chip-state')) === 'idle');
  });
});

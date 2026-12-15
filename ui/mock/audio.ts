/**
 * Deterministic fake audio for the UI mock: a little chord-and-beat loop for
 * music, enveloped noise events for SFX (steady textures for ambiences).
 * Also WAV encoding (16-bit PCM, like the engine's preview route), peaks and
 * QC in the shapes of SPEC §15.
 */
type QcFlag = 'silent' | 'quiet' | 'clipping' | 'dc_offset' | 'lead_silence' | 'tail_silence' | 'short';
interface QcReport {
  peak_dbfs: number;
  rms_dbfs: number;
  lead_silence_s: number;
  tail_silence_s: number;
  clipped_samples: number;
  dc_offset: number;
  duration_s: number;
  flags: QcFlag[];
}

/** FNV-1a: a stable 32-bit hash of the prompt. */
export function hash32(text: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h >>> 0;
}

/** mulberry32 PRNG: same seed, same sequence. */
export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const AMBIENCE_WORDS = /\b(rain|ambience|ambient|steady|wind|forest|city|room|traffic|crowd|hum|texture|waves|storm)\b/i;

function music(out: Float32Array, sr: number, rand: () => number): void {
  const bpm = 88 + Math.floor(rand() * 44);
  const beat = 60 / bpm;
  const roots = [0, 5, 7, 3, 8, 10].map((s) => 110 * 2 ** (s / 12));
  const prog = Array.from({ length: 4 }, () => roots[Math.floor(rand() * roots.length)] ?? 110);
  const total = out.length / sr;
  for (let i = 0; i < out.length; i++) {
    const t = i / sr;
    const bar = Math.floor(t / (beat * 4));
    const root = prog[bar % prog.length] ?? 110;
    const inBeat = t % beat;
    const beatNo = Math.floor(t / beat) % 4;
    // Arrangement: quiet intro, build, full, gentle end.
    const section = t < total * 0.2 ? 0.45 : t < total * 0.45 ? 0.7 : t > total * 0.9 ? 0.55 : 1;
    const pad = (Math.sin(2 * Math.PI * root * t) + 0.6 * Math.sin(2 * Math.PI * root * 1.26 * t) + 0.5 * Math.sin(2 * Math.PI * root * 1.5 * t)) * 0.16;
    const lead = Math.sign(Math.sin(2 * Math.PI * root * 4 * t)) * 0.05 * (beatNo % 2 === 0 ? 1 : 0.6) * Math.exp(-inBeat * 4);
    const kick = beatNo % 2 === 0 ? Math.sin(2 * Math.PI * (55 + 90 * Math.exp(-inBeat * 30)) * inBeat) * Math.exp(-inBeat * 9) * 0.75 : 0;
    const snare = beatNo % 2 === 1 ? (rand() * 2 - 1) * Math.exp(-inBeat * 18) * 0.35 : 0;
    const hat = (rand() * 2 - 1) * Math.exp(-((t % (beat / 2)) * 60)) * 0.08;
    out[i] = (pad + lead + kick * section + snare * section + hat) * section;
  }
}

function sfxOneShot(out: Float32Array, sr: number, rand: () => number): void {
  const events = [{ at: 0.05 + rand() * 0.15, gain: 1, decay: 3 + rand() * 5, tone: 60 + rand() * 80 }];
  const extra = 1 + Math.floor(rand() * 4);
  const len = out.length / sr;
  for (let e = 0; e < extra; e++) {
    events.push({ at: 0.3 + rand() * Math.max(0.2, len * 0.7), gain: 0.15 + rand() * 0.4, decay: 8 + rand() * 20, tone: 200 + rand() * 600 });
  }
  let lp = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / sr;
    let v = 0;
    for (const ev of events) {
      const dt = t - ev.at;
      if (dt < 0) continue;
      const env = Math.exp(-dt * ev.decay);
      v += ((rand() * 2 - 1) * 0.7 + Math.sin(2 * Math.PI * ev.tone * dt) * 0.5) * env * ev.gain;
    }
    lp += 0.35 * (v - lp); // soften the noise a little
    out[i] = lp;
  }
}

function sfxAmbience(out: Float32Array, sr: number, rand: () => number): void {
  const rate = 0.1 + rand() * 0.3;
  let lp = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / sr;
    const swell = 0.55 + 0.25 * Math.sin(2 * Math.PI * rate * t) + 0.1 * Math.sin(2 * Math.PI * rate * 3.1 * t);
    const drop = rand() < 0.0009 ? 0.9 : 0; // the odd louder drop or tick
    lp += 0.2 * ((rand() * 2 - 1) - lp);
    out[i] = lp * 0.9 * swell + drop * (rand() * 2 - 1);
  }
}

/** Speech-like babble: a gliding buzz gated into syllables with pauses between words. */
function speech(out: Float32Array, sr: number, rand: () => number): void {
  const base = 95 + rand() * 90;
  const syl = 0.18 + rand() * 0.06;
  let phase = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / sr;
    const k = Math.floor(t / syl);
    const inSyl = (t % syl) / syl;
    const gate = k % 5 === 4 ? 0 : Math.sin(Math.PI * inSyl) ** 0.7;
    const f = base * (1 + 0.25 * Math.sin(t * 2.3) + 0.12 * Math.sin(k * 1.7));
    phase += (2 * Math.PI * f) / sr;
    const v = Math.sin(phase) + 0.5 * Math.sin(2 * phase) + 0.3 * Math.sin(3 * phase) + 0.1 * (rand() * 2 - 1);
    out[i] = v * gate * 0.3;
  }
}

/** Synthesise a take; the prompt test tokens #silent and #clip work as in the fake worker. */
export function synth(kind: 'music' | 'sfx' | 'speech', prompt: string, seed: number, duration: number, sr: number): Float32Array {
  const out = new Float32Array(Math.max(1, Math.round(duration * sr)));
  if (prompt.includes('#silent')) return out;
  const rand = rng(hash32(prompt) ^ seed);
  if (kind === 'speech') speech(out, sr, rand);
  else if (kind === 'music') music(out, sr, rand);
  else if (AMBIENCE_WORDS.test(prompt)) sfxAmbience(out, sr, rand);
  else sfxOneShot(out, sr, rand);
  let peak = 0;
  for (const v of out) peak = Math.max(peak, Math.abs(v));
  const gain = peak > 0 ? (prompt.includes('#clip') ? 4 : 0.89) / peak : 0;
  for (let i = 0; i < out.length; i++) out[i] = Math.max(-1, Math.min(1, (out[i] ?? 0) * gain));
  return out;
}

/** 16-bit PCM mono WAV. */
export function wav16(samples: Float32Array, sr: number): Buffer {
  const data = samples.length * 2;
  const buf = Buffer.alloc(44 + data);
  buf.write('RIFF', 0, 'ascii');
  buf.writeUInt32LE(36 + data, 4);
  buf.write('WAVE', 8, 'ascii');
  buf.write('fmt ', 12, 'ascii');
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20); // PCM
  buf.writeUInt16LE(1, 22); // mono
  buf.writeUInt32LE(sr, 24);
  buf.writeUInt32LE(sr * 2, 28);
  buf.writeUInt16LE(2, 32);
  buf.writeUInt16LE(16, 34);
  buf.write('data', 36, 'ascii');
  buf.writeUInt32LE(data, 40);
  for (let i = 0; i < samples.length; i++) buf.writeInt16LE(Math.round(Math.max(-1, Math.min(1, samples[i] ?? 0)) * 32767), 44 + i * 2);
  return buf;
}

/** [[min, max], ...] in n bins, 3 decimals (SPEC §8 compute_peaks). */
export function peaks(samples: Float32Array, n = 600): [number, number][] {
  const out: [number, number][] = [];
  for (let b = 0; b < n; b++) {
    const from = Math.floor((b * samples.length) / n);
    const to = Math.max(from + 1, Math.floor(((b + 1) * samples.length) / n));
    let lo = 0;
    let hi = 0;
    for (let i = from; i < to && i < samples.length; i++) {
      const v = samples[i] ?? 0;
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    out.push([Math.round(lo * 1000) / 1000, Math.round(hi * 1000) / 1000]);
  }
  return out;
}

const db = (x: number): number => (x > 0 ? 20 * Math.log10(x) : -120);

/** QC as in SPEC §15 (flags from the measured values). */
export function qc(samples: Float32Array, sr: number, requested: number): QcReport {
  let peak = 0;
  let sum = 0;
  let clipped = 0;
  let mean = 0;
  for (const v of samples) {
    const a = Math.abs(v);
    if (a > peak) peak = a;
    if (a >= 0.999) clipped++;
    sum += v * v;
    mean += v;
  }
  mean /= samples.length;
  const rms = Math.sqrt(sum / samples.length);
  const thr = 10 ** (-50 / 20);
  let lead = 0;
  while (lead < samples.length && Math.abs(samples[lead] ?? 0) < thr) lead++;
  let tail = 0;
  while (tail < samples.length && Math.abs(samples[samples.length - 1 - tail] ?? 0) < thr) tail++;
  const duration = samples.length / sr;
  const flags: QcFlag[] = [];
  if (db(peak) < -60) flags.push('silent');
  if (db(rms) < -40) flags.push('quiet');
  if (clipped > 10) flags.push('clipping');
  if (Math.abs(mean) > 0.01) flags.push('dc_offset');
  if (lead / sr > 0.5) flags.push('lead_silence');
  if (tail / sr > 1) flags.push('tail_silence');
  if (duration < requested * 0.9) flags.push('short');
  return {
    peak_dbfs: Math.round(db(peak) * 100) / 100,
    rms_dbfs: Math.round(db(rms) * 100) / 100,
    lead_silence_s: Math.round((lead / sr) * 1000) / 1000,
    tail_silence_s: Math.round((tail / sr) * 1000) / 1000,
    clipped_samples: clipped,
    dc_offset: Math.round(mean * 10000) / 10000,
    duration_s: Math.round(duration * 1000) / 1000,
    flags,
  };
}

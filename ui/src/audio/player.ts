/**
 * The one audio player: a single shared HTMLAudioElement, so only one sound
 * ever plays. It streams GET /api/v1/takes/{id}/audio (HTTP Range lets the
 * browser seek without downloading everything). While playing, a rAF ticker
 * publishes the position so the visible waveform can move its playhead
 * smoothly â€” `timeupdate` alone fires only ~4 times a second.
 */
import { create } from 'zustand';
import { API_BASE, enc, request } from '../api/client';
import { reportError } from '../state/toasts';

interface PlayerState {
  takeId: string | null;
  playing: boolean;
  buffering: boolean;
  loop: boolean;
  /** seconds */
  position: number;
  /** seconds; 0 until metadata has loaded */
  duration: number;
}

export const usePlayer = create<PlayerState>()(() => ({
  takeId: null,
  playing: false,
  buffering: false,
  loop: false,
  position: 0,
  duration: 0,
}));

/** The take's FLAC, served with Range (SPEC §6.16). */
export function takeAudioUrl(takeId: string): string {
  return `${API_BASE}/takes/${enc(takeId)}/audio`;
}

const audio = new Audio();
audio.preload = 'auto';

let raf = 0;

function tick(): void {
  usePlayer.setState({ position: audio.currentTime });
  raf = requestAnimationFrame(tick);
}

function startTicker(): void {
  cancelAnimationFrame(raf);
  raf = requestAnimationFrame(tick);
}

function stopTicker(): void {
  cancelAnimationFrame(raf);
  raf = 0;
}

audio.addEventListener('playing', () => {
  usePlayer.setState({ playing: true, buffering: false });
  startTicker();
});
audio.addEventListener('pause', () => {
  stopTicker();
  usePlayer.setState({ playing: false, position: audio.currentTime });
});
audio.addEventListener('waiting', () => usePlayer.setState({ buffering: true }));
audio.addEventListener('loadedmetadata', () => {
  if (Number.isFinite(audio.duration)) usePlayer.setState({ duration: audio.duration });
});
audio.addEventListener('ended', () => {
  stopTicker();
  usePlayer.setState({ playing: false, buffering: false, position: 0 });
});
audio.addEventListener('error', () => {
  void explainFailure();
});

/** Turn an opaque media error into a readable reason (gone? session? codec?). */
async function explainFailure(): Promise<void> {
  const { takeId } = usePlayer.getState();
  stopTicker();
  usePlayer.setState({ playing: false, buffering: false });
  const error = audio.error;
  if (!takeId || !error || error.code === MediaError.MEDIA_ERR_ABORTED) return;
  try {
    // A 401 here switches to the session screen; a 404 says the take is gone.
    await request('GET', `${API_BASE}/takes/${enc(takeId)}`);
  } catch (err) {
    reportError(err, 'Cannot play this take');
    return;
  }
  const reason =
    error.code === MediaError.MEDIA_ERR_SRC_NOT_SUPPORTED || error.code === MediaError.MEDIA_ERR_DECODE
      ? 'the engine sent audio the browser cannot decode'
      : 'the audio stream was interrupted';
  reportError(new Error(reason), 'Cannot play this take');
}

/** Play a take, optionally from `from` seconds. Switching takes stops the old one. */
export async function play(takeId: string, from?: number): Promise<void> {
  const state = usePlayer.getState();
  if (state.takeId !== takeId) {
    stopTicker();
    usePlayer.setState({ takeId, playing: false, buffering: true, position: from ?? 0, duration: 0 });
    audio.src = takeAudioUrl(takeId);
  }
  audio.loop = state.loop;
  if (from !== undefined) {
    audio.currentTime = from;
    usePlayer.setState({ position: from });
  }
  try {
    await audio.play();
  } catch (err) {
    // AbortError = this play() was superseded by another load (fast clicking): expected.
    if (err instanceof DOMException && err.name === 'AbortError') return;
    usePlayer.setState({ buffering: false });
    if (err instanceof DOMException && err.name === 'NotAllowedError') {
      reportError(new Error('Chrome blocks sound until you click or press a key in this window. Try again.'), 'Cannot start playback');
      return;
    }
    reportError(err, 'Cannot start playback');
  }
}

export function pause(): void {
  audio.pause();
}

/** Stop and rewind (the take stays selected in the player). */
export function stop(): void {
  audio.pause();
  if (usePlayer.getState().takeId) audio.currentTime = 0;
  stopTicker();
  usePlayer.setState({ playing: false, buffering: false, position: 0 });
}

export function toggle(takeId: string): void {
  const s = usePlayer.getState();
  if (s.takeId === takeId && (s.playing || s.buffering)) pause();
  else void play(takeId, s.takeId === takeId ? audio.currentTime : undefined);
}

export function setLoop(loop: boolean): void {
  audio.loop = loop;
  usePlayer.setState({ loop });
}

/** Click-to-seek: jumps within the current take, or starts another take there. */
export function seek(takeId: string, seconds: number): void {
  const s = usePlayer.getState();
  if (s.takeId === takeId && s.playing) {
    audio.currentTime = seconds;
    usePlayer.setState({ position: seconds });
  } else {
    void play(takeId, seconds);
  }
}

/** Stop and forget a take that is being deleted (or a session that ended). */
export function release(takeId?: string): void {
  const s = usePlayer.getState();
  if (takeId !== undefined && s.takeId !== takeId) return;
  stopTicker();
  usePlayer.setState({ takeId: null, playing: false, buffering: false, position: 0, duration: 0 });
  audio.pause();
  audio.removeAttribute('src');
  audio.load();
}

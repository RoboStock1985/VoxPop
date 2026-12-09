import { fmtTimecode } from '../lib/format';

/** Mono, tabular timecode (SPEC 18.7.1); tenths on request. */
export function Timecode({ seconds, tenths, className }: { seconds: number; tenths?: boolean; className?: string }) {
  return (
    <span className={`font-mono tabular-nums ${className ?? ''}`.trim()}>{fmtTimecode(seconds, tenths)}</span>
  );
}

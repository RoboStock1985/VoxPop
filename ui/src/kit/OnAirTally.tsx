/** A 24 px "ON AIR" pill; lit only while a mic is live (SPEC 18.7.1, PLAN 4.1). Unwired in M0. */
export function OnAirTally({ live }: { live: boolean }) {
  return (
    <span
      role="status"
      aria-label={live ? 'Microphone live' : 'Microphone off'}
      data-lit={live ? '' : undefined}
      className={
        'vp-onair inline-flex h-6 items-center rounded-full px-2.5 text-xs font-semibold uppercase tracking-[0.08em] ' +
        (live ? 'bg-onair text-onair-ink' : 'bg-onair-off text-ink-3')
      }
    >
      <span aria-hidden="true">ON AIR</span>
    </span>
  );
}

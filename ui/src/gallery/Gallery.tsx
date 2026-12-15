/**
 * The gallery page (SPEC 18.11): sections 01-20, rendered from fixtures. Sections 01-12 are plain
 * primitives. Sections 13-20 mount the real shell components (StatusChip, SettingsDrawer, BoothPreview
 * ...); their stores are seeded from fixtures and `fetch` for `/api/` is answered from fixtures (see
 * installFixtureApi), so no request ever reaches an engine.
 */
import { useEffect, useRef, useState } from 'react';
import type { CSSProperties, ReactNode, RefObject } from 'react';
import { Badge, FakeModeBadge, Kbd, LicenceBadge, PilotBadge, VerdictBadge } from '../kit/Badge';
import { Button, IconButton } from '../kit/Button';
import type { ButtonSize, ButtonVariant } from '../kit/Button';
import { Checkbox } from '../kit/Checkbox';
import { Field } from '../kit/Field';
import { NumberField, SearchField, Select, TextArea, TextInput } from '../kit/fields';
import { Icon } from '../kit/Icon';
import { EmptyState } from '../kit/EmptyState';
import { Meter } from '../kit/Meter';
import { OnAirTally } from '../kit/OnAirTally';
import { Modal, PopoverButton, confirm } from '../kit/Overlay';
import { PlayButton } from '../kit/PlayButton';
import { ProgressBar, Spinner } from '../kit/Progress';
import { Segmented } from '../kit/Segmented';
import { Slider } from '../kit/Slider';
import { Switch } from '../kit/Switch';
import { Timecode } from '../kit/Timecode';
import { cssVar } from '../lib/tokens';
import { BoothPreview } from '../screens/booth/BoothPreview';
import { ChipPopover } from '../shell/ChipPopover';
import { LoadFailed } from '../shell/LoadFailed';
import { MessageLog } from '../shell/MessageLog';
import { SessionScreen } from '../shell/SessionScreen';
import { SettingsDrawer } from '../shell/SettingsDrawer';
import { StatusChip } from '../shell/StatusChip';
import { Toasts } from '../shell/Toasts';
import { useBooth } from '../state/booth';
import { useServer } from '../state/server';
import { useToasts } from '../state/toasts';
import type { Toast } from '../state/toasts';
import {
  APP_ICONS, BOOTH_ITEMS, BOOK_TITLE, COLOUR_TOKENS, CONTROL_HEIGHTS, EASINGS, ENGINES, FIXTURE_PATHS, ICON_NAMES,
  ICON_SIZES, LICENCES, MEMORY_METER, MOTION_TOKENS, NOTE_AT_LIMIT, NOTE_LIMIT, NOTE_OVER_LIMIT, RADII,
  READING_PARAGRAPH, SEGMENT_OPTIONS, SPACING_STEPS, SPEND_LEVELS, TYPE_SCALE, VERDICTS,
  CHIP_FIXTURES, GALLERY_NOW, OLDER_MESSAGES, POPOVER_KEYS, SESSION_FRAMES, STATE_VIEW, TOAST_AT, TOAST_FIXTURES, fixtureApi,
} from './fixtures';

/* Gallery-only styles: the demo page's own layout, never used by the app. */
const GALLERY_CSS = `
.g-enter { animation: g-enter var(--vp-dur-enter) var(--ease-out) both; }
@keyframes g-enter { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
.g-dot { width: 8px; height: 8px; border-radius: 9999px; background: var(--color-amber); animation: g-pulse var(--vp-dur-pulse) var(--ease-in-out) infinite; }
@keyframes g-pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
.g-slide { animation: g-slide 1600ms infinite alternate; }
@keyframes g-slide { from { transform: translateX(0); } to { transform: translateX(140px); } }
`;

function Section({ n, id, title, children }: { n: string; id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-4 border-t border-line py-8">
      <h2 id={`${id}-h`} className="mb-5 flex items-baseline gap-3 text-xl font-semibold">
        <span className="font-mono text-sm font-normal text-ink-3">{n}</span>
        {title}
      </h2>
      <div className="flex flex-col gap-6">{children}</div>
    </section>
  );
}

function Row({ label, children }: { label?: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      {label ? <h3 className="text-sm font-medium text-ink-2">{label}</h3> : null}
      <div className="flex flex-wrap items-center gap-3">{children}</div>
    </div>
  );
}

function Caption({ children }: { children: ReactNode }) {
  return <span className="text-xs text-ink-3">{children}</span>;
}

/* ------------------------------------------------------------------ 01 colour */

type Rgba = [number, number, number, number];

/** Parse a computed colour: `rgb()`/`rgba()` or `color(srgb r g b / a)`. */
function parseColour(text: string): Rgba | null {
  const nums = text.match(/-?\d*\.?\d+(?:e-?\d+)?/g)?.map(Number);
  if (!nums || nums.length < 3) return null;
  const alpha = nums[3] ?? 1;
  const scale = text.startsWith('color(') ? 255 : 1;
  return [(nums[0] ?? 0) * scale, (nums[1] ?? 0) * scale, (nums[2] ?? 0) * scale, alpha];
}

function over(fg: Rgba, bg: Rgba): [number, number, number] {
  const a = fg[3];
  return [fg[0] * a + bg[0] * (1 - a), fg[1] * a + bg[1] * (1 - a), fg[2] * a + bg[2] * (1 - a)];
}

function luminance([r, g, b]: [number, number, number]): number {
  const lin = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

function contrast(a: [number, number, number], b: [number, number, number]): number {
  const la = luminance(a);
  const lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

/** The computed colour of a token, resolved through a probe element so colour-mix() becomes numbers. */
function resolveToken(name: string, probe: HTMLElement): Rgba | null {
  probe.style.color = `var(--color-${name})`;
  return parseColour(getComputedStyle(probe).color);
}

interface ColourInfo {
  value: string;
  contrasts: [string, string, string] | null;
}

function ColourSection() {
  const probeRef = useRef<HTMLSpanElement>(null);
  const [info, setInfo] = useState<Record<string, ColourInfo>>({});

  useEffect(() => {
    const probe = probeRef.current;
    if (!probe) return;
    const bases = (['bg', 'surface', 'raised'] as const).map((n) => resolveToken(n, probe));
    const next: Record<string, ColourInfo> = {};
    for (const name of COLOUR_TOKENS) {
      const rgba = resolveToken(name, probe);
      const value = cssVar(`--color-${name}`);
      if (!rgba || bases.some((b) => b === null)) {
        next[name] = { value, contrasts: null };
        continue;
      }
      const [b0, b1, b2] = bases as [Rgba, Rgba, Rgba];
      const ratio = (base: Rgba) => `${contrast(over(rgba, base), [base[0], base[1], base[2]]).toFixed(2)}:1`;
      next[name] = { value, contrasts: [ratio(b0), ratio(b1), ratio(b2)] };
    }
    setInfo(next);
  }, []);

  return (
    <Section n="01" id="colour" title="Colour">
      <span ref={probeRef} hidden />
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="text-left text-xs text-ink-3">
              <th className="py-1 pr-3 font-medium">Swatch</th>
              <th className="py-1 pr-3 font-medium">Token</th>
              <th className="py-1 pr-3 font-medium">Value</th>
              <th className="py-1 pr-3 font-medium">on bg</th>
              <th className="py-1 pr-3 font-medium">on surface</th>
              <th className="py-1 font-medium">on raised</th>
            </tr>
          </thead>
          <tbody>
            {COLOUR_TOKENS.map((name) => {
              const c = info[name];
              return (
                <tr key={name} className="border-t border-line">
                  <td className="py-1.5 pr-3">
                    <span
                      className="block h-6 w-16 rounded-sm border border-line-strong"
                      style={{ background: `var(--color-${name})` }}
                    />
                  </td>
                  <td className="py-1.5 pr-3 font-mono text-xs">{name}</td>
                  <td className="py-1.5 pr-3 font-mono text-xs text-ink-2">{c?.value ?? ''}</td>
                  {[0, 1, 2].map((i) => (
                    <td key={i} className="py-1.5 pr-3 font-mono text-xs text-ink-2">
                      {c?.contrasts?.[i] ?? ''}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

/* ------------------------------------------------------------------ 02 type */

function TypeSection() {
  return (
    <Section n="02" id="type" title="Type">
      <div className="flex flex-col gap-3">
        {TYPE_SCALE.map((t) => (
          <div key={t.name} className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <span className="w-24 font-mono text-xs text-ink-3">
              {t.name} {t.px}
            </span>
            <span style={{ fontSize: `var(--${t.name})`, lineHeight: `var(--${t.name}--line-height)` }} className="font-normal">
              {BOOK_TITLE} 400
            </span>
            <span style={{ fontSize: `var(--${t.name})`, lineHeight: `var(--${t.name}--line-height)` }} className="font-medium">
              {BOOK_TITLE} 500
            </span>
            <span style={{ fontSize: `var(--${t.name})`, lineHeight: `var(--${t.name}--line-height)` }} className="font-semibold">
              {BOOK_TITLE} 600
            </span>
            <span style={{ fontSize: `var(--${t.name})`, lineHeight: `var(--${t.name}--line-height)` }} className="italic">
              {BOOK_TITLE} italic
            </span>
          </div>
        ))}
      </div>
      <Row label="Tabular figures (Inter, tabular-nums) against proportional">
        <span className="tabular text-lg">1,111.11 / 0,000.00</span>
        <span className="text-lg" style={{ fontVariantNumeric: 'proportional-nums' }}>
          1,111.11 / 0,000.00
        </span>
      </Row>
      <Row label="Timecodes (JetBrains Mono 400 and 500)">
        <Timecode seconds={0} />
        <Timecode seconds={83.4} tenths />
        <Timecode seconds={3725} />
        <span className="font-mono text-md font-medium">00:01:23.4</span>
      </Row>
      <Row label="A reading paragraph">
        <p className="max-w-[68ch] text-lg">{READING_PARAGRAPH}</p>
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ 03 space */

function SpaceSection() {
  return (
    <Section n="03" id="space" title="Space, radii, shadow">
      <Row label="Spacing steps (4 px unit)">
        {SPACING_STEPS.map((s) => (
          <div key={s} className="flex flex-col items-start gap-1">
            <span className="block h-4 bg-teal" style={{ width: `calc(var(--spacing) * ${s})` }} />
            <Caption>
              {s} = {s * 4} px
            </Caption>
          </div>
        ))}
      </Row>
      <Row label="Radii">
        {RADII.map((r) => (
          <div key={r.name} className="flex flex-col items-start gap-1">
            <span className="block size-14 border border-line-strong bg-raised" style={{ borderRadius: `var(--radius-${r.name})` }} />
            <Caption>
              {r.name} {r.px === 9999 ? '' : `${r.px} px`}
            </Caption>
          </div>
        ))}
      </Row>
      <Row label="Raised shadow">
        <div className="shadow-raised flex h-20 w-56 items-center justify-center rounded-lg bg-raised text-sm text-ink-2">shadow-raised</div>
      </Row>
      <Row label="Control heights">
        {CONTROL_HEIGHTS.map((h) => (
          <div key={h.name} className="flex flex-col items-start gap-1">
            <span className="block w-20 rounded-md border border-line-strong bg-surface" style={{ height: h.px }} />
            <Caption>
              {h.name} {h.px} px
            </Caption>
          </div>
        ))}
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ 04 motion */

function MotionSection() {
  const [replay, setReplay] = useState(0);
  return (
    <Section n="04" id="motion" title="Motion">
      <Row label="Durations">
        {MOTION_TOKENS.map((m) => (
          <Badge key={m.name} look="surface">
            {m.name} {m.ms} ms
          </Badge>
        ))}
      </Row>
      <Row label="Easings">
        {EASINGS.map((e) => (
          <div key={e} className="flex flex-col gap-1">
            <div className="h-3 w-52 overflow-hidden rounded-sm bg-sunken">
              <span className="g-slide block h-3 w-12 rounded-sm bg-amber" style={{ animationTimingFunction: `var(--${e})` }} />
            </div>
            <Caption>{e}</Caption>
          </div>
        ))}
      </Row>
      <Row label="Working dot, indeterminate progress, spinner">
        <span className="g-dot" role="img" aria-label="Working" />
        <div className="w-56">
          <ProgressBar label="Indeterminate demo" />
        </div>
        <Spinner label="Spinner demo" />
      </Row>
      <Row label="Entrances">
        <Button size="sm" icon="retry" onClick={() => setReplay((n) => n + 1)}>
          Replay entrances
        </Button>
        <div key={replay} className="flex gap-3" data-replay={replay}>
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="g-enter flex h-14 w-28 items-center justify-center rounded-md border border-line bg-raised text-sm"
              style={{ animationDelay: `${i * 60}ms` }}
            >
              Card {i + 1}
            </div>
          ))}
        </div>
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ 05 icon */

function AppIconSection() {
  return (
    <Section n="05" id="icon" title="App icon">
      {APP_ICONS.map((icon) => (
        <div key={icon.name} className="flex flex-col gap-2">
          <h3 className="font-mono text-sm text-ink-2">{icon.name}</h3>
          <div className="flex flex-wrap items-end gap-6 rounded-md bg-bg p-4">
            {ICON_SIZES.map((s) => (
              <figure key={s} className="m-0 flex flex-col items-start gap-1">
                <img src={icon.src} width={s} height={s} alt={`${icon.name} at ${s} px on bg`} />
                <Caption>{s}</Caption>
              </figure>
            ))}
          </div>
          <div className="flex flex-wrap items-end gap-6 rounded-md p-4" style={{ background: 'white' }}>
            {ICON_SIZES.map((s) => (
              <figure key={s} className="m-0 flex flex-col items-start gap-1">
                <img src={icon.src} width={s} height={s} alt={`${icon.name} at ${s} px on white`} />
                <span className="text-xs" style={{ color: 'dimgray' }}>{s}</span>
              </figure>
            ))}
          </div>
        </div>
      ))}
    </Section>
  );
}

/* ------------------------------------------------------------------ 06 icons */

function IconsSection() {
  return (
    <Section n="06" id="icons" title="Icon set">
      <ul className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-2 p-0">
        {ICON_NAMES.map((name) => (
          <li key={name} className="flex items-center gap-3 rounded-md border border-line bg-surface px-3 py-2">
            <Icon name={name} size={16} />
            <Icon name={name} size={20} />
            <span className="font-mono text-xs text-ink-2">{name}</span>
          </li>
        ))}
      </ul>
    </Section>
  );
}

/* ------------------------------------------------------------------ 07 buttons */

const VARIANTS: readonly ButtonVariant[] = ['primary', 'secondary', 'quiet', 'danger'];
const SIZES: readonly ButtonSize[] = ['sm', 'md', 'lg'];

function ButtonsSection() {
  const [playing, setPlaying] = useState(false);
  const [toggled, setToggled] = useState(false);
  return (
    <Section n="07" id="buttons" title="Buttons">
      {VARIANTS.map((v) => (
        <Row key={v} label={v}>
          <Button variant={v}>Rest</Button>
          <Button variant={v} data-demo-state="hover">Hover</Button>
          <Button variant={v} data-demo-state="focus">Focus</Button>
          <Button variant={v} pressed data-demo-state="pressed">Pressed</Button>
          <Button variant={v} disabled title="Add a voice first">Disabled</Button>
          <Button variant={v} busy>Busy</Button>
        </Row>
      ))}
      <Row label="Sizes: sm 28 px, md 32 px, lg 40 px">
        {SIZES.map((s) => (
          <Button key={s} size={s} icon="play">
            Size {s}
          </Button>
        ))}
      </Row>
      <Row label="Notes and shortcuts (SPEC 18.7.2)">
        <Button variant="primary" icon="mic" note="loads VoxCPM2, about 1–2 min, pauses the book render" shortcut="Ctrl+Enter">
          Perform
        </Button>
        <Button variant="primary" note="about $0.02">
          Perform
        </Button>
        <Button variant="secondary" shortcut="Ctrl+Enter">
          With shortcut
        </Button>
        <Button variant="secondary" disabled title="Add a voice first">
          Disabled with a reason
        </Button>
        <Button variant="quiet" pressed={toggled} onClick={() => setToggled((t) => !t)}>
          Toggle
        </Button>
      </Row>
      <Row label="IconButton">
        <IconButton icon="settings" label="Settings" />
        <IconButton icon="settings" label="Settings (hover)" data-demo-state="hover" />
        <IconButton icon="settings" label="Settings (focus)" data-demo-state="focus" />
        <IconButton icon="settings" label="Settings (pressed)" pressed data-demo-state="pressed" />
        <IconButton icon="copy" label="Copy" disabled disabledReason="Nothing to copy yet" />
        <IconButton icon="retry" label="Retry" busy />
        <IconButton icon="close" label="Close" size="sm" />
        <IconButton icon="close" label="Close" size="lg" variant="secondary" />
      </Row>
      <Row label="PlayButton at rest and playing">
        <PlayButton what="line 12" playing={false} onToggle={() => undefined} />
        <PlayButton what="line 12 (playing)" playing onToggle={() => undefined} />
        <PlayButton what="line 12, tap to toggle" playing={playing} onToggle={() => setPlaying((p) => !p)} size="lg" />
        <PlayButton what="line 12 (disabled)" playing={false} onToggle={() => undefined} disabled />
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ 08 fields */

function FieldsSection() {
  const [engine, setEngine] = useState<string>(ENGINES[0].id);
  const [atLimit, setAtLimit] = useState<string>(NOTE_AT_LIMIT);
  const [overLimit, setOverLimit] = useState<string>(NOTE_OVER_LIMIT);
  const [search, setSearch] = useState('');
  const [gap, setGap] = useState<number | null>(1.5);
  return (
    <Section n="08" id="fields" title="Fields">
      <div className="grid grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-x-6 gap-y-5">
        <Field label="Title">
          <TextInput defaultValue={BOOK_TITLE} />
        </Field>
        <Field label="Narrator note" hint="Shown to the performer, never spoken.">
          <TextArea
            showCount
            maxLength={NOTE_LIMIT}
            value={atLimit}
            onChange={(e) => setAtLimit(e.currentTarget.value)}
            placeholder="A note"
          />
        </Field>
        <Field label="Narrator note, over the limit" error={`Keep it to ${NOTE_LIMIT} characters.`}>
          <TextArea showCount value={overLimit} onChange={(e) => setOverLimit(e.currentTarget.value)} />
        </Field>
        <Field label="Engine">
          <Select value={engine} onChange={(e) => setEngine(e.currentTarget.value)}>
            {ENGINES.map((e) => (
              <option key={e.id} value={e.id}>
                {e.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Pause between lines">
          <NumberField value={gap} onCommit={setGap} min={0} max={5} step={0.1} unit="s" />
        </Field>
        <Field label="Search voices">
          <SearchField value={search} onChange={setSearch} />
        </Field>
        <Field label="Library folder" hint="Where books and takes are kept.">
          <TextInput readOnly value={FIXTURE_PATHS.library} className="font-mono" />
        </Field>
        <Field label="Models folder (read only path)">
          <TextInput readOnly value={FIXTURE_PATHS.models} className="font-mono" />
        </Field>
        <Field label="With an error" error="Enter a title.">
          <TextInput defaultValue="" />
        </Field>
        <Field label="Disabled">
          <TextInput disabled defaultValue="Locked while rendering" />
        </Field>
        <Field label="Number, disabled">
          <NumberField value={2} onCommit={() => undefined} min={0} max={5} unit="s" disabled />
        </Field>
        <Field label="Select, disabled">
          <Select disabled defaultValue="fake-tts">
            <option value="fake-tts">Fake workers</option>
          </Select>
        </Field>
      </div>
    </Section>
  );
}

/* ------------------------------------------------------------------ 09 choices */

function ChoicesSection() {
  const [seg, setSeg] = useState<(typeof SEGMENT_OPTIONS)[number]['value']>('paragraph');
  const [on, setOn] = useState(true);
  const [off, setOff] = useState(false);
  const [checked, setChecked] = useState(true);
  const [unchecked, setUnchecked] = useState(false);
  return (
    <Section n="09" id="choices" title="Choices">
      <Row label="Segmented">
        <Segmented label="Split by" value={seg} options={SEGMENT_OPTIONS} onChange={setSeg} />
        <Segmented label="Split by (md)" size="md" value={seg} options={SEGMENT_OPTIONS} onChange={setSeg} />
        <Segmented label="Split by (disabled)" value={seg} options={SEGMENT_OPTIONS} onChange={setSeg} disabled />
      </Row>
      <Row label="Switch: on, off, busy, disabled">
        <Switch label="Reduce motion" checked={on} onChange={setOn} />
        <Switch label="Notify when done" checked={off} onChange={setOff} />
        <Switch label="Saving" checked busy onChange={() => undefined} />
        <Switch label="Locked" checked={false} disabled onChange={() => undefined} />
      </Row>
      <Row label="Checkbox: on, off, mixed, disabled">
        <Checkbox label="Include notes" checked={checked} onChange={(e) => setChecked(e.currentTarget.checked)} />
        <Checkbox label="Include timings" checked={unchecked} onChange={(e) => setUnchecked(e.currentTarget.checked)} />
        <Checkbox label="Some chapters" indeterminate checked={false} onChange={() => undefined} />
        <Checkbox label="Unavailable" disabled checked={false} onChange={() => undefined} />
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ 10 slider */

function SliderSection() {
  const [speed, setSpeed] = useState(1.25);
  const [gain, setGain] = useState(0);
  return (
    <Section n="10" id="slider" title="Slider">
      <div className="grid max-w-3xl grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-x-6 gap-y-5">
        <Slider label="Speed" value={speed} min={0.5} max={2} step={0.05} defaultValue={1} unit="×" format={(v) => v.toFixed(2)} onChange={setSpeed} hint="1.00 is the voice's natural pace." />
        <Slider label="Gain" value={gain} min={-12} max={12} step={0.5} defaultValue={0} unit="dB" onChange={setGain} />
        <Slider label="Speed (disabled)" value={1} min={0.5} max={2} step={0.05} defaultValue={1} unit="×" format={(v) => v.toFixed(2)} onChange={() => undefined} disabled />
      </div>
    </Section>
  );
}

/* ------------------------------------------------------------------ 11 badges */

function BadgesSection() {
  return (
    <Section n="11" id="badges" title="Badges">
      <Row label="Verdicts">
        {VERDICTS.map((v) => (
          <VerdictBadge key={v} verdict={v} />
        ))}
      </Row>
      <Row label="Licences">
        {LICENCES.map((l) => (
          <LicenceBadge key={l} licence={l} />
        ))}
      </Row>
      <Row label="Pilot and fake mode">
        <PilotBadge />
        <FakeModeBadge />
      </Row>
      <Row label="Key caps">
        <Kbd>Ctrl</Kbd>
        <Kbd>Enter</Kbd>
        <Kbd>Esc</Kbd>
        <span className="text-sm text-ink-2">
          <Kbd>Ctrl</Kbd> + <Kbd>Enter</Kbd> performs the line.
        </span>
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ 12 progress */

function SpendMeter({ percent }: { percent: number }) {
  const tone = percent >= 100 ? 'fail' : percent >= 85 ? 'amber' : 'teal';
  return (
    <div className="flex w-72 flex-col gap-1">
      <Meter label="Spend this month" total={100} parts={[{ name: 'spent', amount: percent, tone }]} />
      <Caption>{percent}% of budget</Caption>
    </div>
  );
}

function ProgressSection() {
  const mem = MEMORY_METER;
  return (
    <Section n="12" id="progress" title="Progress and meters">
      <Row label="ProgressBar, determinate (0, 40, 100) and indeterminate">
        <div className="flex w-72 flex-col gap-3">
          <ProgressBar label="Rendered lines, none" value={0} max={100} />
          <ProgressBar label="Rendered lines" value={40} max={100} />
          <ProgressBar label="Rendered lines, all" value={100} max={100} />
          <ProgressBar label="Waiting for the engine" />
        </div>
      </Row>
      <Row label="Spinner">
        <Spinner label="Loading" />
        <Caption>busy arc</Caption>
      </Row>
      <Row label="Memory meter (32 GB card)">
        <div className="flex w-72 flex-col gap-1">
          <Meter label="GPU memory" total={mem.totalMb} parts={mem.parts} />
          <Caption>other apps, VoxPop, free</Caption>
        </div>
      </Row>
      <Row label="Spend meter at 50%, 85% and 100%">
        {SPEND_LEVELS.map((p) => (
          <SpendMeter key={p} percent={p} />
        ))}
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ fixture engine */

/**
 * Answer `/api/` requests from fixtures. The stateful shell components (Settings drawer, Booth, chip
 * popover) read the engine on mount; here they get fixtures, and anything else gets a 503. Other URLs
 * (fonts, icons) go to the real `fetch`.
 */
function installFixtureApi(): void {
  const real = window.fetch.bind(window);
  window.fetch = (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const raw = typeof input === 'string' ? input : input instanceof URL ? input.pathname + input.search : input.url;
    const path = raw.startsWith('http') ? new URL(raw).pathname + new URL(raw).search : raw;
    if (!path.startsWith('/api/')) return real(input, init);
    const method = (init?.method ?? (typeof input === 'object' && 'method' in input ? input.method : 'GET')).toUpperCase();
    const { status, body } = fixtureApi(method, path);
    return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }));
  };
}

/** Put fixtures into the stores the real components read (no events, no timers). */
function seedStores(): void {
  useServer.getState().applyState(STATE_VIEW);
  for (const w of BOOTH_ITEMS) useBooth.getState().upsertWorkItem(w);
  const toasts: Toast[] = TOAST_FIXTURES.map((t, i) => ({
    id: 9001 + i,
    level: t.level,
    message: t.message,
    actions: t.actions.map((label) => ({ label, run: () => undefined })),
    at: TOAST_AT + i * 1000,
  }));
  const older: Toast[] = OLDER_MESSAGES.map((m, i) => ({ id: 9101 + i, level: m.level, message: m.message, actions: [], at: TOAST_AT - m.ago_s * 1000 }));
  useToasts.setState({ toasts, log: [...toasts].reverse().concat(older), unseenErrors: 1 });
}

installFixtureApi();
seedStores();

/** A framed region. `transform` makes it the containing block of `position: fixed` children (drawer, toasts). */
function Frame({ height, label, children, innerRef }: { height?: number; label: string; children: ReactNode; innerRef?: RefObject<HTMLDivElement | null> }) {
  const style = { transform: 'translateZ(0)', '--vp-topbar-h': '0px', height } as CSSProperties;
  return (
    <div ref={innerRef} role="group" aria-label={label} style={style} className="relative overflow-hidden rounded-lg border border-line bg-bg">
      {children}
    </div>
  );
}

/* ------------------------------------------------------------------ 13 overlays */

function OverlaysSection() {
  const [open, setOpen] = useState(false);
  const [answer, setAnswer] = useState('Not asked yet');
  return (
    <Section n="13" id="overlays" title="Overlays">
      <Row label="Modal (400, 560 and 720 px are the widths; this one is 560)">
        <Button onClick={() => setOpen(true)}>Open the modal</Button>
        <Modal
          open={open}
          onClose={() => setOpen(false)}
          title="Rename the voice"
          icon="mic"
          footer={
            <>
              <Button onClick={() => setOpen(false)}>Cancel</Button>
              <Button variant="primary" onClick={() => setOpen(false)}>
                Save
              </Button>
            </>
          }
        >
          <Field label="Name" hint="Shown in the Booth's voice list.">
            <TextInput defaultValue="Narrator" />
          </Field>
        </Modal>
      </Row>
      <Row label="ConfirmDialog, danger">
        <Button
          variant="danger"
          onClick={() =>
            void confirm({
              title: 'Delete this take?',
              body: 'The audio file is removed from the Library. This cannot be undone.',
              confirmLabel: 'Delete',
              cancelLabel: 'Keep it',
              tone: 'danger',
            }).then((ok) => setAnswer(ok ? 'Confirmed' : 'Cancelled'))
          }
        >
          Ask to delete
        </Button>
        <Caption>{answer}</Caption>
      </Row>
      <Row label="Popover menu">
        <PopoverButton label="Take actions" icon="more">
          {(close) => (
            <div className="flex w-48 flex-col gap-1 p-1">
              {['Copy the text', 'Show in Library', 'Export the take'].map((item) => (
                <Button key={item} variant="quiet" size="sm" onClick={close}>
                  {item}
                </Button>
              ))}
            </div>
          )}
        </PopoverButton>
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ 14 toasts */

function ToastsSection() {
  return (
    <Section n="14" id="toasts" title="Toasts and the message log">
      <Row label="The four levels (the second warning has two actions); dismiss with the close button">
        <Caption>Framed here; in the app they stack at the bottom right of the window.</Caption>
      </Row>
      <Frame height={420} label="Toast stack">
        <Toasts />
      </Frame>
      <Row label="Message log (opens from the button; one unseen error)">
        <MessageLog />
      </Row>
    </Section>
  );
}

/* ------------------------------------------------------------------ 15 chip, 16 chip-popover */

function ChipSection() {
  return (
    <Section n="15" id="chip" title="Status chip">
      <div className="grid grid-cols-[repeat(auto-fill,minmax(420px,1fr))] gap-x-4 gap-y-3" data-chip-grid="">
        {CHIP_FIXTURES.map((f) => (
          <div key={f.key} className="flex flex-col gap-1" data-chip-fixture={f.key}>
            <Caption>
              <span className="font-mono">{f.key}</span>
              {` · row ${f.row}${f.preview ? ' · preview (later milestone)' : ''}`}
            </Caption>
            <div>
              <StatusChip chip={f.chip} fake />
            </div>
          </div>
        ))}
      </div>
    </Section>
  );
}

function ChipPopoverSection() {
  const picks = POPOVER_KEYS.flatMap((k) => CHIP_FIXTURES.filter((f) => f.key === k));
  return (
    <Section n="16" id="chip-popover" title="Chip popover">
      <div className="flex flex-wrap items-start gap-6">
        {picks.map((f) => (
          <div key={f.key} className="flex flex-col gap-1" data-popover-fixture={f.key}>
            <Caption>
              <span className="font-mono">{`${f.chip.state}/${f.chip.reason ?? 'none'}`}</span>
            </Caption>
            <div className="rounded-lg border border-line bg-raised shadow-raised">
              <ChipPopover chip={f.chip} now={GALLERY_NOW} />
            </div>
          </div>
        ))}
      </div>
    </Section>
  );
}

/* ------------------------------------------------------------------ 17 drawer */

function DrawerSection() {
  const frame = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Advanced starts closed inside the drawer; the gallery shows it open (SPEC 18.11.2).
    const toggle = frame.current?.querySelector<HTMLButtonElement>('button[aria-expanded="false"]');
    toggle?.click();
  }, []);
  return (
    <Section n="17" id="drawer" title="Settings drawer">
      <Frame height={760} label="Settings drawer" innerRef={frame}>
        <SettingsDrawer open onClose={() => undefined} />
      </Frame>
    </Section>
  );
}

/* ------------------------------------------------------------------ 18 on-air, 19 states, 20 booth */

function OnAirSection() {
  return (
    <Section n="18" id="on-air" title="ON AIR tally">
      <Row label="Unlit and lit">
        <OnAirTally live={false} />
        <OnAirTally live />
      </Row>
    </Section>
  );
}

function StatesSection() {
  return (
    <Section n="19" id="states" title="Empty, failed and session states">
      <Row label="EmptyState">
        <div className="w-full rounded-lg border border-line bg-surface">
          <EmptyState icon="mic" title="No voices yet" line="The first voice can be added in M1." action={<Button size="sm">Open Settings</Button>} />
        </div>
      </Row>
      <Row label="LoadFailed">
        <div className="w-full rounded-lg border border-line bg-surface p-4">
          <LoadFailed what="the Booth" message="The engine did not answer within 10 s." retry={() => Promise.resolve()} />
        </div>
      </Row>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {SESSION_FRAMES.map((f) => (
          <div key={f.status} className="flex flex-col gap-1" data-session-frame={f.status}>
            <Caption>{f.label}</Caption>
            <Frame height={400} label={`Session screen: ${f.label}`}>
              <SessionScreen status={f.status} />
            </Frame>
          </div>
        ))}
      </div>
    </Section>
  );
}

function BoothSection() {
  return (
    <Section n="20" id="booth" title="Booth rows">
      <Caption>Waiting, performing, checking, each verdict (pass, listen, retry, not run, not measurable) and failed. Open Details on a take.</Caption>
      <Frame label="Booth">
        <div className="p-4">
          <BoothPreview />
        </div>
      </Frame>
    </Section>
  );
}

/* ------------------------------------------------------------------ page */

const FONT_FACES = ['400 14px Inter', 'italic 400 14px Inter', '500 14px Inter', '600 14px Inter', '400 14px "JetBrains Mono"', '500 14px "JetBrains Mono"'];

export function Gallery() {
  useEffect(() => {
    // Mounted drawers focus their heading, which scrolls the page; start where the URL says.
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
    else window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const root = document.documentElement;
    void (async () => {
      try {
        await Promise.all(FONT_FACES.map((f) => document.fonts.load(f)));
        await document.fonts.ready;
      } catch {
        // A font that fails to load still lets the page report ready; the fonts unit tests the files.
      }
      await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
      if (!cancelled) root.dataset['galleryReady'] = 'true';
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const toc: [string, string][] = [
    ['colour', 'Colour'], ['type', 'Type'], ['space', 'Space'], ['motion', 'Motion'], ['icon', 'App icon'],
    ['icons', 'Icons'], ['buttons', 'Buttons'], ['fields', 'Fields'], ['choices', 'Choices'],
    ['slider', 'Slider'], ['badges', 'Badges'], ['progress', 'Progress'], ['overlays', 'Overlays'], ['toasts', 'Toasts'],
    ['chip', 'Chip'], ['chip-popover', 'Chip popover'], ['drawer', 'Drawer'], ['on-air', 'On air'], ['states', 'States'], ['booth', 'Booth'],
  ];
  const wrap: CSSProperties = { minHeight: '100%' };
  return (
    <div style={wrap} className="mx-auto max-w-6xl px-6 py-8">
      <style>{GALLERY_CSS}</style>
      <header className="mb-6 flex flex-col gap-3">
        <h1 className="text-3xl font-semibold">VoxPop gallery</h1>
        <p className="text-md text-ink-2">Every primitive from fixtures, with no engine and no session. Add ?motion=reduce to see reduced motion.</p>
        <nav aria-label="Sections" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {toc.map(([id, name], i) => (
            <a key={id} href={`#${id}`} className="text-teal hover:text-teal-hover">
              {String(i + 1).padStart(2, '0')} {name}
            </a>
          ))}
        </nav>
      </header>
      <ColourSection />
      <TypeSection />
      <SpaceSection />
      <MotionSection />
      <AppIconSection />
      <IconsSection />
      <ButtonsSection />
      <FieldsSection />
      <ChoicesSection />
      <SliderSection />
      <BadgesSection />
      <ProgressSection />
      <OverlaysSection />
      <ToastsSection />
      <ChipSection />
      <ChipPopoverSection />
      <DrawerSection />
      <OnAirSection />
      <StatesSection />
      <BoothSection />
    </div>
  );
}

#!/usr/bin/env python3
"""Workflow 4's deterministic backbone: place, merge, check and render M1's build units.

Paths are found from this file's place (docs/build/m1-planning/), so it runs from any directory.

  followups [--prefix P ...]   every follow-up M1 must place or defer -> units/followups.json; with --prefix, also
                               print the ids that start with any P, one per line, then "COUNT n"
  skeleton-check [--stage S]   check units/skeleton.json. S = structure (phases, slices, GPU order, files, SPEC
                               coverage), reqs (structure + requirements) or full (the default: + follow-ups and
                               units/plan-head.md). Its last line is "PHASES tag/slice/gpu ..." (also in
                               units/phases.txt), the phase list in build order
  place-reqs                   put every requirement no phase holds yet into the phase whose SPEC citations cover
                               where spec-v2/coverage/*.json says SPEC meets it; prints what it could not place
  apply-placements             merge units/placement-*.json (the follow-up placers' files) into the skeleton's
                               closes and deferred
  part-check TAG               check one planner's file units/TAG.json against its skeleton phase
  merge [--date YYYY-MM-DD]    units/skeleton.json + every units/<tag>.json -> docs/build/m1-units.json (the date
                               defaults to the skeleton's "written")
  check                        check docs/build/m1-units.json; report -> units/check-report.md
  render                       docs/build/m1-units.json + units/plan-head.md -> docs/build/M1-PLAN.md
  check --m0                   the structural checks on docs/build/m0-units.json (a self-test of this tool)

Every command's first output line is "<command>: N errors, M warnings". Exit code 1 when there are errors.

units/skeleton.json (written by the architect; reqs by place-reqs, closes and deferred by apply-placements):
  {"written": "YYYY-MM-DD",
   "phases": [{"tag": "sh", "slice": "M1a", "name": "...", "summary": "...", "gpu_window": false,
               "spec": ["§18.6.5", ...], "reqs": ["A-100", ...], "closes": ["carry:A15", ...],
               "files": [repo paths its units create], "edits": [repo paths its units change],
               "est_units": 8, "notes": "..."}, ...],
   "deferred": [{"id": "fold:s17#3", "to": "M2", "why": "..."}],
   "spec_not_built": [{"section": "§32.4", "why": "..."}],
   "decisions": ["P1. ...", ...],
   "runner_rules": [optional: the whole list, replacing the defaults below]}

units/placement-<k>.json (one follow-up placer each):
  {"complete": true, "scope": ["fold:s8#", ...],
   "placements": [{"id": "fold:s8#3", "phase": "sh", "evidence": "..."},
                  {"id": "carry:E2", "phase": null, "deferred": {"to": "M2", "why": "..."}, "evidence": "..."}]}

units/<tag>.json (one planner each): {"tag": "sh", "complete": true, "units": [unit, ...], "notes": [...]}, each unit
  {"id": "<tag>-<name>", "title", "deps", "owns", "also_edits", "spec", "reqs", "closes", "port_sources",
   "lyrebird_sources", "tests", "acceptance", "gpu", "est_minutes", and optionally "window_steps"}.
  A dep is a unit id, "phase:<tag>" (every unit of that earlier phase, through its last units) or "owner:<path>"
  (the unit that owns that file). The merge adds: a dep on each owner of an also_edits path; for every first unit
  of a slice, deps on the previous slice's last units; and for every first unit of a GPU-window phase, deps on the
  last units of each of its slice's other phases. So the deps alone keep the slices in order and the GPU last.
Paths are repo-relative (c:/repos/VoxPop/... and /mnt/c/repos/VoxPop/... are made relative; compared without case).
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent             # docs/build/m1-planning
REPO = HERE.parents[2]                             # the repo root
BUILD = REPO / 'docs' / 'build'
# The four VP_* overrides exist only for this tool's own tests.
SPEC = Path(os.environ.get('VP_SPEC') or REPO / 'docs' / 'SPEC.md')
V11 = HERE / 'spec-v2' / 'spec-v1.1.md'
UNITS = Path(os.environ.get('VP_UNITS_DIR') or HERE / 'units')
OUT_JSON = Path(os.environ.get('VP_OUT_JSON') or BUILD / 'm1-units.json')
OUT_MD = Path(os.environ.get('VP_OUT_MD') or BUILD / 'M1-PLAN.md')
M0_JSON = BUILD / 'm0-units.json'
FOLD_SUMMARY = HERE / 'errata' / 'FOLD-SUMMARY.md'
CARRY = HERE / 'inputs' / 'carry-list.md'
BASE_ENGINE = HERE / 'inputs' / 'baseline-engine.md'
BASE_UI = HERE / 'inputs' / 'baseline-ui.md'
REQ_FILES = sorted((HERE / 'inputs').glob('req-*.json'))
COV_DIR = HERE / 'spec-v2' / 'coverage'

SLICES = ['M1a', 'M1b', 'M1c']
SLICE_OF_PREFIX = {'A': 'M1a', 'B': 'M1b', 'C': 'M1c'}
TAG_RE = re.compile(r'^[a-z][a-z0-9]{1,4}$')
GPU_MARK = re.compile(r'VOXPOP_GPU_WINDOW=|gpu_window\.py\s+run\b')
FORBIDDEN = ['docs/status.md']                     # units never edit STATUS.md (the runner does)
FIELDS = [  # name, type, must be non-empty
    ('id', str, True), ('title', str, True), ('deps', list, False), ('owns', list, False),
    ('also_edits', list, False), ('spec', list, True), ('reqs', list, False), ('closes', list, False),
    ('port_sources', list, False), ('lyrebird_sources', list, False), ('tests', list, True),
    ('acceptance', str, True), ('gpu', bool, False), ('est_minutes', int, True),
]
OPTIONAL = {'window_steps': list, 'notes': (str, list)}
M0_FIELDS = [f for f in FIELDS if f[0] not in ('reqs', 'closes', 'port_sources')]
KEYS = [f[0] for f in FIELDS]
DEFAULT_RULES = [
    "A unit is done only when docs/build/m1/done/<id>.md exists (as M0's runner wrote them); a running/ marker without done/ means re-run it from the start.",
    "Pick units in list order whose deps are all done; never run two units whose owns and also_edits overlap (a folder overlaps every file in it); at most 3 at once.",
    "Run test commands one at a time across units (one lock): live engines bind fixed ports 8690-8694 and npm run build writes ui/dist.",
    "A gpu unit runs alone: start it only when no other unit runs, and start nothing while it runs; it begins with the idle check G1.",
    "No unit of a slice starts until the owner's go-ahead for that slice is recorded in docs/STATUS.md (the slice's SPEC parts reviewed, and the previous slice's exit signed off). The deps already make every unit of a slice wait for the whole previous slice, and every GPU-window unit wait for the rest of its slice.",
    "Blocked units (docs/build/m1/blocked/<id>.md) are retried at the start of each session; their dependents wait.",
    "Units never edit docs/STATUS.md; the runner updates its M1 row at each phase end.",
    "No commits, no paid API calls, never wsl --shutdown, never kill a process VoxPop didn't start; ChapterStream and LyreBird are only read, at their pinned commits.",
]


class Report:
    def __init__(self):
        self.errors, self.warnings, self.info = [], [], []
        self.tail = []          # lines printed after the summary (e.g. the PHASES line)

    def err(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)

    def note(self, msg):
        self.info.append(msg)

    def text(self, title):
        out = [f'# {title}', '', f'**{len(self.errors)} errors, {len(self.warnings)} warnings.**', '']
        for name, items in (('Errors', self.errors), ('Warnings', self.warnings), ('Notes', self.info)):
            out += [f'## {name} ({len(items)})', '']
            out += [f'- {m}' for m in items] or ['- none']
            out.append('')
        return '\n'.join(out)

    def finish(self, title, path=None):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.text(title), encoding='utf-8', newline='\n')
        print(f'{title}: {len(self.errors)} errors, {len(self.warnings)} warnings' + (f' (report: {path})' if path else ''))
        cut = lambda m: m if len(m) <= 400 else m[:400] + ' …'  # noqa: E731
        for m in self.errors[:40]:
            print('  ERROR', cut(m))
        if len(self.errors) > 40:
            print(f'  ... and {len(self.errors) - 40} more errors (see the report)')
        for m in self.warnings[:15]:
            print('  warn ', cut(m))
        if len(self.warnings) > 15:
            print(f'  ... and {len(self.warnings) - 15} more warnings (see the report)')
        for m in self.info[:12]:
            print('  note ', cut(m))
        for m in self.tail:
            print(m)
        return 1 if self.errors else 0


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.part')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    tmp.replace(path)


REPO_PREFIX = re.compile(r'^(?:[a-z]:/repos/voxpop/|/mnt/[a-z]/repos/voxpop/)', re.I)


def norm_path(p):
    p = str(p).strip().replace('\\', '/')
    p = REPO_PREFIX.sub('', p)
    while '//' in p:
        p = p.replace('//', '/')
    while p.startswith('./'):
        p = p[2:]
    return p


def pkey(p):
    return norm_path(p).casefold()


def outside(p):
    """True for a path outside the repo (absolute, home-relative, or climbing out)."""
    p = norm_path(p)
    return p.startswith('/') or p.startswith('~') or bool(re.match(r'^[a-z]:', p, re.I)) or p.startswith('../')


def overlaps(a, b):
    a, b = pkey(a), pkey(b)
    return a == b or (a.endswith('/') and b.startswith(a)) or (b.endswith('/') and a.startswith(b))


def plain(p):
    """A real path we can test for existence (no placeholders or globs)."""
    return not any(c in p for c in '<>*?{}')


def exists(p):
    p = norm_path(p)
    return plain(p) and (REPO / p).exists()


def esc(s):
    return str(s).replace('|', '\\|').replace('\r', ' ').replace('\n', ' ')


def as_list(v):
    return v if isinstance(v, list) else []


def strs(v):
    return [x for x in as_list(v) if isinstance(x, str)]


# ---------- requirements, SPEC sections, follow-ups ----------

def req_rows():
    rows = {}
    for f in REQ_FILES:
        for r in load_json(f)['requirements']:
            rows[r['id']] = r
    return rows


def coverage_where():
    where, deferred = {}, {}
    if COV_DIR.is_dir():
        for f in sorted(COV_DIR.glob('*.json')):
            d = load_json(f)
            for x in d.get('met', []):
                where.setdefault(x['id'], []).append(str(x.get('where', '')))
            for x in d.get('deferred', []):
                deferred[x['id']] = x.get('why', '')
    return where, deferred


def deferred_reqs():
    return coverage_where()[1]


HEAD_RE = re.compile(r'^(#{2,6}) (\d+(?:\.\d+)*)\.?(?:\s|$)')


def spec_index(path):
    """number -> {'title', 'full' (with sub-sections), 'own' (up to the next heading of any level)}."""
    lines = Path(path).read_text(encoding='utf-8').split('\n')
    heads, fence = [], False
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith('```'):
            fence = not fence
            continue
        if not fence:
            m = HEAD_RE.match(ln)
            if m:
                heads.append((i, m.group(2).count('.') + 1, m.group(2), ln))
    out = {}
    for k, (i, depth, num, ln) in enumerate(heads):
        nxt = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        end = len(lines)
        for (i2, d2, _, _) in heads[k + 1:]:
            if d2 <= depth:
                end = i2
                break
        out[num] = {'title': ln.lstrip('#').strip(), 'full': '\n'.join(lines[i:end]), 'own': '\n'.join(lines[i:nxt])}
    return out


OPEN_TITLE = re.compile(r'open for review|open questions', re.I)


def m1_subsections(idx):
    """Every sub-section one level below §21-§34 that units must build ("Open for review" ones excepted)."""
    return [n for n in idx if n.count('.') == 1 and 21 <= int(n.split('.')[0]) <= 34 and not OPEN_TITLE.search(idx[n]['title'])]


def has_m1(idx):
    return any(n.count('.') == 0 and 21 <= int(n) <= 34 for n in idx)


def changed_subsections(idx):
    """§0-§20 parts that v2 changed from v1.1: a section's own text, or a sub-section with its children."""
    if not V11.exists():
        return []
    old = spec_index(V11)
    out = []
    for n, h in idx.items():
        if int(n.split('.')[0]) > 20 or OPEN_TITLE.search(h['title']):
            continue
        if n.count('.') == 0:
            if n not in old or old[n]['own'] != h['own']:
                out.append(n)
        elif n.count('.') == 1:
            if n not in old or old[n]['full'] != h['full']:
                out.append(n)
    return out


NOT_SPEC = re.compile(
    r"(?:PLAN|INDEX|ChapterStream|LyreBird|M0-PLAN|M1-PLAN|carry-list|baseline-[\w-]+|FOLD-SUMMARY|STATUS|README|"
    r"gaps|spec-[abc]|req-[\w-]+|port-[\w-]+)(?:\.md|\.json)?(?:'s)?(?:\s+v[\d.]+)?\s*§\s?\d+(?:\.\d+)*"
    r"(?:\s*[–—-]\s*§?\s?\d+(?:\.\d+)*)?")
CITE_RE = re.compile(r'§\s?(\d+(?:\.\d+)*)(?:(?:[–—-]|\s+[–—-]\s+(?=§)|\s+to\s+(?=§))(§)?\s?(\d+(?:\.\d+)*))?')


def cites(strings):
    out = set()
    for s in strings:
        s = NOT_SPEC.sub(' ', str(s))
        for m in CITE_RE.finditer(s):
            a = m.group(1).rstrip('.')
            out.add(a)
            b = m.group(3)
            if not b:
                continue
            b = b.rstrip('.')
            explicit = bool(m.group(2))
            pa, pb = a.split('.'), b.split('.')
            if len(pb) == 1 and len(pa) > 1 and not explicit:
                pb = pa[:-1] + pb
            k = len(pa)
            expanded = False
            if len(pb) >= k and pa[:k - 1] == pb[:k - 1]:
                lo, hi = int(pa[-1]), int(pb[k - 1])
                if 0 < hi - lo <= 60:
                    expanded = True
                    for x in range(lo, hi + 1):
                        out.add('.'.join(pa[:-1] + [str(x)]))
            if explicit or expanded:
                out.add('.'.join(pb))
    return out


def covered(num, cited):
    """A section is covered if it, or one of its sub-sections, is cited."""
    return any(c == num or c.startswith(num + '.') for c in cited)


def not_built(sk):
    return cites(str(x.get('section', '')) for x in as_list((sk or {}).get('spec_not_built')) if isinstance(x, dict))


def split_row(ln):
    return [c.strip() for c in re.split(r'(?<!\\)\|', ln.strip().strip('|'))]


def followups():
    out = {}
    s = FOLD_SUMMARY.read_text(encoding='utf-8')
    sec = s[s.index('\n## 3.'):s.index('\n## 4.')]
    part = 'fold'
    for ln in sec.split('\n'):
        if ln.startswith('### 3.3'):
            part = 'review'
        if not ln.startswith('| '):
            continue
        cells = split_row(ln)
        first = cells[0]
        if first in ('#', 'Finding') or set(first) <= set('-: '):
            continue
        out[f'{part}:{first.replace(" ", "")}'] = {
            'source': 'errata/FOLD-SUMMARY.md §3' + ('.3' if part == 'review' else ''),
            'text': cells[1][:500] if len(cells) > 1 else '', 'home': cells[-1][:100]}
    home_col = None
    for ln in CARRY.read_text(encoding='utf-8').split('\n'):
        if ln.startswith('| # |'):
            hdr = split_row(ln)
            home_col = hdr.index('Home') if 'Home' in hdr else None
            continue
        m = re.match(r'^\| ([A-E]\d+) \|', ln)
        if m:
            cells = split_row(ln)
            home = cells[home_col] if home_col is not None and home_col < len(cells) else ''
            out['carry:' + m.group(1)] = {'source': 'inputs/carry-list.md', 'text': cells[1][:500], 'home': home[:100]}
    s = BASE_ENGINE.read_text(encoding='utf-8')
    for ln in s[s.index('\n## 11.'):].split('\n'):
        m = re.match(r'^\| (D\d+) \|', ln)
        if m:
            out['be:' + m.group(1)] = {'source': 'inputs/baseline-engine.md §11', 'text': split_row(ln)[1][:500], 'home': ''}
    s = BASE_UI.read_text(encoding='utf-8')
    for m in re.finditer(r'(?m)^\*\*(D\d+)\. (.*?)\*\*', s[s.index('\n## 7.'):]):
        out['bu:' + m.group(1)] = {'source': 'inputs/baseline-ui.md §7', 'text': m.group(2)[:500], 'home': ''}
    return out


# ---------- shared checks ----------

def check_fields(u, rep, where, fields=FIELDS, extras_ok=True):
    """Check one unit's fields; return False (and report) if any later check would be unsafe."""
    if not isinstance(u, dict):
        rep.err(f'{where}: a unit must be an object, not {type(u).__name__}')
        return False
    ok = True
    for name, typ, nonempty in fields:
        if name not in u:
            rep.err(f'{where}: missing field "{name}"')
            ok = False
            continue
        v = u[name]
        if (typ is int and isinstance(v, bool)) or not isinstance(v, typ):
            rep.err(f'{where}: "{name}" should be {typ.__name__}, not {type(v).__name__}')
            ok = False
            continue
        if typ is list and any(not isinstance(x, str) for x in v):
            rep.err(f'{where}: "{name}" must be a list of strings')
            ok = False
            continue
        if nonempty and (v == '' or v == [] or (typ is int and v <= 0)):
            rep.err(f'{where}: "{name}" is empty')
            ok = False
    for name, v in u.items():
        if name in KEYS or name in ('slice', 'phase'):
            continue
        if name in OPTIONAL:
            if not isinstance(v, OPTIONAL[name]):
                rep.err(f'{where}: "{name}" has the wrong type')
                ok = False
        elif extras_ok:
            rep.warn(f'{where}: unknown field "{name}" (kept, and rendered as is)')
    return ok


def check_paths(u, rep, where):
    for f in ('owns', 'also_edits'):
        for p in strs(u.get(f)):
            if outside(p):
                rep.err(f'{where}: {f} {p} is outside the repo (M1 changes only VoxPop; ChapterStream and LyreBird are read only)')
            if any(c in p for c in '*?{}'):
                rep.err(f'{where}: {f} {p} is a glob; name the files (a folder ends with /)')
            if pkey(p) in FORBIDDEN:
                rep.err(f'{where}: {f} {p}: units never edit docs/STATUS.md (the runner does)')


def gpu_marked(u):
    return any(GPU_MARK.search(t) for t in strs(u.get('tests')) + [str(u.get('acceptance', ''))])


def size_warnings(u, rep, where):
    m = u.get('est_minutes')
    if isinstance(m, int) and not isinstance(m, bool) and not (5 <= m <= 25):
        rep.warn(f'{where}: est_minutes {m} is outside 5-25 (a unit is about 10-15 minutes of focused work)')


def load_skeleton(rep):
    p = UNITS / 'skeleton.json'
    if not p.exists():
        rep.err(f'{p} does not exist')
        return None
    try:
        sk = load_json(p)
    except Exception as e:  # noqa: BLE001
        rep.err(f'{p} does not parse: {e}')
        return None
    if not isinstance(sk, dict) or not isinstance(sk.get('phases'), list):
        rep.err(f'{p}: the skeleton must be an object with a "phases" list')
        return None
    good = []
    for i, ph in enumerate(sk['phases']):
        where = f'phase {i + 1}'
        if not isinstance(ph, dict):
            rep.err(f'{where}: must be an object')
            continue
        tag = ph.get('tag')
        if not isinstance(tag, str) or not TAG_RE.match(tag):
            rep.err(f'{where}: tag {tag!r} must be 2-5 lowercase letters or digits, starting with a letter')
            continue
        where = f'phase {i + 1} ({tag})'
        bad = False
        for f in ('spec', 'reqs', 'closes', 'files', 'edits'):
            v = ph.get(f, [])
            if not isinstance(v, list) or any(not isinstance(x, str) for x in v):
                rep.err(f'{where}: {f} must be a list of strings')
                bad = True
        if not isinstance(ph.get('gpu_window', False), bool):
            rep.err(f'{where}: gpu_window must be true or false')
            bad = True
        if ph.get('slice') not in SLICES:
            rep.err(f'{where}: slice must be one of {SLICES}')
            bad = True
        eu = ph.get('est_units', 0)
        if not isinstance(eu, int) or isinstance(eu, bool):
            rep.err(f'{where}: est_units must be a whole number')
            bad = True
        if not bad:
            good.append(ph)
    for k in ('deferred', 'spec_not_built', 'decisions'):
        if k in sk and not isinstance(sk[k], list):
            rep.err(f'skeleton: {k} must be a list')
            sk[k] = []
    sk['phases'] = good
    return sk


def phases_line(phases):
    return 'PHASES ' + ' '.join(f'{p["tag"]}/{p["slice"]}/{1 if p.get("gpu_window") else 0}' for p in phases)


# ---------- followups, skeleton-check, place-reqs, apply-placements ----------

def cmd_followups(args):
    fu = followups()
    write_json(UNITS / 'followups.json', {'count': len(fu), 'items': [{'id': k, **v} for k, v in fu.items()]})
    by = {}
    for k in fu:
        by[k.split(':')[0]] = by.get(k.split(':')[0], 0) + 1
    print(f'followups: 0 errors, 0 warnings ({len(fu)} follow-ups -> {UNITS / "followups.json"}: '
          + ', '.join(f'{k} {v}' for k, v in by.items()) + ')')
    if args.prefix:
        mine = [k for k in fu if any(k.startswith(p) for p in args.prefix)]
        for k in mine:
            print(k)
        print(f'COUNT {len(mine)}')
    return 0


def skeleton_checks(sk, rep, stage):
    phases = sk['phases']
    if not phases:
        rep.err('no phases')
    tags, last_slice, gpu_seen, order = set(), -1, {}, {}
    for i, ph in enumerate(phases):
        tag, where = ph['tag'], f'phase {i + 1} ({ph["tag"]})'
        if tag in tags:
            rep.err(f'{where}: duplicate tag')
        tags.add(tag)
        order[tag] = i
        k = SLICES.index(ph['slice'])
        if k < last_slice:
            rep.err(f'{where}: slice {ph["slice"]} comes after a later slice; phases must run M1a, then M1b, then M1c')
        last_slice = max(last_slice, k)
        if ph.get('gpu_window') is True:
            gpu_seen[ph['slice']] = True
        elif gpu_seen.get(ph['slice']):
            rep.err(f'{where}: not a GPU window, but after a GPU-window phase of {ph["slice"]}; GPU phases go last in their slice')
        for f in ('name', 'summary'):
            if not isinstance(ph.get(f), str) or not ph.get(f).strip():
                rep.err(f'{where}: missing {f}')
        eu = ph.get('est_units', 0)
        if not (6 <= eu <= 15):
            rep.warn(f'{where}: est_units {eu} is outside 6-15')
    # files and edits
    owner = []
    for ph in phases:
        for f in ph.get('files', []):
            if outside(f) or any(c in f for c in '*?{}') or pkey(f) in FORBIDDEN:
                rep.err(f'phase {ph["tag"]}: file {f} must be a repo path, not a glob or docs/STATUS.md')
            for g, t in owner:
                if t != ph['tag'] and overlaps(f, g):
                    rep.err(f'file {norm_path(f)} is created by two phases: {t} and {ph["tag"]}')
            owner.append((f, ph['tag']))
            if exists(f) and not norm_path(f).endswith('/'):
                rep.warn(f'phase {ph["tag"]} lists {norm_path(f)} under files (created), but it exists already: put it under edits, unless the phase rewrites it')
    for ph in phases:
        for f in ph.get('edits', []):
            if outside(f) or pkey(f) in FORBIDDEN:
                rep.err(f'phase {ph["tag"]}: edits {f} must be a repo path other than docs/STATUS.md')
                continue
            src = [t for g, t in owner if overlaps(f, g)]
            if not src and plain(norm_path(f)) and not exists(f) and pkey(f) != 'docs/spec.md':
                rep.warn(f'phase {ph["tag"]} edits {norm_path(f)}, which neither exists nor is created by a phase')
            elif src and any(order[t] > order[ph['tag']] for t in src):
                rep.err(f'phase {ph["tag"]} edits {norm_path(f)}, which a later phase ({", ".join(src)}) creates')
    # SPEC coverage
    if not SPEC.exists():
        rep.err(f'{SPEC} does not exist')
    else:
        idx = spec_index(SPEC)
        if not has_m1(idx):
            rep.err('docs/SPEC.md has no §21-§34: SPEC v2 is not in place')
        exempt = not_built(sk)
        cited = cites(x for ph in phases for x in ph.get('spec', [])) | exempt
        miss = [n for n in m1_subsections(idx) if not covered(n, cited)]
        if miss:
            rep.err(f'{len(miss)} M1 sub-sections (§21-§34) in no phase (or spec_not_built with a reason): ' + ', '.join('§' + n for n in miss))
        ch = [n for n in changed_subsections(idx) if not covered(n, cited)]
        if ch:
            rep.warn(f'{len(ch)} parts of §0-§20 that v2 changed are cited by no phase (a listing may be covered by its rows\' phases; check each): ' + ', '.join('§' + n for n in ch))
        bad = sorted(c for c in cites(x for ph in phases for x in ph.get('spec', [])) if c not in idx)
        if bad:
            rep.warn(f'{len(bad)} citations match no SPEC heading: ' + ', '.join('§' + c for c in bad[:60]))
        for x in as_list(sk.get('spec_not_built')):
            if not isinstance(x, dict) or not x.get('section') or not x.get('why'):
                rep.err(f'spec_not_built entry {x!r} needs section and why')
    rep.tail.append(phases_line(phases))
    UNITS.mkdir(parents=True, exist_ok=True)
    (UNITS / 'phases.txt').write_text(phases_line(phases) + '\n', encoding='utf-8', newline='\n')
    if stage == 'structure':
        return
    # requirements
    known, deferred = req_rows(), deferred_reqs()
    placed = {}
    for ph in phases:
        for r in ph.get('reqs', []):
            placed.setdefault(r, []).append(ph)
    unknown = sorted(r for r in placed if r not in known)
    if unknown:
        rep.err(f'{len(unknown)} unknown requirement ids: {", ".join(unknown[:40])}')
    missing = sorted(r for r in known if r not in placed and r not in deferred)
    if missing:
        rep.err(f'{len(missing)} requirements in no phase (and not deferred in spec-v2/coverage): {", ".join(missing)}')
    off = sorted(f'{r} in {ph["tag"]} ({ph["slice"]})' for r, phs in placed.items() for ph in phs
                 if r[:1] in SLICE_OF_PREFIX and SLICE_OF_PREFIX[r[:1]] != ph['slice'])
    if off:
        rep.warn(f'{len(off)} requirements placed outside their own slice (fine if an earlier slice must build them): {", ".join(off[:60])}')
    rep.note(f'requirements: {len(known)} known, {len(deferred)} deferred by the spec, {len([r for r in known if r in placed])} in a phase')
    if stage == 'reqs':
        return
    # follow-ups
    fu = followups()
    dfu = {}
    for d in as_list(sk.get('deferred')):
        if not isinstance(d, dict) or not d.get('id') or not d.get('to') or not d.get('why'):
            rep.err(f'deferred entry {d!r} needs id, to and why')
            continue
        if re.match(r'^\s*m1', str(d['to']), re.I):
            rep.err(f'deferred {d["id"]} to {d["to"]}: work inside M1 is placed in a phase, not deferred')
        dfu[d['id']] = d
    placed_fu = {}
    for ph in phases:
        for c in ph.get('closes', []):
            placed_fu.setdefault(c, []).append(ph['tag'])
    unknown = sorted(c for c in list(placed_fu) + list(dfu) if c not in fu)
    if unknown:
        rep.err(f'{len(unknown)} unknown follow-up ids (see units/followups.json): {", ".join(unknown[:40])}')
    missing = sorted(c for c in fu if c not in placed_fu and c not in dfu)
    if missing:
        rep.err(f'{len(missing)} follow-ups neither placed in a phase nor deferred: {", ".join(missing)}')
    both = sorted(c for c in placed_fu if c in dfu)
    if both:
        rep.warn(f'{len(both)} follow-ups both placed and deferred: {", ".join(both)}')
    twice = sorted(c for c, t in placed_fu.items() if len(t) > 1)
    if twice:
        rep.warn(f'{len(twice)} follow-ups placed in more than one phase (fine if each closes its own part): {", ".join(twice[:40])}')
    rep.note(f'follow-ups: {len(fu)} known, {len(placed_fu)} placed, {len(dfu)} deferred')
    if not (UNITS / 'plan-head.md').exists():
        rep.err(f'{UNITS / "plan-head.md"} does not exist')
    rep.note(f'phases: {len(phases)}; estimated units: {sum(ph.get("est_units") or 0 for ph in phases)}')


def cmd_skeleton_check(args):
    rep = Report()
    sk = load_skeleton(rep)
    if sk is not None:
        skeleton_checks(sk, rep, args.stage)
    return rep.finish(f'skeleton-check --stage {args.stage}', UNITS / 'skeleton-report.md')


def cmd_place_reqs(_args):
    rep = Report()
    p = UNITS / 'skeleton.json'
    sk = load_skeleton(rep)
    if sk is None or rep.errors:
        rep.note('nothing placed: fix the skeleton first')
        return rep.finish('place-reqs')
    raw = load_json(p)       # write back into the file as it is, not the filtered copy
    phases = sk['phases']
    where, deferred = coverage_where()
    known = req_rows()
    placed = {r for ph in phases for r in ph.get('reqs', [])}
    cit = [(ph, cites(ph.get('spec', []))) for ph in phases]
    new, unplaced, close = {}, [], []
    for r in known:
        if r in placed or r in deferred:
            continue
        locs = cites(where.get(r, []))
        best, best_score, ties = None, -1, []
        for ph, cs in cit:
            for c in cs:
                for w in locs:
                    if c == w or w.startswith(c + '.') or c.startswith(w + '.'):
                        score = min(len(c.split('.')), len(w.split('.'))) * 10 + (5 if SLICE_OF_PREFIX.get(r[:1]) == ph['slice'] else 0)
                        if score > best_score:
                            best, best_score, ties = ph, score, [ph['tag']]
                        elif score == best_score and ph['tag'] not in ties:
                            ties.append(ph['tag'])
        if best is None:
            unplaced.append(f'{r} (SPEC meets it at {", ".join(where.get(r, [])) or "nowhere"})')
            continue
        new.setdefault(best['tag'], []).append(r)
        if len(ties) > 1:
            close.append(f'{r} -> {best["tag"]} (also: {", ".join(t for t in ties if t != best["tag"])})')
    for ph in raw['phases']:
        if isinstance(ph, dict) and ph.get('tag') in new:
            ph['reqs'] = list(ph.get('reqs') or []) + new[ph['tag']]
    write_json(p, raw)
    rep.note(f'placed {sum(len(v) for v in new.values())} requirements: ' + ', '.join(f'{t} {len(v)}' for t, v in new.items()))
    if unplaced:
        rep.warn(f'{len(unplaced)} requirements could not be placed (no phase cites where SPEC meets them): ' + '; '.join(unplaced))
    if close:
        rep.warn(f'{len(close)} placements chose between phases citing the same place (check each): ' + '; '.join(close))
    return rep.finish('place-reqs', UNITS / 'place-reqs-report.md')


def cmd_apply_placements(_args):
    rep = Report()
    p = UNITS / 'skeleton.json'
    sk = load_skeleton(rep)
    if sk is None or rep.errors:
        rep.note('nothing applied: fix the skeleton first')
        return rep.finish('apply-placements')
    raw = load_json(p)
    tags = {ph['tag'] for ph in sk['phases']}
    fu = followups()
    got = {}
    files = sorted(UNITS.glob('placement-*.json'))
    if not files:
        rep.err('no units/placement-*.json files')
    for f in files:
        try:
            d = load_json(f)
        except Exception as e:  # noqa: BLE001
            rep.err(f'{f.name} does not parse: {e}')
            continue
        if not isinstance(d, dict) or not isinstance(d.get('placements'), list):
            rep.err(f'{f.name}: needs a "placements" list')
            continue
        if d.get('complete') is not True:
            rep.err(f'{f.name}: not marked complete (its placer has not finished)')
        for x in d['placements']:
            if not isinstance(x, dict) or x.get('id') not in fu:
                rep.err(f'{f.name}: unknown follow-up {x.get("id") if isinstance(x, dict) else x!r}')
                continue
            if x['id'] in got:
                rep.err(f'{x["id"]} is placed by both {got[x["id"]][0]} and {f.name}')
                continue
            ph, dfr = x.get('phase'), x.get('deferred')
            if ph:
                if ph not in tags:
                    rep.err(f'{f.name}: {x["id"]} placed in unknown phase {ph}')
                    continue
            elif not (isinstance(dfr, dict) and dfr.get('to') and dfr.get('why')):
                rep.err(f'{f.name}: {x["id"]} needs a phase, or deferred with to and why')
                continue
            got[x['id']] = (f.name, ph, dfr)
    if rep.errors:
        rep.note('nothing applied')
        return rep.finish('apply-placements', UNITS / 'apply-placements-report.md')
    ids = set(got)
    raw['deferred'] = [d for d in as_list(raw.get('deferred')) if not (isinstance(d, dict) and d.get('id') in ids)]
    for ph in raw['phases']:
        if isinstance(ph, dict):
            ph['closes'] = [c for c in (ph.get('closes') or []) if c not in ids]
    by_tag = {ph.get('tag'): ph for ph in raw['phases'] if isinstance(ph, dict)}
    for fid, (_, ph, dfr) in got.items():
        if ph:
            by_tag[ph].setdefault('closes', []).append(fid)
        else:
            raw['deferred'].append({'id': fid, 'to': dfr['to'], 'why': dfr['why']})
    write_json(p, raw)
    left = sorted(k for k in fu if k not in ids)
    if left:
        rep.warn(f'{len(left)} follow-ups no placement file covers: {", ".join(left)}')
    rep.note(f'applied {len(got)} placements: {sum(1 for v in got.values() if v[1])} to phases, {sum(1 for v in got.values() if not v[1])} deferred')
    return rep.finish('apply-placements', UNITS / 'apply-placements-report.md')


# ---------- part-check ----------

def phase_maps(sk):
    order = {ph['tag']: i for i, ph in enumerate(sk['phases'])}
    files = [(f, ph['tag']) for ph in sk['phases'] for f in ph.get('files', [])]
    return order, files


def file_phases(path, files):
    return sorted({t for f, t in files if overlaps(path, f)})


def load_part(tag, rep):
    p = UNITS / f'{tag}.json'
    if not p.exists():
        rep.err(f'{p} does not exist')
        return None
    try:
        part = load_json(p)
    except Exception as e:  # noqa: BLE001
        rep.err(f'{p} does not parse: {e}')
        return None
    if not isinstance(part, dict) or not isinstance(part.get('units'), list):
        rep.err(f'{p}: must be an object with a "units" list')
        return None
    return part


def cmd_part_check(args):
    rep = Report()
    tag = args.tag
    out = UNITS / f'{tag}-report.md'
    sk = load_skeleton(rep)
    if sk is None:
        return rep.finish(f'part-check {tag}', out)
    ph = next((p for p in sk['phases'] if p['tag'] == tag), None)
    if ph is None:
        rep.err(f'no phase {tag} in the skeleton')
        return rep.finish(f'part-check {tag}', out)
    part = load_part(tag, rep)
    if part is None:
        return rep.finish(f'part-check {tag}', out)
    order, files = phase_maps(sk)
    me = order[tag]
    units = part['units']
    if not units:
        rep.err('no units')
    ids = [u.get('id') for u in units if isinstance(u, dict)]
    known_reqs, fu = req_rows(), followups()
    seen, good = set(), []
    for k, u in enumerate(units):
        where = f'unit {k + 1} ({u.get("id", "no id") if isinstance(u, dict) else "?"})'
        if not check_fields(u, rep, where):
            continue
        good.append(u)
        check_paths(u, rep, where)
        size_warnings(u, rep, where)
        uid = u['id']
        if not uid.startswith(tag + '-'):
            rep.err(f'{where}: id must start with "{tag}-"')
        if uid in seen:
            rep.err(f'{where}: duplicate id')
        if u['gpu'] and not ph.get('gpu_window'):
            rep.err(f'{where}: a gpu unit in a phase that is not a GPU window')
        if not u['gpu'] and gpu_marked(u):
            rep.err(f'{where}: its tests or acceptance use the real GPU window (VOXPOP_GPU_WINDOW or gpu_window.py run), so it must be gpu true')
        for d in u['deps']:
            if d.startswith('phase:'):
                t = d[6:]
                if t not in order:
                    rep.err(f'{where}: dep {d}: no such phase')
                elif order[t] >= me:
                    rep.err(f'{where}: dep {d} is not an earlier phase')
            elif d.startswith('owner:'):
                ts = file_phases(d[6:], files)
                if not ts:
                    rep.warn(f'{where}: dep {d}: no phase lists that file; the merge must find a unit owning it')
                elif any(order[t] > me for t in ts):
                    rep.err(f'{where}: dep {d} is owned by a later phase ({", ".join(ts)})')
            elif d.startswith(tag + '-'):
                if d not in ids:
                    rep.err(f'{where}: dep {d}: no such unit in this file')
                elif d not in seen:
                    rep.warn(f'{where}: dep {d} comes later in this file (the merge reorders the phase, but list units in build order)')
            else:
                t = d.split('-')[0]
                if t not in order:
                    rep.err(f'{where}: dep {d}: unknown (use a unit id, phase:<tag> or owner:<path>)')
                elif order[t] >= me:
                    rep.err(f'{where}: dep {d} is in phase {t}, which is not earlier')
        for p in u['owns']:
            ts = [t for t in file_phases(p, files) if t != tag]
            if ts:
                rep.err(f'{where}: owns {norm_path(p)}, which the skeleton gives to phase {", ".join(ts)}')
        for p in u['also_edits']:
            ts = [t for t in file_phases(p, files) if order[t] > me]
            if ts:
                rep.err(f'{where}: also edits {norm_path(p)}, which a later phase ({", ".join(ts)}) creates')
        bad = [r for r in u['reqs'] if r not in known_reqs]
        if bad:
            rep.err(f'{where}: unknown requirement ids {bad}')
        bad = [c for c in u['closes'] if c not in fu]
        if bad:
            rep.err(f'{where}: unknown follow-up ids {bad}')
        seen.add(uid)
    allown = [(p, u['id']) for u in good for p in u['owns']]
    for i, (a, ua) in enumerate(allown):
        for b, ub in allown[i + 1:]:
            if ua != ub and overlaps(a, b):
                rep.err(f'{norm_path(a)} is owned by both {ua} and {ub}')
    for f in ph.get('files', []):
        if not any(overlaps(f, p) for p, _ in allown):
            rep.err(f'the skeleton gives this phase {norm_path(f)} to create, but no unit owns it')
    got_reqs = {r for u in good for r in u['reqs']}
    miss = [r for r in ph.get('reqs', []) if r not in got_reqs]
    if miss:
        rep.err(f'requirements the skeleton gives this phase that no unit lists: {", ".join(miss)}')
    got_fu = {c for u in good for c in u['closes']}
    miss = [c for c in ph.get('closes', []) if c not in got_fu]
    if miss:
        rep.err(f'follow-ups the skeleton gives this phase that no unit closes: {", ".join(miss)}')
    cited = cites(x for u in good for x in u['spec'])
    want = cites(ph.get('spec', []))
    miss = sorted(n for n in want if n.count('.') >= 1 and not covered(n, cited))
    if miss:
        rep.warn(f'sections the skeleton gives this phase that no unit cites: {", ".join("§" + n for n in miss)}')
    if ph.get('gpu_window') and not any(u['gpu'] for u in good):
        rep.warn('a GPU-window phase with no gpu unit')
    if part.get('complete') is not True:
        rep.warn('the file is not marked "complete": true yet')
    rep.note(f'{len(units)} units, {sum(u["est_minutes"] for u in good)} minutes')
    return rep.finish(f'part-check {tag}', out)


# ---------- merge ----------

def sinks_of(ids, by_id):
    inner = {d for i in ids for d in by_id[i]['deps'] if d in ids}
    return [i for i in ids if i not in inner]


def roots_of(ids, by_id):
    s = set(ids)
    return [i for i in ids if not any(d in s for d in by_id[i]['deps'])]


def cmd_merge(args):
    rep = Report()
    out = UNITS / 'merge-report.md'
    sk = load_skeleton(rep)
    if sk is None:
        return rep.finish('merge', out)
    phases = sk['phases']
    date = args.date or sk.get('written') or 'undated'
    parts = {}
    for ph in phases:
        part = load_part(ph['tag'], rep)
        if part is not None:
            if not part['units']:
                rep.err(f'phase {ph["tag"]}: no units')
            parts[ph['tag']] = part['units']
    if rep.errors:
        return rep.finish('merge', out)
    units, by_id = [], {}
    for ph in phases:
        for k, u in enumerate(parts[ph['tag']]):
            where = f'{ph["tag"]} unit {k + 1} ({u.get("id", "no id") if isinstance(u, dict) else "?"})'
            if not check_fields(u, rep, where, extras_ok=False):
                continue
            check_paths(u, rep, where)
            u = dict(u)
            u['slice'], u['phase'] = ph['slice'], ph['tag']
            u['deps'] = list(u['deps'])
            for f in ('owns', 'also_edits'):
                u[f] = [norm_path(x) for x in u[f]]
            if u['id'] in by_id:
                rep.err(f'duplicate unit id {u["id"]}')
                continue
            by_id[u['id']] = u
            units.append(u)
    if rep.errors:
        rep.note(f'{OUT_JSON} not written')
        return rep.finish('merge', out)
    owners = []
    for u in units:
        for p in u['owns']:
            for q, o in owners:
                if o != u['id'] and overlaps(p, q):
                    rep.err(f'{p} is owned by both {o} and {u["id"]}')
            owners.append((p, u['id']))

    def owners_of(path):
        return sorted({o for q, o in owners if overlaps(path, q)})

    for u in units:
        res = []
        for d in u['deps']:
            if d.startswith('phase:'):
                res.append(d)
            elif d.startswith('owner:'):
                os_ = owners_of(d[6:])
                if not os_:
                    rep.err(f'{u["id"]}: dep {d}: no unit owns that file')
                res.extend(os_)
            else:
                if d not in by_id:
                    rep.err(f'{u["id"]}: dep {d}: no such unit')
                res.append(d)
        for p in u['also_edits']:
            res.extend(o for o in owners_of(p) if o != u['id'])
        u['deps'] = res
    phase_ids = {ph['tag']: [u['id'] for u in parts[ph['tag']] if isinstance(u, dict) and u.get('id') in by_id] for ph in phases}
    sinks = {t: sinks_of(ids, by_id) for t, ids in phase_ids.items()}
    for u in units:
        res = []
        for d in u['deps']:
            if d.startswith('phase:'):
                t = d[6:]
                if t not in sinks or not sinks[t]:
                    rep.err(f'{u["id"]}: dep {d}: no such phase, or it has no units')
                else:
                    res.extend(sinks[t])
            else:
                res.append(d)
        u['deps'] = res
    # gates: each slice after the previous one; each GPU-window phase after the rest of its slice
    added_slice = added_gpu = 0
    prev = None
    for s in SLICES:
        ids = [i for ph in phases if ph['slice'] == s for i in phase_ids[ph['tag']]]
        if not ids:
            continue
        if prev:
            gate = sinks_of(prev, by_id)
            for r in roots_of(ids, by_id):
                for g in gate:
                    if g not in by_id[r]['deps']:
                        by_id[r]['deps'].append(g)
                        added_slice += 1
        rest = [i for ph in phases if ph['slice'] == s and ph.get('gpu_window') is not True for i in phase_ids[ph['tag']]]
        for ph in phases:
            if ph['slice'] == s and ph.get('gpu_window') is True and rest:
                gate = sinks_of(rest, by_id)
                for r in roots_of(phase_ids[ph['tag']], by_id):
                    for g in gate:
                        if g not in by_id[r]['deps']:
                            by_id[r]['deps'].append(g)
                            added_gpu += 1
        prev = ids
    for u in units:
        u['deps'] = [d for i, d in enumerate(u['deps']) if d != u['id'] and d not in u['deps'][:i]]
    # order: phases in skeleton order; inside a phase, a stable topological sort
    ordered = []
    for ph in phases:
        ids = phase_ids[ph['tag']]
        pending, placed = list(ids), set()
        while pending:
            nxt = next((i for i in pending if all(d in placed or d not in ids for d in by_id[i]['deps'])), None)
            if nxt is None:
                rep.err(f'phase {ph["tag"]}: a dependency cycle among {", ".join(pending)}')
                ordered.extend(pending)
                break
            pending.remove(nxt)
            placed.add(nxt)
            ordered.append(nxt)
    pos = {i: k for k, i in enumerate(ordered)}
    for i in ordered:
        for d in by_id[i]['deps']:
            if d in pos and pos[d] > pos[i]:
                rep.err(f'{i} depends on {d}, which comes later (in phase {by_id[d]["phase"]})')
    rep.note(f'gate deps added: {added_slice} (slice after slice), {added_gpu} (GPU windows after the rest of their slice)')
    order_keys = ['id', 'title', 'slice', 'phase'] + KEYS[2:]
    out_units = []
    for i in ordered:
        u = by_id[i]
        out_units.append({**{k: u[k] for k in order_keys if k in u}, **{k: v for k, v in u.items() if k not in order_keys}})
    rules = sk.get('runner_rules')
    data = {
        'schema': 1, 'milestone': 'M1', 'written_at': date,
        'spec': 'docs/SPEC.md v2 draft 1', 'plan': 'docs/PLAN.md v0.3 §15 (M1a, M1b, M1c)',
        'human_readable': 'docs/build/M1-PLAN.md',
        'state_dirs': {'running': 'docs/build/m1/running/', 'done': 'docs/build/m1/done/',
                       'blocked': 'docs/build/m1/blocked/', 'errata': 'docs/build/m1/spec-errata/'},
        'max_parallel': 3,
        'runner_rules': rules if isinstance(rules, list) and rules and all(isinstance(x, str) for x in rules) else DEFAULT_RULES,
        'slices': [{'id': s, 'phases': [ph['tag'] for ph in phases if ph['slice'] == s]} for s in SLICES],
        'phases': [{'id': f'p{k + 1:02d}', 'tag': ph['tag'], 'name': ph['name'], 'slice': ph['slice'],
                    'gpu_window': ph.get('gpu_window') is True, 'summary': ph.get('summary', ''),
                    'units': [i for i in ordered if by_id[i]['phase'] == ph['tag']]} for k, ph in enumerate(phases)],
        'units': out_units,
    }
    if rep.errors:
        rep.note(f'{OUT_JSON} not written')
        return rep.finish('merge', out)
    write_json(OUT_JSON, data)
    rep.note(f'wrote {OUT_JSON}: {len(out_units)} units in {len(phases)} phases, {sum(u["est_minutes"] for u in out_units)} minutes')
    return rep.finish('merge', out)


# ---------- check (the merged plan, or M0's as a self-test) ----------

def cmd_check(args):
    rep = Report()
    m0 = args.m0
    out = None if m0 else UNITS / 'check-report.md'
    path = M0_JSON if m0 else OUT_JSON
    if not path.exists():
        rep.err(f'{path} does not exist (run merge first)')
        return rep.finish('check', out)
    data = load_json(path)
    units = data.get('units') if isinstance(data, dict) else None
    if not isinstance(units, list):
        rep.err(f'{path}: no units list')
        return rep.finish('check', out)
    pos, by_id, good = {}, {}, []
    for k, u in enumerate(units):
        where = f'unit {k + 1} ({u.get("id", "no id") if isinstance(u, dict) else "?"})'
        if not check_fields(u, rep, where, M0_FIELDS if m0 else FIELDS, extras_ok=not m0):
            continue
        if not m0:
            check_paths(u, rep, where)
        size_warnings(u, rep, where)
        if u['id'] in by_id:
            rep.err(f'{where}: duplicate id')
            continue
        by_id[u['id']] = u
        pos[u['id']] = len(good)
        good.append(u)
    units = good
    for u in units:
        for d in u['deps']:
            if d not in pos:
                rep.err(f'{u["id"]}: dep {d} does not exist')
            elif pos[d] >= pos[u['id']]:
                rep.err(f'{u["id"]}: dep {d} does not come earlier in the list')
    memo = {}

    def ancestors(i):
        if i in memo:
            return memo[i]
        memo[i] = set()
        acc = set()
        for d in by_id[i]['deps']:
            if d in by_id and pos[d] < pos[i]:
                acc.add(d)
                acc |= ancestors(d)
        memo[i] = acc
        return acc
    owners = []
    for u in units:
        for p in u['owns']:
            for q, o in owners:
                if o != u['id'] and overlaps(p, q):
                    rep.err(f'{norm_path(p)} is owned by both {o} and {u["id"]}')
            owners.append((p, u['id']))

    def owners_of(p):
        return sorted({o for q, o in owners if overlaps(p, q)})
    m0_files = set()
    if not m0 and M0_JSON.exists():
        for u in load_json(M0_JSON)['units']:
            m0_files.update(pkey(p) for p in u.get('owns', []))
    for u in units:
        for p in u['also_edits']:
            os_ = owners_of(p)
            if u['id'] in os_:
                rep.err(f'{u["id"]}: also edits {norm_path(p)}, which it owns')
            for o in (x for x in os_ if x != u['id']):
                if pos[o] > pos[u['id']]:
                    rep.err(f'{u["id"]}: also edits {norm_path(p)}, which {o} creates later')
                elif o not in ancestors(u['id']):
                    rep.err(f'{u["id"]}: also edits {norm_path(p)} but does not depend on its owner {o}')
            if not os_ and plain(norm_path(p)) and not exists(p) and pkey(p) != 'docs/spec.md' and not (m0 and outside(p)):
                rep.err(f'{u["id"]}: also edits {norm_path(p)}, which no unit creates and which does not exist')
        if not m0:
            for p in u['owns']:
                if plain(norm_path(p)) and not norm_path(p).endswith('/') and (pkey(p) in m0_files or (REPO / norm_path(p)).is_file()):
                    rep.warn(f'{u["id"]}: owns {norm_path(p)}, which exists already (M0): it will rewrite it from scratch; if it only changes it, list it under also_edits')
    for u in units:
        mine = {pkey(p) for p in u['owns'] + u['also_edits']}
        for cmd in u['tests']:
            for m in re.finditer(r'(?<![\w/])(tests(?:_gpu)?/[\w/.-]+\.py)', cmd):
                f = 'engine/' + m.group(1)
                os_ = owners_of(f)
                if pkey(f) in mine or any(pos[o] <= pos[u['id']] for o in os_) or exists(f):
                    continue
                rep.err(f'{u["id"]}: its test command runs {f}, which neither exists nor is created by it or an earlier unit')
    if m0:
        first_gpu = next((k for k, u in enumerate(units) if u['gpu']), None)
        if first_gpu is not None:
            late = [u['id'] for u in units[first_gpu:] if not u['gpu']]
            rep.note(f'M0: first gpu unit at #{first_gpu + 1}; {len(late)} units that are not gpu come after it: {", ".join(late)}')
        rep.note(f'{len(units)} units, {sum(u["est_minutes"] for u in units)} minutes')
        return rep.finish('check --m0', None)
    # GPU labels, GPU windows last, slices in order, and the gates in the deps
    phases = [p for p in as_list(data.get('phases')) if isinstance(p, dict)]
    phase_of = {ph.get('tag'): ph for ph in phases}
    for s in SLICES:
        seen_gpu = False
        for ph in [p for p in phases if p.get('slice') == s]:
            if ph.get('gpu_window') is True:
                seen_gpu = True
            elif seen_gpu:
                rep.err(f'phase {ph.get("tag")} ({s}) is not a GPU window but comes after one')
    for u in units:
        ph = phase_of.get(u.get('phase'))
        if u['gpu'] and not (ph and ph.get('gpu_window') is True):
            rep.err(f'{u["id"]}: a gpu unit outside a GPU-window phase')
        if not u['gpu'] and gpu_marked(u):
            rep.err(f'{u["id"]}: its tests or acceptance use the real GPU window, so it must be gpu true')
    for ph in phases:
        if ph.get('gpu_window') is True and not any(by_id[i]['gpu'] for i in as_list(ph.get('units')) if i in by_id):
            rep.warn(f'phase {ph.get("tag")} is a GPU window with no gpu unit')
        if not ph.get('units'):
            rep.err(f'phase {ph.get("tag")} has no units')
    sl = [u.get('slice') for u in units]
    for k in range(1, len(sl)):
        if sl[k] in SLICES and sl[k - 1] in SLICES and SLICES.index(sl[k]) < SLICES.index(sl[k - 1]):
            rep.err(f'{units[k]["id"]}: slice {sl[k]} after {sl[k - 1]}; the slices run in order')
    prev = None
    for s in SLICES:
        ids = [u['id'] for u in units if u.get('slice') == s]
        if not ids:
            continue
        if prev:
            for i in ids:
                miss = len(prev - ancestors(i))
                if miss:
                    rep.err(f'{i} ({s}) can start before {miss} units of the previous slice are done (its deps must reach the whole previous slice)')
        rest = {u['id'] for u in units if u.get('slice') == s and (phase_of.get(u.get('phase')) or {}).get('gpu_window') is not True}
        for u in units:
            if u.get('slice') == s and (phase_of.get(u.get('phase')) or {}).get('gpu_window') is True:
                miss = len(rest - ancestors(u['id']))
                if miss:
                    rep.err(f'{u["id"]} (a GPU-window unit) can start before {miss} other units of {s} are done')
        prev = set(ids)
    # coverage: requirements
    known, deferred = req_rows(), deferred_reqs()
    got = {}
    for u in units:
        for r in u['reqs']:
            got.setdefault(r, []).append(u['id'])
    unknown = sorted(r for r in got if r not in known)
    if unknown:
        rep.err(f'{len(unknown)} unknown requirement ids: {", ".join(unknown[:40])}')
    missing = sorted(r for r in known if r not in got and r not in deferred)
    if missing:
        rep.err(f'{len(missing)} requirements no unit implements: {", ".join(missing)}')
    rep.note(f'requirements: {len(known)}; {len([r for r in known if r in got])} implemented by a unit; {len(deferred)} deferred by the spec ({", ".join(sorted(deferred))})')
    # coverage: SPEC and the skeleton's files
    sk = {}
    if (UNITS / 'skeleton.json').exists():
        try:
            sk = load_json(UNITS / 'skeleton.json')
        except Exception as e:  # noqa: BLE001
            rep.err(f'skeleton.json does not parse: {e}')
    sk = sk if isinstance(sk, dict) else {}
    if not SPEC.exists():
        rep.err(f'{SPEC} does not exist')
    else:
        idx = spec_index(SPEC)
        if not has_m1(idx):
            rep.err('docs/SPEC.md has no §21-§34: SPEC v2 is not in place')
        cited = cites(x for u in units for x in u['spec']) | not_built(sk)
        miss = [n for n in m1_subsections(idx) if not covered(n, cited)]
        if miss:
            rep.err(f'{len(miss)} M1 sub-sections (§21-§34) no unit cites (or spec_not_built gives a reason): ' + ', '.join('§' + n for n in miss))
        ch = changed_subsections(idx)
        chm = [n for n in ch if not covered(n, cited)]
        if chm:
            rep.warn(f'{len(chm)} of the {len(ch)} parts of §0-§20 that v2 changed are cited by no unit (a listing may be covered by the units of its rows; check each): ' + ', '.join('§' + n for n in chm))
        bad = sorted(c for c in cites(x for u in units for x in u['spec']) if c not in idx)
        if bad:
            rep.warn(f'{len(bad)} SPEC citations that match no heading: ' + ', '.join('§' + c for c in bad[:60]))
    for ph in as_list(sk.get('phases')):
        if isinstance(ph, dict):
            for f in strs(ph.get('files')):
                if not owners_of(f):
                    rep.err(f'the skeleton gives phase {ph.get("tag")} {norm_path(f)} to create, but no unit owns it')
    # coverage: follow-ups
    fu = followups()
    dfu = {d.get('id') for d in as_list(sk.get('deferred')) if isinstance(d, dict)}
    closed = {c for u in units for c in u['closes']}
    unknown = sorted(c for c in closed if c not in fu)
    if unknown:
        rep.err(f'{len(unknown)} unknown follow-up ids: {", ".join(unknown[:40])}')
    missing = sorted(c for c in fu if c not in closed and c not in dfu)
    if missing:
        rep.err(f'{len(missing)} follow-ups no unit closes and the skeleton does not defer: {", ".join(missing)}')
    rep.note(f'follow-ups: {len(fu)}; {len([c for c in fu if c in closed])} closed by a unit; {len([c for c in fu if c in dfu])} deferred')
    by_phase = {}
    for u in units:
        by_phase.setdefault(u.get('phase'), []).append(u)
    for t, us in by_phase.items():
        if not (6 <= len(us) <= 15):
            rep.warn(f'phase {t} has {len(us)} units (outside 6-15)')
        rep.note(f'phase {t}: {len(us)} units, {sum(u["est_minutes"] for u in us)} minutes, {sum(1 for u in us if u["gpu"])} gpu')
    rep.note(f'total: {len(units)} units, {sum(u["est_minutes"] for u in units)} minutes, {sum(1 for u in units if u["gpu"])} gpu')
    return rep.finish('check', out)


# ---------- render ----------

def md_list(items):
    return ', '.join(f'`{x}`' for x in items)


def render_unit(n, u):
    out = [f'#### {n}. `{u["id"]}` — {esc(u["title"])}', '']
    meta = [f'{u["est_minutes"]} min']
    if u.get('gpu'):
        meta.append('**gpu**')
    meta.append('deps: ' + (md_list(u['deps']) if u['deps'] else 'none'))
    out += [' · '.join(meta), '']
    if u.get('owns'):
        out.append(f'- **Owns:** {md_list(u["owns"])}')
    if u.get('also_edits'):
        out.append(f'- **Also edits:** {md_list(u["also_edits"])}')
    out.append('- **Spec:**')
    out += [f'  - {esc(s)}' for s in u['spec']]
    if u.get('reqs'):
        out.append(f'- **Requirements:** {", ".join(u["reqs"])}')
    if u.get('closes'):
        out.append(f'- **Closes:** {", ".join(u["closes"])}')
    if u.get('port_sources'):
        out.append('- **Ported from ChapterStream (SPEC §32):** ' + '; '.join(esc(x) for x in u['port_sources']))
    if u.get('lyrebird_sources'):
        out.append('- **From LyreBird:** ' + '; '.join(esc(x) for x in u['lyrebird_sources']))
    if u.get('window_steps'):
        out.append('- **Window steps:** ' + '; '.join(esc(x) for x in u['window_steps']))
    for k, v in u.items():
        if k not in KEYS and k not in ('slice', 'phase', 'window_steps'):
            out.append(f'- **{k}:** ' + (esc('; '.join(map(str, v))) if isinstance(v, list) else esc(v)))
    out += ['- **Tests:**', '', '  ```bash']
    out += [f'  {t}' for t in u['tests']]
    out += ['  ```', '', f'- **Done when:** {u["acceptance"]}', '']
    return out


def cmd_render(_args):
    rep = Report()
    head = UNITS / 'plan-head.md'
    if not OUT_JSON.exists():
        rep.err(f'{OUT_JSON} does not exist (run merge first)')
    if not head.exists():
        rep.err(f'{head} does not exist')
    if rep.errors:
        return rep.finish('render', None)
    data = load_json(OUT_JSON)
    by_id = {u['id']: u for u in data['units']}
    num = {u['id']: k + 1 for k, u in enumerate(data['units'])}
    out = [head.read_text(encoding='utf-8-sig').rstrip('\n'), '', '## Phases at a glance', '',
           '| Phase | Slice | Units | Minutes | GPU | What |', '|---|---|---|---|---|---|']
    for k, ph in enumerate(data['phases']):
        us = [by_id[i] for i in ph['units']]
        out.append(f'| {k + 1}. {esc(ph["name"])} | {ph["slice"]} | {len(us)} | {sum(u["est_minutes"] for u in us)} | '
                   f'{sum(1 for u in us if u.get("gpu")) or ""} | {esc(ph["summary"])} |')
    total = data['units']
    out += ['', f'**Total:** {len(total)} units, {sum(u["est_minutes"] for u in total)} minutes, '
            f'{sum(1 for u in total if u.get("gpu"))} gpu units.', '', '## The units, phase by phase', '']
    for k, ph in enumerate(data['phases']):
        out += [f'### Phase {k + 1}: {ph["name"]} ({ph["slice"]}{", GPU window" if ph.get("gpu_window") else ""})', '',
                ph['summary'], '', '| # | id | title | deps | min | gpu |', '|---|---|---|---|---|---|']
        for i in ph['units']:
            u = by_id[i]
            out.append(f'| {num[i]} | `{i}` | {esc(u["title"])} | {md_list(u["deps"]) or "—"} | {u["est_minutes"]} | {"gpu" if u.get("gpu") else ""} |')
        out.append('')
        for i in ph['units']:
            out += render_unit(num[i], by_id[i])
    OUT_MD.write_text('\n'.join(out).rstrip('\n') + '\n', encoding='utf-8', newline='\n')
    rep.note(f'wrote {OUT_MD}')
    return rep.finish('render', None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('followups')
    p.add_argument('--prefix', nargs='*', default=[])
    p = sub.add_parser('skeleton-check')
    p.add_argument('--stage', choices=['structure', 'reqs', 'full'], default='full')
    sub.add_parser('place-reqs')
    sub.add_parser('apply-placements')
    p = sub.add_parser('part-check')
    p.add_argument('tag')
    p = sub.add_parser('merge')
    p.add_argument('--date', default=None)
    p = sub.add_parser('check')
    p.add_argument('--m0', action='store_true')
    sub.add_parser('render')
    args = ap.parse_args()
    fn = {'followups': cmd_followups, 'skeleton-check': cmd_skeleton_check, 'place-reqs': cmd_place_reqs,
          'apply-placements': cmd_apply_placements, 'part-check': cmd_part_check, 'merge': cmd_merge,
          'check': cmd_check, 'render': cmd_render}[args.cmd]
    try:
        code = fn(args)
    except Exception as e:  # noqa: BLE001
        print(f'{args.cmd}: 1 errors, 0 warnings (the tool itself failed: {type(e).__name__}: {e})')
        raise
    sys.exit(code)


if __name__ == '__main__':
    main()

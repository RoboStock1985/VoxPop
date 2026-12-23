# M1 input: the text port ledger (ChapterStream and Serially)

Gathered 2026-12-22 for M1 planning (workflow 1, `voxpop-m1-gather`). Read-only: nothing in
ChapterStream, LyreBird, `docs/SPEC.md`, `docs/PLAN.md` or the code was changed.

**Status of this file:** complete, 2026-12-22. Sections 0–8 are written; §5's probes were run the same day.

## 0. What was read

- **ChapterStream HEAD read: `7144803`** (2026-12-18 04:14 UTC, "Latest"). SPEC v1 draft 1 read
  ChapterStream at `a371cc2` (2026-12-07); the audits of 2026-12-04 read the tree when HEAD was
  `7486420` (2026-12-02). 11 commits separate `a371cc2` from `7144803`.
- **Uncommitted changes** (`git status --short`, when read) in the files this ledger cites: only
  `backend/routers/stories.py` and `backend/services/epub_export.py`.
- **Re-pinned to `1f8bd78`** ("Big Updates", 2026-12-22 15:41:56 UTC), which committed those
  changes: **line numbers below are at `1f8bd78`.** `git diff 7144803 1f8bd78` moves the cited
  lines in three files only, with the cited code itself unchanged: in `routers/stories.py` the
  import preview route is line 1050 (1030 at `7144803`) and the pronunciation routes span
  4214–4244 (4118–4148 at `7144803`); in `services/epub_export.py` `build_epub` is line 211 (189
  at `7144803`); in `services/publication.py` `register_audio` is line 2546 (2534 at `7144803`).
  `services/author_voice_sources.py` changed too, but no line of it is cited. Every other cited
  file is identical at both commits. (The working tree read on 2026-12-22 had the pronunciation
  routes at 4202–4232, which matches no commit; those citations are corrected below.)
- **Where Serially's code lives.** Serially is not a separate repository. ChapterStream's
  `CLAUDE.md:173-189` says ChapterStream (books) and Serially (shows, podcasts, video, games) are
  "one repository, one frontend codebase and one backend". `NEXT_PUBLIC_PRODUCT` picks the
  product at build time (ports 3000 and 3001), and both use the backend on port 8000, which runs
  in the conda environment named `Serially` (`start-chapterstream.bat:28`,
  `start-serially.bat:28`). No Serially folder exists under `c:\repos`. Serially's text code is
  therefore the show and podcast side of the same backend: `podcast_narrator.py`,
  `scene_directions.py`, `sof_pronunciation.py`, `episode_generic.py`,
  `episode_custom_script.py` and `multi_voice_narration.py`. Shows take pasted or generated
  scripts, not uploaded files (`episode_custom_script.py:1-40`). Serially's only file reader is
  Story Lens's PDF reader, a copy of the book importer's (T3).
- **Sources:** `docs/research/2026-12-04-chapterstream-narration-nq-audit.md` (the narration
  audit, §2 and §6), `docs/research/2026-12-04-chapterstream-soundbooth-post-audit.md` (§4 and
  §6), `docs/research/2026-12-04-production-spec.md` (it has no port table; its text rules are
  §7's front matter and headers and §10's "keep a pronunciation lexicon for each book", both
  already in PLAN §9.1–9.2), `docs/research/2026-12-08-plan-review.md` (lines 1191 and 1199),
  PLAN §16 (lines 1874–1916), PLAN §9.1–9.4 (lines 714–808), PLAN §15 M1 and M2 (lines
  1641–1713), PLAN §18 (lines 1937–1956), the frozen SPEC copy
  `docs/build/m1-planning/spec-v1-draft1.md` (§0, §2.5, §6.14, §12.4.2, §12.4.3, §17.7, §19), the
  M0 code it names, and the code in `c:\repos\ChapterStream`.
- **Probes.** ChapterStream's pure text functions were run on probe inputs to check what they
  do now. The functions were lifted from the source files with Python's `ast` into a scratch
  namespace, so no ChapterStream module was imported and nothing touched its database or feature
  flags. `book_import/parse.py`, `scene_directions.py` and `text_repair.py` import only the
  standard library and were loaded by file path. All runs used `python -B -I`, so nothing was
  written into ChapterStream. `preprocess_text` ran with `keep_em_dashes=False` (the flag's
  seeded value) and `emphasis_style="caps"` (the chapter path). VoxPop's own NQ normaliser
  (`textnorm.py`) was loaded the same way, by file path, to check which spoken forms NQ can
  already match. The results are in §5; the scripts were scratch files, not kept.

## 1. Headlines

1. **One text path for chapters in ChapterStream.** `derive_chunk_texts`
   (`chapter_narration.py:224-254`) strips markup, expands acronyms, runs one LLM pass, runs
   `preprocess_text` with italics as capitals, and cuts 4,500-character chunks. At narration the
   dictionary regex runs, then `preprocess_text` again (`podcast_narrator.py:812`), then
   `split_for_synthesis` cuts 350-character pieces. VoxPop replaces the chunk level with blocks
   and segments (SPEC §12.4.2–§12.4.3), so the port takes rules and lessons, not this flow.
2. **Import.** ChapterStream lists seven formats (`document_text.py:27`), but only PDF, TXT, MD
   and ODT can be read where its backend runs. `python-docx` and `striprtf` are in neither
   requirements file and cannot be imported in the `Serially` environment (checked with
   `importlib.util.find_spec`), so DOCX, DOC and RTF come back empty with a logged reason. A real
   `.doc` was never readable: python-docx cannot open binary Word. Every reader returns flat
   text, so headings, paragraph breaks and the position of DOCX tables are lost, and the ODT
   reader merges headings into the next paragraph (probe). **Verdict: rewrite the readers to
   return blocks; keep the format list, the zip-bomb guard and the "accepted equals readable"
   test.**
3. **EPUB.** Nothing in ChapterStream reads EPUB; `epub_export.py` only writes one. VoxPop's
   reader is new, built on the standard library. EbookLib is AGPLv3+.
4. **Chapter detection.** `book_import/parse.py` is the best text code to port: deterministic,
   reasoned and tested on real books. But its acceptance threshold does not do what its comment
   says (`parse.py:664-677`): A Christmas Carol and The Return of Sherlock Holmes import as one
   chapter. In a probe of 14 local Gutenberg books (§5.3), 5 split correctly and 1 more found the
   right chapters but lost its three Books; 2 came back as one chapter; 4 had wrong chapters or
   wrong titles; 2 are not novels. It also deletes the contents page from the text, which VoxPop
   must keep as a skipped block.
5. **Normalisation.** `preprocess_text` and its helpers hold most of PLAN §9.2's rules, with
   defects in the live path: Roman numerals are spelt out ("Henry V.I.I.I."); the semicolon,
   `--- text` and doubled-terminator rules exist only in `_preprocess_for_tts`, which is
   imported but never called; currency and per cent are untouched ("£five", "fifty%"); slashes
   and ranges are mangled ("12/06/1990" → "twelve - six - nineteen ninety", "10-20" → "ten
   twenty"); dash-led dialogue gains leading commas; phone numbers become hundreds. **Verdict:
   rewrite as one ordered, versioned rule list. Keep ChapterStream's date and time rules and its
   lessons, and use the probe cases as the first golden tests.**
6. **Lexicon.** The deterministic regex (`podcast_narrator.py:431-456`) is the right idea, and
   keys with punctuation do match flexibly. But it is order-dependent, it chains substitutions,
   it overmatches ("StIves" for "St. Ives"), and it eats the space after a key that ends in
   punctuation ("C++"). In the chapter path it runs on text the normaliser has already changed,
   so a key written as in the book ("Dr. Who", "3 Ravens") never matches. **Verdict: adapt to
   one pass, longest key first, on the manuscript text before normalisation, with the
   respelling protected from later rules.**
7. **Revisions and staleness.** ChapterStream has only chapter-level staleness (a trigger in
   migration 275). It never re-derives chunks after a text edit unless "Rebuild" discards every
   take (`chapter_narration.py:331-342`). Nothing to port but lessons: SPEC §12.4.2–§12.4.3 and
   M0's compare-and-set (`engine/voxpop_engine/states.py:230-293`) already carry the design. M1b
   adds a block diff, re-segmentation of changed blocks only, and the stale count.
8. **Segmentation.** In chapters ChapterStream lets paragraphs and two speakers share a piece,
   never splits an over-long sentence (a 389-character sentence ships whole against a cap of
   350), breaks sentences after "Dr." and "U.S.", and treats a curly apostrophe as an open quote,
   gluing sentences together. TrashFire's `sentences.ts`, in the same repository, has better
   abbreviation, initials and clause rules. **Verdict: rewrite in Python from TrashFire's
   boundary rules, ChapterStream's quote balance (with the apostrophe fixed) and PLAN §9.4's
   packing, and measure length on the spoken text.**
9. **Search.** ChapterStream has no manuscript search. M0 already ported LyreBird's `fts_query`
   and a segment search (`engine/voxpop_engine/dbcheck.py:40-74`). Ctrl+K over takes, voices
   and projects is new.
10. **Serially's text code** is script-format code for M7 (speaker labels, `[SCENE:]`, `<key>`
    segments, `---` dividers). `strip_scene_directions` must not run on books: it silently
    deletes short bracketed text such as "[sic]" (probe), and ChapterStream runs it on every
    chapter.
11. **Changed since 2026-12-08** (the SPEC's read): `document_text.py` gained a zip-bomb guard
    (`fe38a2b`, 2026-12-17); `tts_script_prep.py` now records LLM usage per call (`fe38a2b`),
    so it is 256 lines, not 280; `text_repair.py` is new (`fcca98d`, 2026-12-17) and suits PDF
    and TXT import; `book_import/__init__.py` made the whole-book commercial read opt-in
    (`385f873`, 2026-12-09). `parse.py`, `tts_service.py`, `podcast_narrator.py`,
    `chapter_narration.py`, `soundbooth_engine.py` and `scene_directions.py` have not changed
    since before the audits.

## 2. The ledger

Paths are relative to `c:\repos\ChapterStream`; `services/` means `backend/services/` and
`routers/` means `backend/routers/`. "M" is the slice. Module names marked *(proposed)* are
suggestions for the spec writer; SPEC §1.1.2 asks for lowercase `snake_case` modules in
`voxpop_engine`, one concern each. Everything here runs in the torch-free `control` environment (SPEC §0 rule
10).

### 2.1 Manuscript import

| # | Feature | Source file:line (current) | What it does | Verdict and why | Dependencies and licences | VoxPop target | Tests and fixtures |
|---|---|---|---|---|---|---|---|
| T1 | Format list and dispatch | `services/document_text.py:27, 89-117, 120-122`; `routers/stories.py:1050-1077` | Maps the extension to a reader; refuses other extensions; 60 MB upload cap; a check that every accepted format has a reader | **Adapt.** Keep the list, dispatch, cap and check. Replace "never raises, returns an empty string" with a refusal that gives the reason (SPEC §0 rule 3). Sniff content as well as the extension (a `.doc` that is a zip is DOCX) | standard library | `manuscript_read.py` *(proposed)*; M1b | Port `test_the_accepted_formats_match_the_reader_that_opens_them` (`backend/tests/test_book_import.py:366-370`); add a test that every accepted format has a reader and a fixture |
| T2 | Zip-bomb guard | `services/document_text.py:30-40` (new in `fe38a2b`) | Refuses a DOCX or ODT that unpacks to more than 250 MB | **Port as is**, and use it for EPUB too. Also cap the number of entries, read members in memory only, and never extract to disk | standard library (`zipfile`) | same; M1b | A fixture made in the test: a few KB that declares more than 250 MB |
| T3 | PDF | `services/document_text.py:43-46`; Serially's Story Lens has a copy of the same reader (`services/m9_pdf_analysis.py:31-43`, behind `routers/story_lens.py:36`) | `pypdf` `extract_text` per page; pages joined by a blank line | **Adapt.** Lines keep their hard breaks, running headers and footers stay, and paragraphs are lost. Strip running page numbers (`parse.py:247-266`) and repeated headers, and report each removal. Paragraph detection in PDFs is new work (line length, indentation, end punctuation); `text_repair` (T9) helps with mojibake and words split over a line, not paragraphs. Refuse a PDF with no text layer ("scanned: no text to read"); no OCR in M1 | `pypdf`: BSD-3-Clause, pure Python. ChapterStream pins 7.4.1 (`backend/requirements.txt:16`) but its environment has 4.3.1. Not yet in `control` | same; M1b | A minimal PDF written as bytes in the test (two pages, page numbers, a hyphenated line end), plus one real PDF from the owner (Q2) |
| T4 | DOCX | `services/document_text.py:49-64` | python-docx paragraphs, then the text of every table appended after them, all joined by single newlines | **Rewrite on python-docx.** Walk the body in document order, paragraphs and tables together; ChapterStream moves every table to after the last chapter. Map paragraph styles (Title, Heading 1–n) to heading blocks: structure beats heuristics for chapter detection. One paragraph becomes one block, so paragraph breaks survive (single newlines hide them from ChapterStream's splitter). Core properties prefill the title and author. Record that footnotes, comments, text boxes and tracked changes are not read (footnotes are M2, PLAN §9.1). In ChapterStream today every DOCX import fails, because python-docx is not installed | `python-docx`: MIT; it requires `lxml` (BSD-3-Clause, compiled wheels) and `typing_extensions` (PSF-2.0). Neither python-docx nor lxml is in `control` (`setup/envs/control/requirements.in`); `typing-extensions` 4.16.0 already is, through FastAPI and pydantic (`requirements.lock.txt:642`) | same; M1b | A DOCX built in the test with python-docx: a Title, Heading 1 chapters, a table mid-text, italics, a page break and curly quotes. One real manuscript from the owner (Q2) |
| T5 | DOC (Word 97–2003) | `services/document_text.py:92-95` | Attempted with python-docx, which cannot open binary Word | **Skip the pretence.** Accept a `.doc` only when it is really a DOCX (zip signature); otherwise refuse with "save it as .docx and import that". See Q1 | — | same; M1b | A binary-Word fixture (an OLE2 header is enough) that must be refused with the reason |
| T6 | RTF | `services/document_text.py:67-69` | `striprtf.rtf_to_text` on the bytes decoded as UTF-8 | **Adapt.** striprtf honours `\ansicpg` and font charsets itself (`striprtf.py:203, 296-297` in 0.0.33), so decoding the 7-bit file first is harmless. Turn `\par` breaks into blocks. Not installed in ChapterStream's environment either | `striprtf`: BSD-3-Clause, pure Python (0.0.33 is in the base Anaconda environment here). Not yet in `control` | same; M1b | RTF written as text in the test: `\par`, `\'92`, `\u8217?`, a heading line |
| T7 | ODT | `services/document_text.py:72-82` | Regex over `content.xml`: `</text:p>` becomes a newline, then every tag is deleted | **Rewrite** with `xml.etree.ElementTree`. Probe (§5.4): a heading runs into the next paragraph ("Chapter OneTom"); entities stay escaped ("&amp;", "&quot;"); `<text:s/>`, `<text:tab/>` and `<text:line-break/>` vanish ("Twiceoverand"). Map `text:h` to heading blocks (with its outline level) and `text:p` to paragraphs | standard library. Expat 2.4.1 or later resists entity expansion; a T0 test can assert `pyexpat.EXPAT_VERSION` in `control` (not checked here). `defusedxml` (PSF) is optional | same; M1b | An ODT built in the test, as the probe does: heading, entities, spaces, tab, line break |
| T8 | TXT and MD | `services/document_text.py:85-86, 97-98` | Decoded as UTF-8 with `errors="replace"`; Markdown read as plain text | **Adapt.** Strip a BOM; try UTF-8, then UTF-16 with a BOM, else Windows-1252 with a warning. ChapterStream silently turns a Windows-1252 file's curly quotes into U+FFFD. For MD, read a small subset with the standard library: `#` headings become heading blocks, `***` or `---` lines become scene breaks, emphasis markers leave the spoken text, links become their text, images become skipped blocks | standard library | same; M1b | A Windows-1252 TXT, a UTF-8 TXT with a BOM, a mojibake TXT and an MD fixture |
| T9 | Text repair | `services/text_repair.py:56-181` (new in `fcca98d`, 2026-12-17); `backend/tests/test_text_repair.py` (220 lines) | Undoes UTF-8-read-as-Windows-1252 mojibake, removes invisible characters, joins lines broken mid-sentence, unhyphenates words split over a line | **Adapt** for TXT and PDF imports. It changes text, so the import preview lists what it repaired and `manuscript_revisions.parser_version` (SPEC §12.4.2) names the rules. Probe: it repaired the module's own reported case (a mojibake dash in "earliest memories…freezing"), and rejoined 14 hard-wrapped Frankenstein lines into 4, but it leaves a break before a capitalised word ("streets of / Petersburgh"). Inside a block VoxPop treats a single newline as a space anyway | standard library (`re`) | `text_repair.py` *(proposed)*; M1b | Port `test_text_repair.py` |
| T10 | Preview, confirm, create | `services/book_import/__init__.py:146-185`; `routers/stories.py:1050-1124`; `frontend/components/story/ImportBookSetup.tsx:130-141` (merge up), `239-267` (retitle, merge and drop buttons) | Reads and splits with no writes; the author retitles, merges a section into the one above, or drops it; then the rows are created and the LLM extraction runs | **Adapt the shape.** Keep "nothing is written until you confirm" and the per-style diagnostics ("Why did it split there?"). Change "drop" to "skip, with a reason" (the manuscript is sacred: SPEC §0 rule 5). Add "split here" at a paragraph: ChapterStream tells the author to "split it by hand" (`parse.py:682-684`) but its dialog cannot split. The file becomes an asset of kind `manuscript_file` and revision 1 (`reason='import'`). Skip `create()`'s Supabase writes and `run_import` with `extract.py` (LLM metadata) | — | `manuscript.py` *(proposed)*; `/api/v1/projects/{id}/manuscripts` (SPEC §6.14); M1b | Fake-mode e2e: import, then confirm with a merge, a split and a skip; revision 1 has the right blocks |

### 2.2 EPUB

| # | Feature | Source file:line (current) | What it does | Verdict and why | Dependencies and licences | VoxPop target | Tests and fixtures |
|---|---|---|---|---|---|---|---|
| T11 | EPUB reader | No reader in ChapterStream. `services/epub_export.py:1-37` (the layout rules) and `211+` (`build_epub`) write EPUB 3 with the standard library; its working-tree changes were committed in `1f8bd78` | — | **New.** `container.xml` → the OPF; the spine gives reading order (`linear="no"` items default to skip); `nav.xhtml` (EPUB 3) or `toc.ncx` (EPUB 2) gives chapter titles; `epub:type` marks front, body and back matter (toc, copyright-page, dedication, epigraph, footnote and so on), which M2's narrate/skip conventions use; XHTML block elements (`p`, `h1`–`h6`, `blockquote`, `li`) become blocks, and `<br>` a line break inside one. DRM: refuse, with that reason, when `META-INF/encryption.xml` lists anything but font obfuscation (the IDPF `http://www.idpf.org/2008/embedding` or Adobe `http://ns.adobe.com/pdf/enc#RC` algorithms), or when `META-INF/rights.xml` (Adobe) or `META-INF/sinf.xml` (Apple) is present. OPF metadata (title, creator, language, identifier) prefills the project in M1b and the title record in M2 (PLAN §9.1) | standard library (`zipfile`, `xml.etree.ElementTree`, `html.parser`). Avoid EbookLib: AGPLv3+ (PyPI, version 0.21) | `epub_read.py` *(proposed)*; M1b | EPUB 2 and EPUB 3 fixtures built in the test, using `epub_export.py`'s layout rules as a guide; a DRM-marked one; a zip bomb; a spine with `linear="no"`; one real EPUB from the owner (Q2) |

### 2.3 Chapter detection, front matter, and narrate or skip

| # | Feature | Source file:line (current) | What it does | Verdict and why | Dependencies and licences | VoxPop target | Tests and fixtures |
|---|---|---|---|---|---|---|---|
| T12 | Heading styles and scoring | `services/book_import/parse.py:120-226, 328-365, 489-547, 622-686` | Proposes a candidate set per heading style (labelled, section, part, bare number, bare word, titled), scores each on numbering, plausible length, regularity and coverage, and splits on the winner; refuses to guess below a threshold | **Adapt; the core ports nearly whole.** Fix the threshold: `parse.py:677` tests `score < 1.2`, but the comment above it (`664-676`) and `_score`'s ceiling (`543`) describe a share of each style's ceiling (2.0 for unnumbered styles). As written, named-chapter books score 0.999 and 1.058 and import as one chapter (probe §5.3). Use the file's own structure first where it has one (DOCX heading styles, EPUB nav and spine, MD headings) and this as the fallback for TXT, PDF, RTF and unstyled DOCX. Return block boundaries, not chapter strings | standard library (`re`, `unicodedata`) | `chapter_split.py` *(proposed)*; M1b | Port `test_book_import.py:54-278` and `426-555`, `test_book_import_gutenberg.py`, `test_book_import_signatures.py`, and the fixture `backend/tests/fixtures/the_time_machine.txt` (181 KB, public domain). Add A Christmas Carol and The Return of Sherlock Holmes as regression cases for the threshold |
| T13 | Cleaning before the split | `parse.py:229-319` (`_clean`, `_strip_page_numbers`, `_strip_contents`), `parse.py:550-619` (`strip_wrapper`) | NFC, line endings, invisible characters, running PDF page numbers, the contents page and the Project Gutenberg wrapper are removed from the text before splitting | **Adapt.** Page numbers and the Gutenberg wrapper are extraction debris: drop them, and report each. The contents page is part of the book: keep it as a skipped front-matter block (PLAN §9.1 skips contents by convention), never delete it | standard library | same; M1b | As T12, plus a test that the contents page survives as a skipped block |
| T14 | Empty sections and contents entries | `parse.py:372-486, 693-772` | Drops headings with nothing under them, tells a contents list from stray lines (a sign-off such as "R.W."), and adds prologue and epilogue sections | **Port as is**, with T13's change | — | same; M1b | As T12 |
| T15 | Title lifting | `parse.py:826-919` | Takes a chapter's title from the first line of its body when most chapters have one there | **Adapt.** Never lift a bracketed line: Pride and Prejudice came back with its chapters titled "[Illustration]" and its first heading "Chapter I.]" (probe). Titles matter more in VoxPop, because the heading is read aloud (PLAN §9.1) | — | same; M1b | A Pride and Prejudice excerpt with `[Illustration]` lines |
| T16 | Title and author | `parse.py:922-976`; `ImportBookSetup.tsx:191-207` | Reads `Title:`/`Author:` fields, then "by …" on the title page, then a cleaned file name | **Port as is** to prefill the project's title and author (M1b). M2's title record also reads DOCX core properties and the EPUB OPF (PLAN §9.1). When no chapter is found the file name wins ("46 a christmas carol in prose…", probe) | — | same; M1b, M2 | `test_book_import.py:261-278` |
| T17 | Front matter, and narrate or skip | `parse.py:63-71` (`_UNNUMBERED`, `_FRONT_MATTER_WORDS`), `parse.py:788` (front matter is the text before the first heading); `chapters.narrate`, `blocks.narrate` and their `skip_reason` (SPEC §12.4.2) | Front matter is one unparsed string; prologue, epilogue and preface become chapters; nothing detects back matter, which stays in the last chapter | **Adapt** for M1b: the front matter becomes a `front_matter` chapter, and every chapter and block gets a narrate or skip switch with a reason (see Q5 for the default). The conventions (read the dedication, skip the copyright page, back matter, footnotes, the "abridged" warning) are M2 (PLAN §15 M2, lines 1698–1699) | — | `manuscript.py` *(proposed)*; M1b switches, M2 conventions | A fixture with a dedication, an epigraph, a copyright page, a contents page, "About the author" and "Also by" |
| T18 | Scene breaks | `parse.py:91-93` (`_SCENE_BREAK`); `services/tts_service.py:911` (live) and `1892-1901` (dead) | A line of three or more of `* # ~ • · — – -` is a scene break and never a chapter boundary | **Port as is**, as block kind `scene_break` (SPEC §12.4.2): never spoken, a 2–3 s pause at assembly (PLAN §9.8) | — | `chapter_split.py`; M1b | `test_a_scene_break_is_not_a_chapter_break` (`test_book_import.py:100`) |

### 2.4 Spoken-form normalisation (the performance layer)

ChapterStream's order for a chapter: `strip_scene_directions` (`chapter_narration.py:240`) →
`_expand_acronyms` (`tts_script_prep.py:207`) → the LLM pass (`tts_script_prep.py:210-233`) →
emphasis markers stripped (`tts_script_prep.py:239-240`) → `preprocess_text` with italics as
capitals (`chapter_narration.py:253`) → `chunk_text(4500)`, stored. At narration:
`_pron_applied` (`chapter_narration.py:389-416`) → `strip_scene_directions` again
(`podcast_narrator.py:786`) → `preprocess_text` again (`podcast_narrator.py:812`) →
`split_for_synthesis` (350) → the email rewrite at the HTTP call (`soundbooth_engine.py:180`).
Inside `preprocess_text` (`tts_service.py:814-954`) the order is: dates, clock times, emphasis,
markdown, quotes, abbreviations, interrupted speech, em dashes, ellipses, slashes, hyphens,
blank lines, then numbers last.

| # | Feature | Source file:line (current) | What it does | Verdict and why | Dependencies and licences | VoxPop target | Tests and fixtures |
|---|---|---|---|---|---|---|---|
| N1 | Rule order and versioning | as above | — | **Rewrite** as one ordered rule list whose version is stored with every spoken text (`segment_texts.normaliser_version`, SPEC §12.4.3). ChapterStream's order causes defects: hyphens become spaces and `/` becomes " - " before numbers are read, so ranges and dates break; the dictionary runs after normalisation, so book-spelled keys miss; acronyms run before any Roman-numeral rule; the email rewrite runs after NQ's expected text was fixed. A suggested order: (1) structure is already in blocks; (2) lexicon, with protected spans (L1–L2); (3) Roman numerals; (4) dates; (5) clock times; (6) currency, per cent, units, phone numbers, ranges, fractions, decimals; (7) years and plain numbers; (8) abbreviations; (9) acronyms; (10) punctuation: quotes, dashes, semicolons, stray `---`, doubled terminators; (11) whitespace | standard library (`re`; `regex` is already in `control`) | `normaliser.py` *(proposed)*; M1b | §5.1's probe table as the first golden file, e.g. `engine/tests/fixtures/text/normaliser_cases.json` *(proposed)*, each case with ChapterStream's output for reference |
| N2 | Numbers and years | `services/tts_service.py:689-811` (`_int_to_words` 719-736, `_year_to_words` 739-752, `_NUMBER_RE` 760, `expand_numbers_for_speech` 777-811); also `537-561` (`_number_to_words`) and `653-686` (`expand_numbers_to_words`, podcast scripts only) | Cardinals and four-digit years to words; anything touching a letter, dot, colon, slash or hyphen is left alone; ordinals stay digits | **Adapt.** Keep years 1100–2999 read as years (Chatterbox clipped a bare "1968": `tts_service.py:689-706`), grouped numbers read as quantities, and the lookaround guards. Fix: the two expanders disagree ("one hundred and five" against "one hundred five"), and neither says "two thousand and three"; 1066 reads "one thousand sixty six"; 2010 reads "two thousand ten" (Q3); decades ("1960s", "'80s") are untouched; phone numbers become hundreds ("0800 123 456", "999"); "No. 10" stays "No. ten". `_year_to_words` is defined twice (501 and 739); the first, with capital stress for Kokoro, is dead. Ordinals stay digits only because ChapterStream's NQ cannot equate "twenty-first" with a heard "21st" (`tts_service.py:789-799`); VoxPop's `whisper-en-1` normaliser maps both to "21st" (§5.5), so the choice goes with M1a's NQ port (C4) | standard library. `num2words` (LGPL) is installed in the `Serially` environment but unused; not needed | `normaliser.py`; M1b | Probe rows 1–4, 15, 29–32 |
| N3 | Dates | `tts_service.py:564-650` (`normalise_spoken_dates`, `_DATE_DAY_FIRST`, `_DATE_MONTH_FIRST`, `_spoken_day`) | "6 May 1953" → "the 6th of May 1953"; "September twenty-two, 1827" → "September 22nd, 1827"; a day in words only when plainly a date ("one May morning" stays) | **Port nearly as is**: careful and idempotent. Add numeric dates by language: en-GB reads dd/mm/yyyy ("12/06/1990" → "the twelfth of June, nineteen ninety"; ChapterStream gives "twelve - six - nineteen ninety"). Day ordinals follow N2's decision | standard library | `normaliser.py`; M1b | Probe rows 5–8, 12 |
| N4 | Clock times | `tts_service.py:842-893` | 24-hour to 12-hour with AM or PM; "8:00 a.m." → "8 a.m."; ":00" dropped; dotted a.m. and p.m. kept dotted, bare ones kept bare | **Adapt.** Keep the "8:00 a.m." lesson and the paired-dots rule (`888-893`). Write "p.m." rather than bare "PM" or "pm", which an engine may read as a word. See Q4 for reading "13:30". NQ's normaliser does not equate "one thirty p.m." with a heard "1:30 pm" (§5.5), so a time rule needs a matching NQ rule | standard library | `normaliser.py`; M1b | Probe rows 9–10 |
| N5 | Currency, per cent, units, ranges, fractions, decimals, symbols | None in ChapterStream. Probe: "£5" → "£five", "£9.99" unchanged, "$20" → "$twenty", "50%" → "fifty%", "10-20" → "ten twenty", "1/2" → "one - two", "3.14" unchanged, "4 km" → "four km" | — | **New** (PLAN §9.2 names currency). £ and p, $, €; "per cent" (British); "three point one four"; ranges with "to"; common fractions; km, kg, mph, °C; "&" → "and". Every rule needs NQ to match its output against Whisper's digits and symbols (C4) | standard library | `normaliser.py`; M1b | Probe rows 3, 4, 11–14, 32 |
| N6 | Abbreviations | `tts_service.py:915-922` | Dr. Mr. Mrs. Ms. Prof. St. vs. expanded, dotted forms only | **Adapt.** Add the British dotless forms (Mr, Mrs, Dr, St) and e.g., i.e., etc., approx., and "No." before a digit. "St." is Saint before a name and Street after one (probe: "St. James St." → "Saint James Saint"). "Ms." is not "Miss" (British "Mizz") | standard library | `normaliser.py`; M1b | Probe rows 19–20, 33–34 |
| N7 | Acronyms | `services/tts_script_prep.py:17-70` (`_KNOWN_ACRONYMS`, `_ACRONYM_RE`, `_CAPS_RUN_RE`, `_expand_acronyms`), `195-207` | Unknown words of 2–4 capitals become "A.B.C."; known acronyms, dictionary keys, character names and runs of capitalised words are left alone | **Adapt.** Run after Roman numerals: probe "Henry VIII" → "Henry V.I.I.I." and "Elizabeth II." → "Elizabeth I.I.." (a doubled terminator). Protected names come from the project's roles and lexicon, not a characters table. The known list becomes seed lexicon entries with status `default_confirmed` (read as written), so it is editable. The dotted form must not end a sentence with "..", and NQ must match it: `whisper-en-1` gives "x y z" for "X.Y.Z." but "xyz" for a heard "XYZ" (§5.5, C4) | standard library | `normaliser.py`; M1b | Probe rows 16–18; the "CIAN" and "TOM JOYCE" cases (`tts_script_prep.py:44-57`) |
| N8 | Roman numerals | None for prose. `parse.py:58, 139-159` (`_number_from_roman`, `parse_number`) reads heading numbers only, with no check of canonical form: "IIII", "VX" and "IC" parse, "MCMLXXXIV" is refused for its length, "MIX" is 1009 and "CIVIL" 143 | — | **New, before acronyms** (PLAN §9.2; plan review line 1191). Heading context (chapter, part, book, volume, act, scene, letter, stave, canto, then a numeral) reads a cardinal: "Chapter Fourteen". A capitalised name then a numeral reads "the" and an ordinal: "Henry the Eighth". "World War I" reads "One". A lone "I" changes only in heading context. Check canonical form with a regex. Anything else is left as written and becomes a pronunciation-gate candidate (PLAN §9.2, M2). NQ needs leniency for "the Eighth" heard as "VIII" (`whisper-en-1` gives "the 8th" against "viii", §5.5); ChapterStream has a "the Second" ↔ "ii" variant (`narration_quality.py:621-632`) | standard library | `normaliser.py`; M1b | Probe rows 16–17, plus a table of regnal names, headings, wars, "page iv", and false positives ("I", "MIX", "DIM", "CIVIL") |
| N9 | Quotes, dashes, ellipses, slashes, hyphens | `tts_service.py:913-914, 924-942` | Single curly quotes become `'`; double curly quotes were meant to become `"`, but line 914's literals are three straight quotes, so it is a no-op (checked byte by byte); "—\"" becomes "...\"" for a straight quote only; an em dash becomes ", " (a flag can keep it); "…" becomes "..."; `/` becomes " - "; a hyphen between word characters becomes a space | **Adapt.** Really normalise “ and ” (the audit's finding stands). Handle interrupted speech before a curly quote too (probe: "Wait—”" → "Wait, ”"). Remove a line-opening dialogue dash instead of making it a comma: probe "— Hello, she said.⏎— Goodbye." → ", Hello, she said., Goodbye.", because `\s*` also swallows the newline. Read `/` as "or" or "and" by context, or a space, after dates and fractions have been read. Turn hyphens into spaces only between letters, after ranges and phone numbers | standard library | `normaliser.py`; M1b | Probe rows 21, 23–24; a dash-dialogue fixture |
| N10 | Semicolons, `---` markers, doubled terminators, capitals | `tts_service.py:1892-1901, 1912-1921, 1942-1964`, all in `_preprocess_for_tts` (1871-1966), which `podcast_narrator.py:24` imports and nothing calls | `;` → ". " and a capital; leading and mid-line runs of three or more dashes removed; a final full stop added unless the text already ends in . ! or ? (also inside a closing quote); multi-word capitals → Title Case | **Adapt into the live rule list** (PLAN §9.2, §18). Keep the closing-quote check (`1953-1964`). Add a rule that collapses the doubled terminators other rules create ("I.I..", "said.,"). Skip the capitals rule (written for Orpheus; capital runs are already protected from acronym expansion) unless the Lab's "as written" items show Chatterbox needs it. Skip the paragraph-to-dash rule (an Orpheus chat-template lesson; paragraphs are separate segments in VoxPop). The live path strips only a bare `---` line (`tts_service.py:911`) | standard library | `normaliser.py`; M1b | Probe rows 22, 25–26 |
| N11 | Markdown and emphasis | `tts_service.py:895-911`; `tts_script_prep.py:237-240`; `chapter_narration.py:250-253` | For chapters, italics become ALL CAPS; bold, headings and rules are stripped | **Adapt.** Strip emphasis markers from the spoken text; never turn them into capitals. `tts_script_prep.py:131-139` itself records that capitals are a hazard on Chatterbox. Keep the emphasis spans as a possible direction hint (PLAN §9.2 direction, later) | standard library | `normaliser.py`; M1b | Probe row 27 |
| N12 | Email addresses | `services/soundbooth_engine.py:25-44, 180` | "letters@serially.co.uk" → "letters at serially dot co dot uk", at the HTTP call | **Adapt.** Move it into the normaliser so the spoken text NQ checks is what was said; in ChapterStream NQ compares against the raw address. Whisper may write the address back in its written form, which `whisper-en-1` does not equate with the spoken one (§5.5), so NQ needs a matching rule. Add web addresses | standard library | `normaliser.py`; M1b | Probe row 28 |
| N13 | Script markup stripping | `services/scene_directions.py:39-117` | Removes `[SCENE: …]`, `[BEAT: …]`, short bracketed stage directions and the dash after them | **Skip for books in M1.** `_STAGE_RE` (`:70`) removes any short bracketed text, such as "[sic]" (probe), with no record, and ChapterStream runs it on every chapter (`chapter_narration.py:240`). In a book, bracketed text is a candidate adaptation (PLAN §9.2, M2), never a silent removal. M7 ports it for scripts, showing what it removed | standard library | M7 | Probe row 35 |
| N14 | LLM pass: heteronyms, years, place names | `tts_script_prep.py:82-149, 161-256`; `tts_service.py:328-432` (`_HETERONYM_RULES`, `HETERONYM_PHONETIC_SPELLINGS`, `fix_heteronyms`) | One Haiku call per 18,000 characters: heteronyms respelled, spelled-out years turned into digits, ten place names respelled | **M2** ("Script prep with Claude or GPT", PLAN §15 M2, lines 1709–1713). Rewrite through VoxPop's paid-call layer (SPEC §5.5.7), writing suggestions to the performance layer only. Drop the years-to-digits rule: `expand_numbers_for_speech` turns the digits back into words, so the round trip only adds risk. The ten place names (Thames to Marylebone, `tts_script_prep.py:114-124`) become seed entries of the global lexicon in M1b (L4). Until M2, the pronunciation gate's fixed heteronym list stands in (plan review line 1199) | the Anthropic SDK, through M2's paid-call layer; not in `control` | M2 (place-name seeds: M1b) | Record and replay fixtures (SPEC §5.5.8) |
| N15 | Dramatic pauses and short-sentence merging | `tts_service.py:437-496` (`insert_dramatic_pauses`), `1990-2138` (`expand_short_sentences`) | An LLM inserts paragraph breaks and dashes; a flag merges short sentences | **Skip.** Both change the author's rhythm. In VoxPop a pause is an edit of kind `pause` (SPEC §12.4.3) or one of PLAN §9.8's pause classes | — | — | — |

### 2.5 Lexicon (the pronunciation dictionary)

| # | Feature | Source file:line (current) | What it does | Verdict and why | Dependencies and licences | VoxPop target | Tests and fixtures |
|---|---|---|---|---|---|---|---|
| L1 | Matching and replacing | `services/podcast_narrator.py:431-456` (`_pron_dict_pattern`, `_apply_pron_dict`), `459-467` (`_count_pron_substitutions`) | Whole-word and case-insensitive; any punctuation character in a key matches itself, whitespace or nothing; one `re.sub` per key, in dictionary order | **Adapt** (PLAN §9.2 and §18 require punctuation-tolerant keys). Fix what the probes show (§5.2): replace in one combined pass so a respelling is never re-matched ("Ana" → "Ahna" → "Aah-nuh"); try the longest key first ("York" pre-empted "New York"); let a punctuation run match punctuation or whitespace but not nothing between two letters ("StIves" matched "St. Ives"); never let a key that ends in punctuation swallow the following space ("I like C++ a lot" → "see plus plusa lot"); honour `case_sensitive` (SPEC §12.4.3). Record each applied entry and its span, for NQ's leniency (PLAN §10, line 1128) and for staleness (R2) | standard library (`re` or `regex`) | `lexicon.py` *(proposed)*; M1b | Probe rows L-a to L-f; `backend/scripts/test_pron_dict_pipeline.py`'s idea (a key survives the real pipeline) as a T0 test |
| L2 | Where the lexicon applies | `services/chapter_narration.py:389-416` (`_pron_applied`); `tts_script_prep.py:185-193, 241-253` | Applied at narration to the stored chunk text, so an entry added later still reaches new narration without rebuilding chunks | **Adapt the principle** (the current lexicon always wins) but apply it to the manuscript text, first in the performance layer, so keys are written as in the book. In ChapterStream the stored text already reads "Doctor Who" and "three Ravens", so keys "Dr. Who" and "3 Ravens" never match (probe L-d). Protect the respelling from later rules (ChapterStream's "my-NEWT" became "my NEWT", probe L-e). A lexicon change re-derives the spoken text and raises `text_rev` only where it changes (reason `lexicon`, SPEC §12.4.3). A per-engine override or IPA markup that differs from the expected words goes in `takes.engine_text` (SPEC §12.4.5: "exactly what was sent, when it differs from spoken_text") | — | `lexicon.py`, `normaliser.py`; M1b | Probe rows L-d, L-e; a test that adding an entry stales exactly the segments that contain the term |
| L3 | Storage and scope | `stories.pronunciation_dict` (one flat `{word: respelling}` per book); `routers/stories.py:4214-4244` | Read and replace the whole dictionary; "rebuild" is a no-op (`4225-4230`) | **Rewrite** onto `lexicon_entries` (SPEC §12.4.3): global or per book, a per-engine override, case flag, `say_as`, `ipa`, status, source and notes; routes under `/api/v1/lexicon` (SPEC §6.14). IPA is new: ChapterStream's Google client sends no custom pronunciations (`services/google_tts.py` has none) | — | `lexicon.py`, a route module; M1b (IPA for Google: M4) | M0's schema tests already cover the table; add route tests |
| L4 | Seed entries | `tts_script_prep.py:114-124` (ten place names); `podcast_narrator.py:426-428` (`_SOF_DEFAULT_PRON`, one invented word) | Built-in respellings | **Adapt:** seed the global lexicon with the place names (source `seed`, status `accepted`; SPEC §12.4.3 has no `seed` status) and PLAN's en-GB list (schedule, lieutenant, aluminium, "zed": plan review line 1191). Check each respelling by ear first: they were written for Kokoro-era engines. Drop the show-only word | — | a seed list in `lexicon.py`; M1b | A test that the seeds load once and are editable |
| L5 | Word preview | `routers/audio.py:542-570` | Speaks the respelling inside a carrier sentence in one fixed Chatterbox voice ("The Curator", `:552`), after lowercasing it and replacing hyphens with spaces | **Adapt:** keep the carrier sentence; render through the Booth path (M1a) in the voices that will speak the term (PLAN §9.2); do not alter the respelling; also offer the term's own sentence from the book | — | lexicon route and the Booth; M1b | Fake-mode e2e: a preview queues a Booth-priority render with the carrier text |
| L6 | Respelling rule for suggestions | `services/sof_pronunciation.py:1-225` (ordinary-English respellings, no hyphens or capitals); `services/book_pronunciation.py:1-134` (hyphen and CAPS notation, then lowercased; no caller) | LLM prompts that return `{word: respelling}` | **M2**, for the Claude or GPT scan that suggests entries (PLAN §9.2): reuse `sof_pronunciation`'s rule and examples. Skip `book_pronunciation`: dead, and its notation is the one `sof_pronunciation.py:9-20` found inconsistent | — | M2 | Record and replay fixtures |

### 2.6 Manuscript revisions and staleness

| # | Feature | Source file:line (current) | What it does | Verdict and why | Dependencies and licences | VoxPop target | Tests and fixtures |
|---|---|---|---|---|---|---|---|
| R1 | Chapter-level staleness | `supabase/migrations/275_publication_layer.sql:116-141`; `services/publication.py:275-281` (`text_hash`), `2546-2576` (`register_audio`) | A trigger marks a chapter's audio stale when the SHA-256 of its text no longer matches the hash stored at assembly | **Lesson only.** Its flaw: `register_audio` hashes the chapter's text at assembly time, not the text the takes were made from, so an edit between chunking and assembly passes as fresh. VoxPop already stores `spoken_sha256` per segment revision and per take (SPEC §12.4.3) and completes a take with a compare-and-set on attempt and `text_rev` (`engine/voxpop_engine/states.py:230-293`, M0), keeping a late take as stale | — | M0 schema and states (done) | M0's state tests |
| R2 | Text after a manuscript edit | `services/chapter_narration.py:224-254, 331-360` (`derive_chunk_texts`, `build_chunks`) | Chunks are derived once. A later edit to the chapter never reaches them; "Rebuild" (`force`) discards every take and every text edit | **Rewrite.** A manuscript edit or re-import is a new `manuscript_revisions` row (reason `edit` or `reimport`) with new `block_texts` for changed blocks only (SPEC §12.4.2). Changed blocks are re-segmented; a segment whose text is unchanged keeps its id and takes; a changed one gets the next `text_rev`; a vanished one gets `removed_at`; a new one is inserted. Before saving, the editor shows how many segments will go stale (PLAN §9.2). Block matching can use `difflib.SequenceMatcher` with `autojunk=False`, as ChapterStream's aligners do (`services/narration_anchors.py:245`) | standard library (`difflib`) | `manuscript.py` *(proposed)*; M1b | Edit one word: one segment stale. Split a paragraph: ids kept where text is equal. Re-import with a moved chapter: no takes lost. The stale count matches what happens |
| R3 | Line and piece edits | `chapter_narration.py:1051-1073` (`edit_chunk_text`), `1131-1208` (`edit_subchunk_text`; 700-character cap at `1161-1170`) | Editing a chunk discards all its pieces; editing a piece keeps its siblings' audio and splices the chunk text; both refused while that text is being narrated | **Adapt the lessons:** an edit touches only its own segment, and every edit says where it applies (PLAN §9.2; SPEC §12.4.3 `edits`). VoxPop does not refuse an edit during a render: the take of the old text is kept as stale (PLAN §9.5). An edit that takes a segment past the engine's safe length re-segments it rather than being refused at twice the cap | — | M1b (line edits), M1c (Review's E key) | Edit during a fake render: the old take is stored as stale |
| R4 | Prose version history | `services/versions.py:1-176` (changed in `a371cc2` and `fe38a2b`) | Keeps one ordinary snapshot per chapter plus protected transaction snapshots | **Skip.** VoxPop keeps every revision, append-only (`block_texts`, `segment_texts`) | — | — | — |

### 2.7 Segmentation

| # | Feature | Source file:line (current) | What it does | Verdict and why | Dependencies and licences | VoxPop target | Tests and fixtures |
|---|---|---|---|---|---|---|---|
| S1 | Sentence boundaries | `services/tts_service.py:957-1014` (`_split_sentences_quote_safe`, `_OPEN_QUOTES`/`_CLOSE_QUOTES`, `_quote_balance`, `_starts_with_quote`) | Splits after . ! ? (with an optional closing quote), then merges pieces until the quote marks balance; counts straight and curly quotes | **Adapt the quote balance, not the boundary rule.** It breaks after abbreviations and initials (probe S-d: "Dr." / "Who?", "U.S." / "troops arrived at 3 p.m." / "on Monday."). It counts the curly apostrophe ’ as a closing quote, so a contraction leaves a sentence "open" and glues the following sentences on (probe S-e: five sentences became one). In chapters this bites only when a paragraph is over the cap, and then the glued run can exceed it | standard library | `segmenter.py` *(proposed)*; M1b | Probe rows S-d, S-e |
| S2 | Abbreviations, initials and clause splits | `trashfire-web/src/lib/reader/sentences.ts:25-30` (abbreviations), `46-52` (`isAbbreviation`), `61-89` (`splitSentences`), `98-121` (`speechPieces` and its comment); last changed `38ff779` (2026-11-18) | A boundary needs terminal punctuation, any closers, a space, then a capital, digit or opening quote; listed abbreviations and single initials (not "I") never end a sentence; a long sentence is cut at the last ", ", "; " or ": " past 40% of the limit, else at a space | **Adapt: transliterate to Python.** A transliteration (probe §5.2) gets "Dr. Who?", "J. R. Hartley" and "3 p.m. on Monday" right, and cut the 389-character sentence at a comma into 330 and 58. Fix: it splits inside a quotation ("“Stop." / "Just stop.”"), so add S1's balance with the apostrophe fixed; "no" as an abbreviation swallows a real answer "No.", so treat "No." as an abbreviation only before a digit. It has no tests. Its header (`sentences.ts:7-8`) says a Python twin must mirror it; none exists (`narration_anchors.py:55-60, 256-259` only approximates) | — (owner's own code) | `segmenter.py`; M1b | New tests from the probes; a property test that joining a block's segments gives back the block text |
| S3 | Packing to the engine's limit | `tts_service.py:1017-1179` (`chunk_text`, `MIN_CHUNK_CHARS` 50); `services/soundbooth_engine.py:1324-1368` (`PIECE_MAX_CHARS` 350, `GOOGLE_PIECE_MAX_CHARS` 550, `split_for_synthesis`); `chapter_narration.py:221` (4,500-character chunks), `257-294` (`_piece_split`) | Greedy packing up to a cap. For chapters (`prose=True`) paragraphs may share a piece; for scripts a sentence that opens a quote starts a new piece; fragments under 50 characters and short tails after a dash are folded into a neighbour | **Rewrite to PLAN §9.4:** sentences packed within a paragraph; paragraph, scene and chapter boundaries always kept; a quote stays with its speech tag when they fit; an over-long sentence split at clause punctuation (S2). ChapterStream's chapter mode put two speakers' lines into one 243-character piece (probe S-b) and shipped a 389-character sentence whole against a cap of 350 (probe S-a). The 4,500 level exists only for Google's request limit and is dropped. Keep: one function defines pieces for both synthesis and indexing (`soundbooth_engine.py:1344-1352`); fold a short fragment only within its paragraph (the "Suction cups." lesson, `tts_service.py:2063-2078`); the quote-opening break stays a Lab-gated option per engine (PLAN §9.4) | standard library | `segmenter.py`; M1b | Probe rows S-a to S-c; golden segment boundaries for three chapters (Time Machine chapter I, a dialogue-heavy chapter, one with long sentences) |
| S4 | Limits per engine | `soundbooth_engine.py:1324, 1341`; `podcast_narrator.py:43` (550, from Orpheus), `930` (ElevenLabs 3,000), `939, 947, 960` (Azure and Kokoro 1,200); `chapter_narration.py:221` | Fixed caps per provider | **Adapt.** VoxPop reads each model's safe length from its capability facts: Chatterbox `safe_chars` 350 (`engine/voxpop_engine/registry.py:411-420`). GPU window 1 measured 500 as a provisional safe length; the limit stays 350 (`docs/research/2026-12-16-gpu-window-1.md:70`). Measure length on the spoken text, after the lexicon and normaliser: normalising lengthens text ("1968" → "nineteen sixty-eight"), and ChapterStream saw its dictionary push a chunk past Google's limit (`chapter_narration.py:215-220`). M0's Booth checks the limit on the typed text (`engine/voxpop_engine/scheduler.py:742-766`), which must change when the performance layer lands. Google is about 500 (PLAN §9.4; ChapterStream uses 550); other engines come from the safe-length probe (SPEC §17.7) | — | `segmenter.py`; M1b (Chatterbox), M4 (the rest) | A test that no segment's spoken text exceeds the model's `safe_chars`, except an unsplittable run, which is flagged |
| S5 | Script sections | `podcast_narrator.py:2173-2320` (`---` dividers; 2,500 maximum, 300 minimum) | Splits podcast scripts into sections | **M7** | — | M7 | — |

### 2.8 Search

| # | Feature | Source file:line (current) | What it does | Verdict and why | Dependencies and licences | VoxPop target | Tests and fixtures |
|---|---|---|---|---|---|---|---|
| F1 | Search over lines, takes, voices and projects (Ctrl+K) | None in ChapterStream: no full-text index on chapters and no command palette (searched the backend and `frontend/`). VoxPop M0: `engine/voxpop_engine/dbcheck.py:40-74` (`fts_query`, `search_segments`), ported from LyreBird `engine/lyrebird_engine/db.py:139-149` at `b9f631f`; tests `engine/tests/test_dbcheck.py:255-290` | Segment search over manuscript and spoken text, accents folded, hostile input made harmless | **Keep M0's.** M1b adds the Ctrl+K palette (PLAN §4.2): lines through `segments_fts` (SPEC §12.4.3), plus takes, voices and projects, which have no full-text index in schema v1. Those tables are small, so a name match may do; a new FTS table needs a migration (SPEC §12.9.3) | SQLite FTS5, already used by M0 | `search.py` *(proposed)* and a route; M1b | M0's tests; add one test per result kind and a removed-segment exclusion test |

### 2.9 Neighbouring code that is not M1 text work

So the spec writer can leave these out of M1:

- `services/dialogue_attribution.py` (405 lines) and `backend/tests/test_dialogue_attribution.py` (291 lines): casting, M6 (PLAN §9.3). Unchanged since 2026-10-20.
- `services/multi_voice_narration.py`: speaker labels for scripts, M6 and M7.
- `services/tts_service.py:1182-1291` (`[START voice …] … [END]` tags; stripped since Orpheus retired, `podcast_narrator.py:900-908`), `episode_generic._parse_segments` (`<key>…</key>`) and `episode_custom_script.py`: the script format, M7.
- `services/epub_export.py`: an EPUB 3 writer, a possible base for M2's EPUB 3 Media Overlays package (changed in `1f8bd78`).
- `services/soundbooth_script.py` (the guided recording script): the M1a voice flow, not text import.
- `services/tts_multispeaker.py`, `tts_script_cleaner.py`, `tts_voice_notes.py`, the three guards, `language_variant.py` (a writer-prompt dialect note), `manuscript_checks.py`, `book_import/extract.py` and `run_import`: skip.

## 3. The audits' verdict rows for these features, checked against `7144803`

Rows from the narration audit's §6 (`2026-12-04-chapterstream-narration-nq-audit.md:345-375`)
and the Soundbooth audit's §6 (`2026-12-04-chapterstream-soundbooth-post-audit.md:378-415`)
that touch text. PLAN §16 (lines 1898–1901) asks SPEC to map every such row to a VoxPop section
and milestone, or drop it with a reason; the last column is this ledger's proposal.

| Module (audit LOC) | Audit verdict (2026-12-04) | What changed by `7144803` | Corrected verdict for the text parts |
|---|---|---|---|
| `tts_service.py` (2,661) | Adapt, take about 900 lines: `chunk_text`, `preprocess_text`, number and date handling, filters, loudnorm, cancel registry | Nothing: last changed `b05cada` (2026-11-17); still 2,661 lines | Normaliser and segmenter: **rewrite** from its rules and lessons (N1–N12, S1, S3); `normalise_spoken_dates` and the clock-time rule port nearly as is (N3, N4). Facts the audit missed: `_year_to_words` is defined twice (`501`, `739`); `_quote_balance` counts the curly apostrophe as a quote (S1); the two number expanders disagree about "and" (N2) |
| `podcast_narrator.py` (2,851), narration audit | Adapt, about 700 of lines 1–980, including the dictionary regex | Nothing since `46f07dc` (2026-09-29) | Dictionary regex: **adapt** with five fixes (L1). `_preprocess_for_tts` is still imported at `:24` and never called |
| `podcast_narrator.py` (2,851), Soundbooth audit | Mostly skip; copy `_concat_mp3_bytes`, chunking and the pronunciation regex | Same | Pronunciation regex: **adapt**, not copy (L1). Script chunking: M7 (S5) |
| `chapter_narration.py` (1,603) | Adapt: chunk and piece state machine, manual takes, assembly, anchor rebuild | Nothing since `6843a7f` (2026-10-01) | Text parts: **rewrite**; blocks and segments replace the chunk JSON (R2, R3, S3). The lessons stand: one derivation per chapter at a time (`:344-356`), never silently overwrite edited text (`:334-338`) |
| `tts_script_prep.py` (280) | Adapt: keep acronym expansion and the deterministic dictionary; make the LLM pass optional | Now 256 lines: `fe38a2b` (2026-12-17) records LLM usage per call instead of one sum at the end. Logic unchanged; `prepare_tts_script` is now `:161-256` (the audit said `:162-280`) | Acronyms: **adapt**, after Roman numerals (N7, N8). Dictionary: moves into `lexicon.py` (L1, L2). LLM pass: **M2**, suggestions only, without the years-to-digits rule; its place names become lexicon seeds in M1b (N14, L4) |
| `document_text.py` (128), `book_import/parse.py` (976) | Copy: deterministic import and splitting | `document_text.py` is 142 lines: `fe38a2b` added `_open_zip` (250 MB unpacked cap). `ACCEPTED` moved from `:26` to `:27`. `parse.py` unchanged since `6d5ccd8` (2026-10-24) | `document_text.py`: **rewrite the readers** (T1–T8): DOCX and RTF cannot run in ChapterStream's environment, `.doc` never could, ODT is broken, and flat text loses structure. Keep the list, the guard and the check. `parse.py`: **adapt** (T12–T17): the threshold bug, keep the contents page, return block boundaries, never lift a bracketed title |
| `book_import/__init__.py` (949), `extract.py` (395) | Skip: story creation and LLM metadata | `__init__.py` is 963 lines: `385f873` (2026-12-09) made the whole-book commercial read opt-in | Still **skip**, except the shape of `preview()` (`:146-185`; T10) |
| `scene_directions.py` (117) | Narration audit: copy, only if scripts use `[SCENE:]`. Soundbooth audit: copy, pure | Nothing since `4a81dca` (2026-09-02) | **Skip for books** (it deletes "[sic]"); **M7** for scripts, showing what it removed (N13) |
| `sof_pronunciation.py` (225) | Optional: keep its ordinary-English respelling rule | Nothing | **M2**: the scan prompt's rule (L6) |
| `book_pronunciation.py` (134) with `voice_sampling.py`, `author_voice_sources.py` | Skip: dead or unrelated | Nothing in `book_pronunciation.py`; still no caller. The no-op rebuild route is now `routers/stories.py:4225-4230` (the audit said `:3869-3874`; `:4129-4134` at `7144803`). `author_voice_sources.py` changed three times (`385f873`, `fcca98d`, `fe38a2b`) and now calls `text_repair`, but is still prose-style research | **Skip** |
| `tts_script_cleaner.py`, `tts_voice_notes.py`, the three guards | Skip (keep the guards as docs) | Nothing | **Skip** |
| `chunk_store.py`, `feature_flags.py`, `job_store.py` | Rewrite with a local transaction, config and queue | Nothing | Done by M0's schema, settings and queue; nothing to port |
| `dialogue_attribution.py` (405, with a 291-line test) | Copy | Nothing since 2026-10-20 | **M6**, verdict unchanged |
| `multi_voice_narration.py` (294) | Adapt (narration audit); copy (Soundbooth audit) | Nothing | **M6 and M7** |
| `tts_multispeaker.py` (314) | Rewrite | Nothing | **Skip**: PLAN §9.3 builds on the podcast path |
| TrashFire `useReadAloud.ts`, `sentences.ts`, `narrationSync.ts` (352, 121, 146) | Copy if read-along is wanted | `sentences.ts` last changed `38ff779` (2026-11-18) | `sentences.ts`: **adapt its rules** into the Python segmenter, M1b (S2). Read Aloud: dropped (PLAN §16, line 1903). `narrationSync.ts`: the chapter player's concern, not this ledger's |
| `backend/scripts/test_pron_dict_pipeline.py` (76) | Adapt | Nothing | Its point, that a key survives the real pipeline, becomes a T0 test of the performance layer (L1) |

Corrections to the narration audit's §2 and §7 prose, for the same features:

- **Semicolons, `---` markers and doubled terminators are not live rules.** The audit lists them
  among lessons with line numbers (`:1914-1921`, `:1886-1891`, `:1953-1961`), but all three sit
  in `_preprocess_for_tts`, which nothing calls. In the live path a semicolon passes through, a
  leading `--- ---` marker is read, and only a bare `---` line is removed (`tts_service.py:911`;
  probe rows 22, 25, 26). PLAN §18 (lines 1951–1953) carries them over as rules, which is right;
  they have to be built, not ported as working code.
- **Line numbers that moved:** `document_text.py:26` → `:27`; `routers/audio.py:549-570` (word
  preview) → `:542-570`; `routers/stories.py:3869-3874` → `:4225-4230`; `tts_script_prep.py:162-280`
  → `:161-256`. Everything else cited for these features still matches.
- **Import really reads fewer formats than it lists.** The audit's "docx, doc, pdf, txt, md,
  rtf, odt" is `ACCEPTED`; only PDF, TXT, MD and ODT work in ChapterStream's own environment
  (T4–T6).

## 4. Libraries and licences this brings

For the `control` lock (SPEC §14) and `THIRD_PARTY_NOTICES.md` (SPEC §2.5). Licences were read
from installed package metadata on this machine where present, and from PyPI otherwise.

| Library | Used for | Licence | Seen on this machine | In VoxPop |
|---|---|---|---|---|
| `pypdf` | PDF text (T3) | BSD-3-Clause; pure Python | 4.3.1 in the `Serially` environment and in base Anaconda. ChapterStream pins 7.4.1 (`backend/requirements.txt:16`), so its environment has drifted | add to `control` at a current pinned release |
| `python-docx` | DOCX (T4) | MIT | 1.2.0 in base Anaconda only; not in the `Serially` environment or ChapterStream's requirements | add to `control` |
| `lxml` | required by python-docx | BSD-3-Clause; compiled wheels | 5.3.0 in base Anaconda | comes with python-docx |
| `typing_extensions` | required by python-docx | PSF-2.0 | — | already in the `control` lock (4.16.0, `setup/envs/control/requirements.lock.txt:642`) |
| `striprtf` | RTF (T6) | BSD-3-Clause; pure Python | 0.0.33 in base Anaconda only | add to `control` |
| `defusedxml` | optional hardening of EPUB and ODT XML parsing | PSF | 0.7.1 in base Anaconda | optional; expat 2.4.1 or later already resists entity expansion, which a T0 test can assert through `pyexpat.EXPAT_VERSION` (the `control` interpreter's version was not checked here) |
| `EbookLib` | EPUB | AGPLv3+ (PyPI, version 0.21) | not installed | **avoid**; the standard library is enough (T11) |
| `num2words` | number words | LGPL | 0.5.14 in the `Serially` environment, unused by ChapterStream | not needed (N2) |
| standard library | `zipfile`, `xml.etree.ElementTree`, `html.parser`, `unicodedata`, `difflib`, `re`, `sqlite3` with FTS5 | PSF | — | already there; `regex` is already in the `control` lock |

## 5. Probe results: what ChapterStream's code does today

### 5.1 Normaliser

The chapter path without the LLM pass: `_expand_acronyms` then `preprocess_text` (italics as
capitals, em dashes as commas). Row 35 is `strip_scene_directions`; row 28's rewrite happens
later, at the HTTP call. ⏎ marks a newline.

| # | Input | ChapterStream's output | Problem |
|---|---|---|---|
| 1 | In 1968 she was 47. | In nineteen sixty eight she was forty seven. | none |
| 2 | It cost 3,400 pounds. | It cost three thousand four hundred pounds. | none |
| 3 | It cost £5 and £9.99, or $20. | It cost £five and £9.99, or $twenty. | currency not read |
| 4 | Prices rose 50% in 2003. | Prices rose fifty% in two thousand three. | per cent; no "and" |
| 5 | He was born on 6 May 1953. | He was born on the 6th of May nineteen fifty three. | none (ordinal kept as digits by design) |
| 6 | On six May 1953 it rained. | On the 6th of May nineteen fifty three it rained. | none |
| 7 | September twenty-two, 1827. | September 22nd, eighteen twenty seven. | none |
| 8 | one May morning | one May morning | none |
| 9 | We met at 8:00 a.m. and left at 13:30. | We met at eight a.m. and left at one thirty PM. | bare "PM" |
| 10 | Meet at 3:15 pm. | Meet at three fifteen pm. | bare "pm" |
| 11 | He read pages 10-20 of chapter 3. | He read pages ten twenty of chapter three. | range lost |
| 12 | The date was 12/06/1990, and/or later. | The date was twelve - six - nineteen ninety, and - or later. | numeric date and slash |
| 13 | Mix 1/2 cup. | Mix one - two cup. | fraction |
| 14 | Pi is 3.14 and -5 is cold. | unchanged | decimal and negative left to the engine |
| 15 | the 21st of June, the 2nd time | The 21st of June, the 2nd time | ordinals stay digits (N2) |
| 16 | Henry VIII met Louis XIV and Elizabeth II. | Henry V.I.I.I. met Louis X.I.V. and Elizabeth I.I.. | Roman numerals spelt out; doubled terminator |
| 17 | Chapter IV begins. Part II. World War I. | Chapter I.V. begins. Part I.I.. World War I. | the same |
| 18 | The FBI and the NHS told TOM JOYCE about the XYZ plan. | The FBI and the NHS told TOM JOYCE about the X.Y.Z. plan. | none (as designed) |
| 19 | Dr. Smith met Mr. and Mrs. Jones at St. Paul's vs. Prof. Brown. | Doctor Smith met Mister and Missus Jones at Saint Paul's versus Professor Brown. | none |
| 20 | St. James St. is near Ms. Lee. | Saint James Saint is near Miss Lee. | "St." as Street; "Ms." |
| 21 | “Stop,” she said. ‘Fine.’ | “Stop,” she said. 'Fine.' | double curly quotes untouched |
| 22 | He paused; then he spoke. | unchanged | the semicolon rule is not live |
| 23 | Wait—” and Wait—" | Wait, ” and Wait..." | interrupted speech handled for straight quotes only |
| 24 | — Hello, she said.⏎— Goodbye. | , Hello, she said., Goodbye. | dash-led dialogue |
| 25 | The end of part one.⏎⏎---⏎⏎Part two. | The end of part one.⏎⏎Part two. | none (a bare `---` line is removed) |
| 26 | --- --- Teresa came in. | unchanged | a leading marker is read (the rule is dead code) |
| 27 | A \*very\* important \_point\_ and \*\*bold\*\*. | A VERY important POINT and BOLD. | italics become capitals |
| 28 | Email letters@serially.co.uk now. | unchanged here; "letters at serially dot co dot uk" at the HTTP call | NQ's expected text keeps the raw address |
| 29 | It was the year 2010 and 1900 and 2000 and 1066. | It was the year two thousand ten and nineteen hundred and two thousand and one thousand sixty six. | 1066; 2010 (Q3) |
| 30 | In the 1960s and the '80s. | unchanged | decades |
| 31 | Call 0800 123 456 or 999. | Call eight hundred one hundred twenty three four hundred fifty six or nine hundred ninety nine. | phone numbers |
| 32 | No. 10 Downing Street, 4 km away, 5 kg, 12 mph. | No. ten Downing Street, four km away, five kg, twelve mph. | "Number"; units |
| 33 | Mr Smith and Mrs Jones (no dots). | unchanged | dotless British forms left to the engine |
| 34 | e.g. this, i.e. that, etc. | unchanged | Latin abbreviations |
| 35 | A [sic] note and [Editor's note: none] here. | A note and [Editor's note: none] here. | "[sic]" deleted silently |

Number expanders compared: `_number_to_words` (used for podcast scripts and date words) gives
105 → "one hundred and five", 1234 → "one thousand two hundred and thirty-four", 2003 → "two
thousand three", 1066 → "one thousand sixty-six"; `_int_to_words` (the narration path) gives
"one hundred five", "one thousand two hundred thirty four", "two thousand three", "one
thousand sixty six". `parse_number` gives IIII → 4, VX → 5, IC → 99, MIX → 1009, DIM → 499,
CIVIL → 143, MCMLXXXIV → None.

### 5.2 Lexicon and segmentation

| # | Input | ChapterStream's output | Problem |
|---|---|---|---|
| L-a | "Ana met Bo." with Ana → Ahna, Ahna → Aah-nuh | Aah-nuh met Bo. | substitutions chain |
| L-b | "New York and York" with York → Yawk, then New York → Noo Yawk | New Yawk and Yawk | the shorter key wins when listed first |
| L-c | "St. Ives and St Ives and StIves" with St. Ives → Saint Eyes | all three replaced | "StIves" overmatched |
| L-d | Stored chapter text "Doctor Who met the three Ravens of Xoth." with keys "Dr. Who", "3 Ravens" | no change | keys written as in the book never match normalised text |
| L-e | "minute details" with minute → my-NEWT, then `preprocess_text` | my NEWT details | the respelling is altered |
| L-f | "I like C++ a lot" with C++ → see plus plus | I like see plus plusa lot | the space after the key is eaten |
| S-a | One 389-character sentence, cap 350, chapter mode | one piece of 389 characters | no clause split |
| S-b | Five short paragraphs, two speakers, chapter mode (`prose=True`) | one piece of 243 characters | paragraphs and speakers merged |
| S-c | The same, script mode (`prose=False`) | two pieces, 78 and 163 characters | paragraphs under 50 characters still merged |
| S-d | He said, “Stop. Just stop.” Then he left. Dr. Who? No. U.S. troops arrived at 3 p.m. on Monday. | [He said, “Stop. Just stop.”] [Then he left.] [Dr.] [Who?] [No.] [U.S.] [troops arrived at 3 p.m.] [on Monday.] | breaks after abbreviations |
| S-e | I don’t know. It was late. She left. We stayed. Nobody’s fault. The end. | [I don’t know. It was late. She left. We stayed. Nobody’s fault.] [The end.] | the curly apostrophe counts as a quote |
| S-d (TrashFire rules) | the same as S-d | [He said, “Stop.] [Just stop.”] [Then he left.] [Dr. Who?] [No. U.S. troops arrived at 3 p.m. on Monday.] | abbreviations right; splits inside the quote; swallows "No." |
| S-a (TrashFire `speechPieces`, 350) | the same as S-a | 330 and 58 characters, cut after a comma | clause split works |

The TrashFire rows ran on a Python transliteration of `sentences.ts`, not the TypeScript itself.

### 5.3 Chapter detection on real books

`parse.split` and `title_and_author` on 14 of the 176 public-domain texts in ChapterStream's
`gutenberg_books/` folder (fetched by `scripts/download_gutenberg.py`, wrapper already stripped;
the folder is git-ignored, 107 MB). The 14 took about 16 seconds together on this PC.

| Book | Style chosen | Chapters | Right? | Note |
|---|---|---|---|---|
| Alice's Adventures in Wonderland | labelled | 12 | yes | contents page recognised |
| Frankenstein | labelled | 28 | yes | Letters 1–4, then Chapters 1–24 |
| Moby Dick | labelled | 136 | yes | 135 and the Epilogue; warns that chapter 122 is almost empty (it is very short) |
| The Time Machine | bare word | 17 | yes | ChapterStream's committed fixture |
| Dracula | labelled | 27 | yes | — |
| A Tale of Two Cities | labelled | 45 | chapters yes | the three Books are lost; warns "not in order" because numbering restarts per Book |
| A Christmas Carol | none | 1 | no | `titled` scored 0.999 against a ceiling of 2.0 and was refused by the fixed 1.2 (T12) |
| The Return of Sherlock Holmes | none | 1 | no | `titled` 1.058, refused the same way |
| The Adventures of Sherlock Holmes | bare word | 5 | no | 12 stories; the last heading found is "thirty." |
| Pride and Prejudice | labelled | 61 | count yes, titles no | first heading "Chapter I.]"; titles "[Illustration]" (T15) |
| The Count of Monte Cristo | labelled | 118 | no | 117 chapters plus "postscript. She read:." kept as a chapter |
| The Adventures of Tom Sawyer | labelled | 37 | no | a contents entry ("CHAPTER XXXV. A New Order of Things…") became the first chapter |
| Complete Works of Shakespeare | none | 1 | n/a | not a novel |
| King James Bible | none | 1 | n/a | not a novel |

These texts are public domain, so excerpts can become VoxPop test fixtures. They must be
copied into `engine/tests/fixtures/`, never read from ChapterStream's folder at test time (SPEC
§0 rule 1).

### 5.4 ODT reader

A minimal ODT (a heading, then "Tom &amp; Jerry said &quot;hi&quot;." with a `<text:s/>`, a
`<text:tab/>` and a `<text:line-break/>`, then a second paragraph) came back as
`Chapter OneTom &amp; Jerry said &quot;hi&quot;.Twiceoverand out.⏎Second para.`

### 5.5 VoxPop's own NQ normaliser on spoken forms

`normalise` from `engine/voxpop_engine/textnorm.py` (`whisper-en-1`), loaded by file path with
`jiwer` stubbed out (it isn't used by `normalise`); nothing was written into VoxPop. The question
is whether a spoken form and what Whisper would write normalise to the same words.

| Spoken form | Normalised | Written form Whisper may give | Normalised | Same? |
|---|---|---|---|---|
| the twenty-first of June | the 21st of june | the 21st of June | the 21st of june | yes |
| one hundred and five | 105 | 105 | 105 | yes |
| two thousand and three | 2003 | 2003 | 2003 | yes |
| twenty ten | 2010 | 2010 | 2010 | yes |
| nineteen sixty-eight | 1968 | 1968 | 1968 | yes |
| the sixth of May | the 6th of may | the 6th of May | the 6th of may | yes |
| fifty per cent | 50% | 50% | 50% | yes |
| five pounds | £5 | £5 | £5 | yes |
| Doctor Smith / Mister Jones | doctor smith / mister jones | Dr. Smith / Mr Jones | doctor smith / mister jones | yes |
| Henry the Eighth | henry the 8th | Henry VIII | henry viii | **no** |
| X.Y.Z. | x y z | XYZ | xyz | **no** |
| letters at serially dot co dot uk | letters at serially dot co dot uk | letters@serially.co.uk | letters serially co uk | **no** |
| one thirty p.m. | 130 p m | 1:30 pm | one 30 pm | **no** |

## 6. Questions for the owner (each with the default used if unanswered)

- **Q1. Old Word files (.doc).** ChapterStream lists `.doc` but cannot read one. Refuse a real
  binary `.doc` with "save it as .docx", or convert it through LibreOffice (an external program,
  MPL-2.0)? *Default: refuse, unless the file is really a DOCX.* Why: PLAN §9.1 lists DOC, and
  no pure-Python reader handles it well.
- **Q2. Real files to test with.** Can you give one of your own manuscripts as DOCX, EPUB and PDF,
  kept as private fixtures (git-ignored if you prefer)? *Default: synthetic fixtures built in
  the tests, plus public-domain Gutenberg excerpts.* Why: the splitter's failures (§5.3) only
  showed up on real books.
- **Q3. Reading numbers in British English.** "Two thousand and three" and "one hundred and
  five" (with "and"), and 2010–2099 as "twenty ten"? *Default: "and" everywhere a British
  reader says it; 2000–2009 as "two thousand and three"; 2010 onwards as "twenty ten".* Why:
  ChapterStream's two expanders disagree, and neither matches British usage (N2).
- **Q4. 24-hour clock times.** Read "13:30" as "one thirty p.m." (ChapterStream) or "thirteen
  thirty"? *Default: ChapterStream's 12-hour reading, with "p.m." written dotted.* Why: N4.
- **Q5. Front matter before M2.** Import everything before chapter one as one front-matter
  chapter, set to skip ("check before narrating") until M2's conventions arrive? *Default: yes;
  you can switch it on.* Why: PLAN §9.1 reads the dedication and author's note but skips the
  title, contents and copyright pages, and M1b has no detector for which is which (T17).

## 7. Concerns for the spec and unit planning

- **C1. ChapterStream's own import is broken today** for DOCX, DOC and RTF (libraries not
  installed) and for named-chapter books (T12). VoxPop doesn't touch ChapterStream; this is for
  the owner's information.
- **C2. Untrusted files in the engine process.** All readers run in `control`. Guard zip bombs
  (T2), XML entity expansion (T7, T11), oversized files (ChapterStream caps uploads at 60 MB,
  `routers/stories.py:1069-1070`), and slow PDFs: run the import off the event loop, as
  ChapterStream does with `asyncio.to_thread` (`routers/stories.py:1072-1074`), on the CPU lane
  with a time limit. `lxml` adds compiled wheels to the `control` lock; the torch-free rule still
  holds.
- **C3. Normalising lengthens text.** The safe length applies to the spoken text, so the
  segmenter must pack on spoken length (S4). M0's Booth limit is checked on the typed text
  (`scheduler.py:742-766`) and should move to the spoken text when the performance layer lands.
- **C4. NQ must agree with the normaliser.** Every spoken form the normaliser writes has to
  match what Whisper writes once both pass through NQ's normaliser. Probe §5.5: M0's
  `whisper-en-1` (`engine/voxpop_engine/textnorm.py`) already equates ordinals in words and
  digits, "one hundred and five" and "105", "two thousand and three" and "2003", "twenty ten"
  and "2010", "fifty per cent" and "50%", "five pounds" and "£5", and "Dr."/"Mr" with "doctor"/
  "mister". It does not equate "Henry the Eighth" with "Henry VIII", "X.Y.Z." with "XYZ", a
  spoken email with the written address, or "one thirty p.m." with "1:30 pm". M1a ports
  ChapterStream's scorer, with its own number, title and Roman-numeral variants
  (`narration_quality.py:390-582, 621-632`). The NQ port's ledger owns the leniency; the
  normaliser's golden file should be run through NQ's normaliser as a cross-check.
- **C5. Chapter detection needs a split tool.** ChapterStream's confirm dialog can merge and drop
  but not split, while its own warning tells the author to split by hand. With 2 of 12 novels
  arriving as one chapter, M1b needs "split here" (T10).
- **C6. Revision diffs are new code.** Nothing in ChapterStream maps old segments onto new text;
  keeping segment ids across an edit (so circled takes survive) is the riskiest text unit in
  M1b and wants property tests (R2).
- **C7. Script markup is not book markup.** ChapterStream runs its script-markup stripper on
  chapters and its LLM pass can change wording; in VoxPop both would break "the manuscript is
  sacred" (SPEC §0 rule 5) unless what they change is recorded as performance-layer edits or
  suggestions (N13, N14).

## 8. What the M1 spec has to fix for these features

Points the ledger leaves open for the SPEC writer (workflow 3), each testable once written:

1. **Modules.** Whether the proposed modules (`manuscript_read`, `epub_read`, `chapter_split`,
   `text_repair`, `manuscript`, `normaliser`, `lexicon`, `segmenter`, `search`) stay separate,
   and their entries in SPEC §19.
2. **Blocks per format.** Which block kinds of SPEC §12.4.2 each reader emits (`heading`,
   `paragraph`, `scene_break`, `footnote`, `epigraph`, `quote`, `list_item`, `table`,
   `credits`, `other`), how a heading starts a chapter, and what `parser_version` covers.
3. **Import limits and refusals.** Size, unpacked size, entry count and time limits; the
   refusal wording for DRM, scanned PDFs, binary `.doc` and unreadable files.
4. **The normaliser.** Its rule order (N1), version string, golden-file format, the en-GB
   reading choices (Q3, Q4), and how lexicon and line-edit spans are protected from later rules.
5. **The segmenter.** PLAN §9.4's boundary rules as testable rules, including which
   `segments.boundary` value (SPEC §12.4.3) each boundary gets and how `pause_after_ms` is left
   for assembly.
6. **Revisions.** The diff that keeps segment ids when text is unchanged, what the stale count
   counts, and the re-import path (R2).
7. **Search.** Ctrl+K's result kinds and whether takes, voices or projects get full-text
   indexes (a migration) or a name match (F1).
8. **The Booth.** Whether M1a's Booth lines go through the performance layer once M1b lands,
   and whether its length check moves to the spoken text (C3).

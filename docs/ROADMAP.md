# Lore map roadmap

## Where things stand (draft, Nov 2026)

```
lore/sources.toml       every text source: game, kind, canon, parser, url, origin
lore/entities/*.toml    the nodes (core.toml = cross-game, u8.toml = Pagan)
lore/fetch.toml         web pages to download, with provenance sidecars
src/lore_parsers.py     one parser per transcript format
src/lore_build.py       passages -> tagging -> site/data/lore.json + dist/index.html + build/
src/fetch_sources.py    polite downloader; refuses fan sections unless marked canon = "fan"
site/index.html         the map (d3-force on canvas, side bar with passages)
```

`python src/lore_build.py --serve` rebuilds and serves on localhost:8000.
`dist/index.html` is a single file with the data inlined, so you can host it anywhere.

What's in it: 4,058 passages from 18 sources, of which 2,830 mention at least one of
234 topics. Coverage by game:

| Game | Dialogue | In-game text | Out of game | Gaps |
|---|---|---|---|---|
| U1–U3 | transcripts (1986 remake) | mixed in | — | original-release text, manuals |
| U4 | chatty NPCs | — | — | shopkeepers, Lord British, Hawkwind, Shrines, Codex, gypsy; manuals |
| U5 | full | signs | — | books, manuals |
| U6 | 106 of 202 NPCs | books, signs | — | half the NPCs, manuals |
| U7 | Notable Ultima transcript | books | — | signs/plaques, cluebook, manual |
| Serpent Isle | **none** | books | — | all dialogue |
| U8 | per-NPC string dumps (no structure) | 60 books | manual, cluebook, Prima guide, Lost Vale docs | dialogue structure; origin of the dumps and scans |
| U9, UW1, UW2, SE, MD | **none** | **none** | — | everything |

## Update, 13 Nov 2026

12,642 passages from 23 sources, 5,094 tagged. New since the draft:

- **Game-file extractions**: U6 (all 200 NPCs, replaces the partial Notable Ultima file),
  Savage Empire, Martian Dreams (`u6_engine_json`) and Underworld I/II (`uw_strings`).
  Cross-checked against the Codex transcripts: 92% / 85% / 92% of sentences match; the rest
  are conditional variants and formatting.
- **Codex transcripts** are converted to Markdown by `src/codex_html.py` (save the page,
  convert, delete the HTML). U9 is loaded (`codex_u9`). U3, U4 (+ by subject), U5, U6, SE
  and MD are kept as `Original/*/codex_*.md` cross-checks and are not loaded, to avoid
  counting the same lines twice.
- Notable Ultima downloads in `raw/` match `Original/` (only the page header differs).
- U8 provenance recorded: dialogue from Pentagram tools + English translation; Prima and
  Lost Vale from GOG. The Prima guide and cluebook are local only (see `.gitignore`).
- `.github/workflows/pages.yml` publishes `dist/` on every push to `master`.
- **U7 / Serpent Isle** decompiled with Exult's `ucxt -fs -a` (`src/ucxt_extract.py` turns the
  dump into `Original/U7/usecode_dialogue.md` and `Original/U7P2/usecode_dialogue.md`). Serpent
  Isle is loaded (1,120 passages; 130 of 183 NPCs named from Exult's `si_npcs.uc`, the rest show
  as "NPC n"). U7's copy is a cross-check only: 85-87% of sentences match Notable Ultima.
  Gotcha: ucxt's `-o` flag crashes (use-after-free in `main()`, Windows build and git head);
  redirect stdout instead, and write to a Linux path under WSL, as /mnt/c is very slow.
- **Entities seeded** for U4, U5, U6, U7, SI, SE, MD, UW (`src/seed_entities.py`, one-shot): every
  speaking NPC becomes a `character` scoped to its game; roles (Guard) and ordinary words (Water)
  are skipped. 1,053 new entities, ~180 of them never mentioned in text. Tag rates are now
  90%+ for dialogue, but most of that is the speaker tag. **Next**: curate (places, groups,
  merge the same person across games) and add places and concepts the dialogue talks about.
  Codex U6/SE/MD town headings are a ready list of places.

## Update, 21 Dec 2026

- **Manuals and lore books** for U1–U7, Serpent Isle, U9 and UW1/2 are loaded from OCR (17
  sources), as local-only files in `Original/*/manuals/` (gitignored). The published site does
  not include them.
- **OCR quality**: manuals and lore books are 94–99% dictionary words, and spot checks against
  page images match. The exception is the two U3 spellbooks (blackletter, unreadable), which
  are not loaded and need re-OCR. Some headings are garbled or letter-spaced. Cluebooks,
  guides, design documents and maps have not been checked or loaded.
- **Audio**: cassette side 1 is transcribed; the rest is being transcribed into
  `toOCR/whisper/` with `tools/ocr/run_whisper.py`. The Battle Vortex Ultima Online shows are
  left out. No transcript is in the map yet.
- **Pagan text in git history**: `prima.txt` and `cluebook.txt` were committed in 2024. They
  are removed from the branch tip but remain in the public history.
- **U8 usecode**: `Original/U8/usecode.json` (u8edit disassembly, local only) could give the
  U8 dialogue its NPC and keyword structure (Phase 1).

## Update, 22 Dec 2026

- **Five more booklets** loaded: Ultimate Adventures (SE), Time Travel and Mysteries of the Red
  Planet (MD), Memoirs of Cabirus (UW1), A Safe Passage Through Britannia (UW2).
- **Structured manuals**: `src/ocr_layout_md.py` turns an OCR'd PDF into Markdown using the page
  layout; the `prose` parser uses its headings as passage titles. The U4 spellbook and the U9
  manual and spellbook stay as plain text (headings came out as noise). Spell tables are still
  poor.
- Where a scan's own text layer mixes columns (Ultimate Adventures), re-OCR it with
  `ocrmypdf --force-ocr`.
- Local layout: `toOCR/library/<game>/{pdf,ocr}`; `toOCR/import_manuals.py` rebuilds
  `Original/*/manuals/` from it.

Manuals, lore books and booklets are **published**: `Original/*/manuals/` is committed and each
has a full-text page under `read/`. The U8 cluebook and Prima guide stay local.

**Dialogue gaps** (measured 22 Dec against other transcripts and game dumps in the repo):

- [ ] U8: about 770 of 4,200 lines in `usecode.json` are not loaded (Pyros, Vardion, the daemon
      scenes, Bane's second script).
- [ ] U7: about 200 lines shared by trainers, shopkeepers and healers are only in
      `usecode_dialogue.md`.
- [ ] U4: Lord British (in `codex_by_subject.md`), the gypsy's questions and the pubs (in
      `codex_transcript.md`) are not loaded.

## Rules for adding anything

1. **Every source has a URL or a written origin.** Add `url` (and `origin`) in
   `lore/sources.toml`. Passages show it as "source ↗"; sources without one show
   "source location not recorded" in orange, so gaps stay visible.
2. **Downloads go through `src/fetch_sources.py`.** It writes `<file>.source.json` with the
   URL, retrieval time and a sha256 of what came back.
3. **Canon is explicit.** `primary` (in the game) · `official` (Origin, outside the game:
   manuals, cluebooks) · `secondary` (third party: Prima, *The Avatar Adventures*) ·
   `developer` (interviews, design docs, cut content) · `fan` (chronologies, essays, fan
   fiction). Fan material is hidden by default in the map, and the fetcher refuses known
   fan sections (Notable Ultima's history/rhetorical/trivia/FAQ/personal/collectibles
   notebooks, Codex news posts) unless the entry says `canon = "fan"`.
4. **Don't edit transcripts to fix tagging.** Use `strip` (in sources.toml) for OCR junk
   and `lore/overrides.toml` for tag fixes:
   ```toml
   [[override]]
   source = "u8-books"
   contains = "Kalen preached"
   add = ["kalen"]
   remove = ["earth-element"]
   ```

## Phase 0: housekeeping (first)

- [ ] Write down where these came from: `Original/U8/dialogue/*` (Notable Ultima never posted
      a U8 transcript), `chronicles.txt`, `cluebook.txt`, `prima.txt`, `lostvale.txt`.
- [x] Run `python src/fetch_sources.py --only nu-` on your machine (this cloud workspace
      can't reach notableultima.com) and diff `raw/notableultima/` against `Original/`. Then
      every Literal Ultima file has byte-level provenance.
- [ ] Classify the 50-odd `type = "name"` entries in `lore/entities/u8.toml` (they show grey).
- [ ] Go through `build/candidates.tsv`: frequent capitalised words that no entity covers yet,
      with per-game counts. Top real hits today: Stencil (hero of the Prima guide's story sections),
      Sprellic, Owen, Owings, Hierophant, Chaos. Most of the rest is noise.
- [x] Add `lore/entities/u4.toml` … `u7.toml`. Quick start: make every dialogue speaker a
      `character` (the parsers already know who speaks), then curate.

## Phase 1: complete the in-game text, game by game

Two routes, in order of preference:
**(a) extract from your own game files**, which is complete and lets you record exactly what
was extracted from which file; **(b) fan transcripts**, which are faster but often incomplete.

| Game | Best route | Fallback / extra |
|---|---|---|
| U1, U2 | Your decompilations: pull strings from the original release (Notable Ultima's U1 is from the 1986 remake) | Notable Ultima transcripts (have) |
| U3 | Notable Ultima (have) | Data files listed on the Codex research page |
| U4 | Data files cover what the transcript lacks (`*.ULT`, `LOOK2.DAT`, shopkeepers, gypsy, signs, end-game text). See Codex "Research tips and resources" | Codex U4 transcript |
| U5 | Notable Ultima (have) + books | Codex U5 transcript |
| U6 | Codex U6 transcript, complete, done with the Nuvie team → `fetch.toml: codex-u6-transcript` | your U6 port / U6Edit for books & signs |
| U7 / Forge of Virtue | Exult `ucxt -a -bg -fs > u7.uc` from your game copy: every conversation with its conditions | Notable Ultima transcript (have); Codex U7 books + signs/plaques pages |
| Serpent Isle | `ucxt -a -si -fs` (Codex says the SI transcript is too long for a wiki page) | — |
| U8 | Re-extract from `static/eusecode.flx`. Your U8 port or ScummVM's U8 engine knows the usecode, and `ucxt -u8` exists (experimental). Gives NPC + keyword structure so dialogue stops being bare string dumps | current dumps |
| U8 Lost Vale | Codex post (Feb 2025) on a recovered Lost Vale usecode snapshot → `design`/`developer` | `lostvale.txt` (have) |
| U9 | Codex U9 transcript (Forgotten World team) + U9 books page | Parables of Virtue (from the U9 website, kept in Prima's guide) as `official` |
| UW1, UW2 | `STRINGS.PAK` + `CNV.ARK` from your copy. You have the Underworld editor; also UWXtract, SiENcE's `ultima_underworld_tools` | Codex "Ultima Underworld strings" page |
| Savage Empire, Martian Dreams | Nuvie / your U6 tooling (same engine) | Codex transcripts and MD books page |

For each new format: add a parser to `src/lore_parsers.py` (they're 10–30 lines each),
an entry to `sources.toml`, run the build, check `build/report.md`.

Parser notes:
- **ucxt output**: split by function; `say("...")` / `message("...")` are the lines, and
  `case "keyword"` is the topic. Map function numbers to NPC names via Exult's NPC list.
- **U9 transcript**: speakers and trigger names are inline; make the Avatar's own lines a
  separate speaker so they don't swamp co-occurrence.
- **UW strings**: block = NPC conversation; keep block number in the passage id.

## Phase 2: outside the game

| Kind | Where | Notes |
|---|---|---|
| Manuals (cloth-map lore books, e.g. U4 *History of Britannia* / *Book of Mystic Wisdom*, U7 *Book of Fellowship*, MD *Time Travel*, U9 *Journal*) | replacementdocs, MOCAGH (mocagh.org PDFs), Pix's Origin Adventures scans, Codex manual pages | OCR (ocrmypdf/tesseract) → `prose` parser + `strip` patterns. canon `official`. Store the scan URL. |
| Cluebooks (Origin) | same sites; Pix has reviewed most of them | canon `official`. The in-universe framing (Remvatos in U8, Tyball in UW2) is lore in itself. |
| Strategy guides (Prima etc.) | your copies | canon `secondary` |
| Interviews | Codex "Richard Garriott interviews" index; ultimacodex.com/archive/ftp/text/intrview/ (old interview texts, incl. Looking Glass on UW2); Codex interviews with Brian Martin, Bill Randolph | new parser that splits by Q/A; speaker = interviewee; canon `developer` |
| Design docs | Codex gallery / Origin Museum (U7, MD design docs; U9 plot drafts by Ed del Castillo and Bob White) | mostly images → OCR; canon `developer` |

Copyright note: the repo is public. Game transcripts have been public for decades, but
full OCR of a commercial book (Prima, *The Avatar Adventures*) is a bigger step.
Consider keeping those texts in a private submodule or local-only folder (the build
already skips missing files with a warning) and publishing only the map built from them.

## Phase 3: better tagging

- **Scoped entities.** `games = [...]` already stops "Earth" (element, U8) from matching
  the planet elsewhere. Use the same for homonyms across games.
- **Speaker auto-tag.** Dialogue passages are tagged with their speaker even when the name
  isn't in the text. Keep NPC names consistent with entity names/aliases.
- **Typed relations (optional).** `lore/relations.toml` (`lithos --titan-of--> earth-element`,
  `mordea --rules--> tenebrae`) drawn as a second edge style, separate from co-occurrence.
- **One registry for both outputs.** Point the existing Obsidian wikilink script at
  `lore/entities/*.toml` instead of `wordlists/u8/manual_additions.txt`.
- **Noise control.** The co-occurrence window is the passage, so passage size matters.
  U8 dialogue is chunked to 8 lines; once real structure exists (Phase 1), use one
  passage per keyword answer.

## Phase 4: the site

- [ ] Full-text search over passages, not just topic names.
- [ ] A "between A and B" view (pick two topics → shared passages), already in the
      side bar via the "Linked with" chips, could also be a URL.
- [ ] Group or colour by game; timeline strip ordered by game.
- [ ] Split data per game and lazy-load passages once the corpus passes ~10 MB.
- [x] GitHub Pages: a workflow that runs `python src/lore_build.py` and publishes `dist/`.
      (Pages still has to be enabled in the repo settings.)

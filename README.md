# Ultima Lore mind map

## Intro

This is a repo that gets the written contents of Ultima games, processes them, and adds wikilinks to the files
so they can be loaded into a program like [Obsidian](https://obsidian.md).

## Lore map (website)

An interactive map of the lore: topics (characters, places, concepts such as the virtues)
are nodes that repel each other, and topics mentioned in the same passage attract. Click a
node to read every passage that mentions it in the side bar, grouped by source (dialogue,
in-game text, manual, cluebook, guide, interview, design doc), each with a link back to
where the text came from.

```
uv run python src/lore_build.py --serve   # build and open http://localhost:8000
```

Uses [uv](https://docs.astral.sh/uv/) (it fetches Python 3.13 itself); the build needs no extra packages. `dist/index.html` is a self-contained copy to host
anywhere. Sources live in `lore/sources.toml`, topics in `lore/entities/*.toml`.
See [docs/ROADMAP.md](docs/ROADMAP.md) for what's covered and the plan for the rest.

## Contributing

Areas to contribute:

* Getting the text content of the games into .md files, and supplying them with tags, not in the files, but
  in the python files specific to each game, in the `src` folder.

| Game           | Books  | Dialogue                  | Other                                          | Status          |
|----------------|--------|---------------------------|------------------------------------------------|-----------------|
| Akalabeth      | —      | —                         | —                                              | Not started     |
| Ultima 1       | —      | —                         | Transcript (1986 remake); manual*              | Partial         |
| Ultima 2       | —      | —                         | Transcript; manual*                            | Partial         |
| Ultima 3       | —      | Transcript                | Manual*                                        | Partial         |
| Ultima 4       | —      | Chatty NPCs               | Manual, History of Britannia, spellbook*       | Partial         |
| Ultima 5       | —      | Loaded                    | Signs; manual, Book of Lore, spellbook*        | Partial         |
| Ultima 6       | Loaded | All 200 NPCs              | Signs; manual, compendium*                     | Mostly complete |
| Ultima 7       | Loaded | Loaded                    | Manual*                                        | Partial         |
| Ultima 7-2     | Loaded | Loaded                    | Manual*                                        | Partial         |
| Ultima 8       | Loaded | Unstructured string dumps | Manual, Lost Vale docs; cluebook, Prima guide* | Partial         |
| Ultima 9       | —      | Loaded                    | Manual, spellbook*                             | Partial         |
| Underworld 1   | Loaded | Loaded                    | Manual, Memoirs of Cabirus*                    | Mostly complete |
| Underworld 2   | Loaded | Loaded                    | Manual, A Safe Passage*                        | Mostly complete |
| Martian Dreams | —      | Loaded                    | Time Travel, Mysteries of the Red Planet*      | Partial         |
| Savage Empire  | —      | Loaded                    | Ultimate Adventures manual*                    | Partial         |

\* Manuals and booklets are published in full. The U8 cluebook and Prima guide are local only,
so the published map is built without them.


* Running the tools to extract some word lists of the files, parsing through the word lists, removing and
  adding a few as needed.
* Revising and improving the Python tools.
  * Formatter is `black`, line length is 100 characters.
  * Avoid inserting dependencies when possible.
  * The Obsidian wikilink scripts use `nltk` (with the `popular` corpus) and `regex`:
    `uv sync --group wikilinks`, then `uv run python -c "import nltk; nltk.download('popular')"`.
  * Dev tools: `uv sync --group dev`, then `uv run black src`.

## Possible inclusions

* Official manuals
* Official cluebooks

## Acknowledgements

[Notable Ultima](https://www.notableultima.com/) as the source of many of these files.
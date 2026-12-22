"""Build the lore map data.

    python src/lore_build.py            # writes site/data/lore.json, dist/index.html, build/*
    python src/lore_build.py --serve    # same, then serves site/ on http://localhost:8000

Inputs (all under lore/):
    sources.toml          which files to read, their game / source type / canon / parser
    entities/*.toml       the nodes: name, type, aliases, game scope
    overrides.toml        manual tag fixes per passage (optional)

Outputs:
    site/data/lore.json   data loaded by site/index.html during development
    dist/index.html       single self-contained page (data inlined) for hosting anywhere
    build/report.md       coverage per source + untagged passages count
    build/candidates.tsv  frequent capitalised words no entity covers yet -> triage list

Standard library only (Python 3.11+ for tomllib).
"""

from __future__ import annotations

import argparse
import collections
import html as html_lib
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lore_parsers import PARSERS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LORE = ROOT / "lore"
SITE = ROOT / "site"
DIST = ROOT / "dist"
BUILD = ROOT / "build"

TYPES = ["character", "place", "deity", "concept", "group", "creature", "item", "event", "name"]
SOURCE_TYPES = ["dialogue", "text", "manual", "cluebook", "guide", "interview", "design"]
CANON = ["primary", "official", "secondary", "developer", "fan"]


# --------------------------------------------------------------------------- loading
def load_sources() -> tuple[dict, list[dict]]:
    cfg = tomllib.loads((LORE / "sources.toml").read_text(encoding="utf-8"))
    games, sources = cfg["games"], cfg["source"]
    for s in sources:
        assert s["game"] in games, f"{s['id']}: unknown game {s['game']}"
        assert s["type"] in SOURCE_TYPES, f"{s['id']}: unknown type {s['type']}"
        assert s["canon"] in CANON, f"{s['id']}: unknown canon {s['canon']}"
        assert s["parser"] in PARSERS, f"{s['id']}: unknown parser {s['parser']}"
        if not s.get("url"):
            print(f"  ! {s['id']}: no url recorded; passages will show 'source location unknown'")
    return games, sources


def load_entities() -> dict[str, dict]:
    ents: dict[str, dict] = {}
    for f in sorted((LORE / "entities").glob("*.toml")):
        for eid, e in tomllib.loads(f.read_text(encoding="utf-8")).items():
            assert eid not in ents, f"duplicate entity id {eid} in {f.name}"
            assert e.get("type") in TYPES, f"{eid}: bad type {e.get('type')}"
            e["id"] = eid
            e["file"] = f.name
            e.setdefault("aliases", [])
            ents[eid] = e
    return ents


def load_overrides() -> list[dict]:
    f = LORE / "overrides.toml"
    if not f.exists():
        return []
    return tomllib.loads(f.read_text(encoding="utf-8")).get("override", [])


# --------------------------------------------------------------------------- passages
def read_passages(sources: list[dict]) -> list[dict]:
    out = []
    for s in sources:
        files = sorted(ROOT.glob(s["glob"])) if "glob" in s else [ROOT / s["path"]]
        for f in files:
            if not f.exists():
                print(f"  ! missing {f.relative_to(ROOT)}")
                continue
            title = s.get("title") if "path" in s else f.stem
            text = f.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            for rx in s.get("strip", []):
                text = re.sub(rx, "", text)
            counter = collections.Counter()
            for p in PARSERS[s["parser"]](text, title):
                if not p["text"]:
                    continue
                key = f"{s['id']}/{p['work']}"
                counter[key] += 1
                p["id"] = f"{key}#{counter[key]}"
                p["source"] = s["id"]
                p["game"] = s["game"]
                out.append(p)
    return out


# --------------------------------------------------------------------------- full text
def reader_page(s: dict, game: str) -> str:
    """A whole manual as one readable page (the map only shows passages that name a topic)."""
    text = (ROOT / s["path"]).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    for rx in s.get("strip", []):
        text = re.sub(rx, "", text)
    body = []
    for block in re.split(r"\n\s*\n", text):
        block = " ".join(block.split())
        m = re.match(r"(#{2,3}) (.*)", block)
        if m:
            body.append(f"<h{len(m[1])}>{html_lib.escape(m[2])}</h{len(m[1])}>")
        elif block:
            body.append(f"<p>{html_lib.escape(block)}</p>")
    title = html_lib.escape(s["title"])
    source = f' · <a href="{html_lib.escape(s["url"])}">original scan</a>' if s.get("url") else ""
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Ultima Lore Map</title>
<style>body{{font:17px/1.6 Georgia,serif;max-width:42em;margin:0 auto;padding:16px;background:#1b1b19;color:#e8e4da}}
a{{color:#d9b25f}}h1,h2,h3{{line-height:1.25}}h2{{border-bottom:1px solid #555;margin-top:2em}}small{{color:#aaa}}</style>
<p><a href="../">← Lore map</a></p><h1>{title}</h1>
<p><small>{html_lib.escape(game)} · text read from a scan by OCR, so expect errors{source}</small></p>
{chr(10).join(body)}
</html>
"""


def write_readers(data: dict, sources: list[dict]) -> None:
    by_id = {s["id"]: s for s in sources}
    for folder in (SITE / "read", DIST / "read"):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        for s in data["sources"]:
            if s.get("read"):
                page = reader_page(by_id[s["id"]], data["games"][s["game"]]["name"])
                (folder / f"{s['id']}.html").write_text(page, encoding="utf-8")


# --------------------------------------------------------------------------- tagging
class Tagger:
    """One compiled alternation per game; longest alias wins at each position."""

    def __init__(self, ents: dict[str, dict], games: dict):
        self.ents = ents
        self.by_game = {}
        for g in games:
            cs, ci = {}, {}
            for e in ents.values():
                if "games" in e and g not in e["games"]:
                    continue
                for alias in [e["name"].split(" (")[0], *e["aliases"]]:
                    (ci if e.get("ci") else cs)[alias.lower() if e.get("ci") else alias] = e["id"]
            self.by_game[g] = (self._compile(cs, 0), cs, self._compile(ci, re.I), ci)
        self.excludes = {
            e["id"]: [re.compile(x) for x in e.get("exclude", [])] for e in ents.values()
        }
        # speaker name -> entity, per game, so a same-named NPC in another game cannot claim it
        self.speaker_index = {}
        for e in ents.values():
            for g in games:
                if "games" in e and g not in e["games"]:
                    continue
                for alias in [e["name"], *e["aliases"]]:
                    self.speaker_index.setdefault((g, alias.lower()), e["id"])
                if g in e.get("speaker_games", games):
                    for alias in e.get("speaker_aliases", []):
                        self.speaker_index.setdefault((g, alias.lower()), e["id"])

    @staticmethod
    def _compile(table: dict, flags: int):
        if not table:
            return None
        alts = sorted(table, key=len, reverse=True)
        pat = r"(?<![\w-])(?:" + "|".join(re.escape(a) for a in alts) + r")(?![\w-])"
        return re.compile(pat, flags)

    def tag(self, p: dict) -> list[str]:
        rx_cs, cs, rx_ci, ci = self.by_game[p["game"]]
        found: dict[str, int] = {}
        text = p["text"]
        for rx, table, lower in ((rx_cs, cs, False), (rx_ci, ci, True)):
            if rx is None:
                continue
            for m in rx.finditer(text):
                eid = table[m.group(0).lower() if lower else m.group(0)]
                if any(x.search(text[max(0, m.start() - 80) : m.end() + 80]) for x in self.excludes[eid]):
                    continue
                found[eid] = found.get(eid, 0) + 1
        if p.get("speaker"):
            sid = self.speaker_index.get((p["game"], p["speaker"].lower()))
            if sid:
                found.setdefault(sid, 1)
        return sorted(found, key=lambda k: -found[k])


def apply_overrides(passages: list[dict], overrides: list[dict], ents: dict) -> None:
    for o in overrides:
        hits = 0
        for p in passages:
            if "source" in o and p["source"] != o["source"]:
                continue
            if "work" in o and p["work"].lower() != o["work"].lower():
                continue
            if "contains" in o and o["contains"] not in p["text"]:
                continue
            if "id" in o and p["id"] != o["id"]:
                continue
            for eid in o.get("add", []):
                assert eid in ents, f"override adds unknown entity {eid}"
                if eid not in p["ents"]:
                    p["ents"].append(eid)
            p["ents"] = [e for e in p["ents"] if e not in o.get("remove", [])]
            hits += 1
        if not hits:
            print(f"  ! override matched nothing: {o}")


# --------------------------------------------------------------------------- reports
def write_reports(passages, sources, ents) -> None:
    BUILD.mkdir(exist_ok=True)
    covered = set()
    for e in ents.values():
        for a in [e["name"], *e["aliases"]]:
            covered.update(w.lower() for w in re.findall(r"\w+", a))
    stop = set(
        "The A An And But Or If In On At Of To For With By From As It Its He She They We You I "
        "His Her Their Our Your My Me Him This That These Those There Here What When Where Who "
        "Why How Yes No Not Is Are Was Were Be Been Do Does Did Have Has Had Will Would Can Could "
        "Shall Should May Might Must Thou Thee Thy Thine Thank Then So Now All Some Any One Two "
        "Well Oh Ah Good Very Perhaps Just Only Also Even Still Once Lord Lady Sir Master".split()
    )
    cand = collections.Counter()
    where = collections.defaultdict(collections.Counter)
    for p in passages:
        for w in re.findall(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}\b", p["text"], re.M):
            if w in stop or w.lower() in covered:
                continue
            cand[w] += 1
            where[w][p["game"]] += 1
    with open(BUILD / "candidates.tsv", "w", encoding="utf-8") as f:
        f.write("word\tcount\tgames\n")
        for w, c in cand.most_common():
            if c < 3:
                break
            games = ",".join(f"{g}:{n}" for g, n in where[w].most_common())
            f.write(f"{w}\t{c}\t{games}\n")

    lines = ["# Lore build report", "", "| source | passages | tagged | % |", "|---|---:|---:|---:|"]
    by_src = collections.defaultdict(lambda: [0, 0])
    for p in passages:
        by_src[p["source"]][0] += 1
        by_src[p["source"]][1] += bool(p["ents"])
    for s in sources:
        n, t = by_src[s["id"]]
        lines.append(f"| {s['id']} | {n} | {t} | {100 * t / max(n, 1):.0f} |")
    counts = collections.Counter(e for p in passages for e in p["ents"])
    unused = [e for e in ents if not counts[e]]
    lines += ["", f"Entities never matched ({len(unused)}): " + ", ".join(unused)]
    (BUILD / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- output
def build() -> dict:
    games, sources = load_sources()
    ents = load_entities()
    print(f"{len(sources)} sources, {len(ents)} entities")
    passages = read_passages(sources)
    tagger = Tagger(ents, games)
    for p in passages:
        p["ents"] = tagger.tag(p)
    apply_overrides(passages, load_overrides(), ents)
    write_reports(passages, sources, ents)

    tagged = [p for p in passages if p["ents"]]
    counts = collections.Counter(e for p in tagged for e in p["ents"])
    ent_list = [e for e in ents.values() if counts[e["id"]]]
    eidx = {e["id"]: i for i, e in enumerate(ent_list)}
    sidx = {s["id"]: i for i, s in enumerate(sources)}
    data = {
        "games": games,
        "types": TYPES,
        "sourceTypes": SOURCE_TYPES,
        "sources": [
            {k: s.get(k) for k in ("id", "game", "type", "canon", "title", "origin", "url")}
            | {"read": s["type"] == "manual" and (ROOT / s["path"]).exists()}
            for s in sources
        ],
        "entities": [
            {
                "id": e["id"],
                "name": e["name"],
                "type": e["type"],
                "aliases": e["aliases"],
                "ci": bool(e.get("ci")),
                "n": counts[e["id"]],
            }
            for e in ent_list
        ],
        "passages": [
            {
                "id": p["id"],
                "s": sidx[p["source"]],
                "w": p["work"],
                **({"sp": p["speaker"]} if p.get("speaker") else {}),
                **({"pl": p["place"]} if p.get("place") else {}),
                **({"tp": p["topic"]} if p.get("topic") else {}),
                "t": p["text"],
                "e": [eidx[e] for e in p["ents"]],
            }
            for p in tagged
        ],
    }
    print(f"{len(passages)} passages, {len(tagged)} tagged, {len(ent_list)} entities used")
    return data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--serve", action="store_true")
    args = ap.parse_args()
    data = build()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (SITE / "data").mkdir(parents=True, exist_ok=True)
    (SITE / "data" / "lore.json").write_text(payload, encoding="utf-8")
    DIST.mkdir(exist_ok=True)
    html = (SITE / "index.html").read_text(encoding="utf-8")
    inline = payload.replace("</", "<\\/")
    html = html.replace("/*LORE_DATA*/null", inline, 1)
    (DIST / "index.html").write_text(html, encoding="utf-8")
    write_readers(data, load_sources()[1])
    print(f"wrote site/data/lore.json ({len(payload) // 1024} KB) and dist/index.html")
    if args.serve:
        import functools
        import http.server

        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
        print("serving http://localhost:8000")
        http.server.ThreadingHTTPServer(("", 8000), handler).serve_forever()


if __name__ == "__main__":
    main()

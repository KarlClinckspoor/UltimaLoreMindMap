"""Dialogue the first transcripts left out. Writes Markdown: '## Speaker', one line per string.

    python src/extra_dialogue_extract.py

U8  every script string in Original/U8/usecode.json (a u8edit dump of eusecode.flx, local only)
U7  the shared trainer/merchant/healer lines in our ucxt decompile that Notable Ultima lacks
U4  Lord British, Hawkwind, the gypsy and the pubs, from the Codex transcripts
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "Original"


def words(t: str) -> list[str]:
    return re.findall(r"[a-z]+", t.lower())


def grams(t: str) -> set:
    w = words(t)
    return {tuple(w[i : i + 4]) for i in range(len(w) - 3)}


def write(path: str, note: str, sections: dict[str, list[str]]) -> None:
    out = [f"<!-- {note} Made by src/extra_dialogue_extract.py -->"]
    for name, lines in sections.items():
        if lines:
            out.append(f"## {name}\n\n" + "\n".join(lines))
    (ROOT / path).write_text("\n\n".join(out) + "\n", encoding="utf-8")
    print(f"{path}: {len(sections)} sections, {sum(map(len, sections.values()))} lines")


# ------------------------------------------------------------------ Ultima VIII
def u8_strings(assembly: str):
    """(text, is_reply_choice): strings gathered into a list are what the player can pick."""
    run: list[str] = []
    for line in assembly.splitlines():
        op = line.strip()
        m = re.match(r'push_string\s+"(.*)"\s*;', op)
        if m:
            run.append(m[1])
            continue
        if op.startswith("string_to_ptr") or not op:
            continue
        for s in run:
            yield s, op.startswith("make_list")
        run = []
    for s in run:
        yield s, False


def u8() -> None:
    source = ROOT / "U8/usecode.json"
    if not source.exists():
        return print("no U8/usecode.json, skipped")
    books = set()
    for f in (ROOT / "U8/books").glob("*.md"):
        books |= grams(f.read_text(errors="replace"))
    talk, signs = collections.defaultdict(list), collections.defaultdict(list)
    seen: set[str] = set()
    for c in json.loads(source.read_text())["classes"]:
        name = c["name"]
        if name in ("AVATAR", "FREE", "AIRSPEL", "MONFAST"):  # developer item menu, spell menu, debug travel
            continue
        written = re.match(r"BOOK|LOGBOOK|SCROLL|PLAQUE|GRAVE|TOMB", name) or name.endswith("BOOK") or name in ("SALKLOG", "EARTHMAG")
        for raw, choice in u8_strings(c["assembly"]):
            text = re.sub(r"\\(x09|[ntr])", " ", raw.replace('\\"', '"')).replace("*", " ").replace("~", " ")
            text = " ".join(text.split())
            sentence = len(words(text)) >= 2 or re.search(r"[A-Za-z][.?!]$", text)
            if not sentence or (name, text) in seen:
                continue
            seen.add((name, text))
            if written:
                g = grams(text)
                if not g or len(g & books) < 0.5 * len(g):
                    signs[name].append(text)
            else:
                talk[re.sub(r"\d+$", "", name)].append(f"> {text}" if choice else text)
    # most objects only hold their own name; keep those classes' full sentences and nothing else
    said = re.compile(r'[.?!]"?$')
    talk = {
        k: v if sum(bool(said.search(x)) for x in v) >= 3 else [x for x in v if said.search(x)]
        for k, v in talk.items()
    }
    # beds, traps and the like: not speakers, so pool their odd lines under one heading
    other: dict[str, None] = {}
    for k in [k for k, v in talk.items() if len(v) < 3]:
        other.update(dict.fromkeys(talk.pop(k)))
    talk["OBJECTS AND EVENTS"] = list(other)
    note = "Ultima VIII script strings. Lines starting '>' are the player's reply choices."
    write("U8/usecode_dialogue.md", note, talk)
    # no headings here: the 'lines' parser reads one blank-separated block per passage
    flat = [x for v in signs.values() for x in v]
    (ROOT / "U8/usecode_signs.md").write_text("\n\n".join(flat) + "\n", encoding="utf-8")
    print(f"U8/usecode_signs.md: {len(flat)} texts")


# ------------------------------------------------------------------ Ultima VII
def u7() -> None:
    have = set()
    for f in ("U7/dialogue.md", "U7/books.md"):
        have |= grams((ROOT / f).read_text(errors="replace"))
    text = (ROOT / "U7/usecode_dialogue.md").read_text(errors="replace")
    body = re.split(r"(?m)^### Usecode 0x717$", text)[1].split("\n### ")[0]
    lines = []
    for line in body.splitlines():
        g = grams(line)
        if g and len(g & have) < 0.5 * len(g) and line not in lines:
            lines.append(line.strip())
    note = "Ultima VII lines from shared usecode function 0x717 that Notable Ultima lacks."
    write("U7/shared_lines.md", note, {"Trainers, merchants and others": lines})


# ------------------------------------------------------------------ Ultima IV
def u4() -> None:
    subj = (ROOT / "U4/codex_by_subject.md").read_text(errors="replace")
    full = (ROOT / "U4/codex_transcript.md").read_text(errors="replace")

    def clean(block: str) -> list[str]:
        out = []
        for line in block.splitlines():
            if re.fullmatch(r"\*[^*]+\*", line.strip()):  # the Codex editor's own remarks
                continue
            line = re.sub(r"[*_]|^#+ ", "", line).strip()
            if line and not line.startswith("Computer ports"):
                out.append(line)
        return out

    court = clean(subj.split("## The King and the Seer")[1].split("\n## ")[0])
    seer = [x for x in court if x.startswith("Hawkwind")]
    gypsy = full.split("### The Gypsy")[1].split("\n## ")[0]
    pubs = full.split("### Pubs")[1].split("\n## ")[0]
    note = "From the Codex of Ultima Wisdom's Ultima IV transcripts."
    write(
        "U4/lb_gypsy_pubs.md",
        note,
        {
            "Lord British": [x for x in court if x not in seer],
            "Hawkwind": seer,
            "Gypsy": clean(gypsy),
            "Bartender": clean(pubs),
        },
    )


if __name__ == "__main__":
    u8()
    u7()
    u4()

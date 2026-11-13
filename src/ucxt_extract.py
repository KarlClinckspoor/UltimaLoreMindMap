"""Turn `ucxt -fs -a` output (Ultima VII / Serpent Isle usecode) into dialogue Markdown.

Usage:
    python src/ucxt_extract.py bg build/ucxt/u7.uc Original/U7/usecode_dialogue.md
    python src/ucxt_extract.py si build/ucxt/si.uc Original/U7P2/usecode_dialogue.md

NPC conversation functions are `FuncXXXX object#(0xXXX)` with XXX = 0x400 + NPC number.
Names come from Exult's header enums (`NAME = -N`), N being the NPC number:
    content/bgkeyring/src/headers/bg/bg_npcs.uc   (Black Gate)
    content/sifixes/src/header/si/si_npcs.uc      (Serpent Isle)
Pass the Exult checkout with --exult (default ../exult).

The output is one `### Name` section per NPC, then blank-line separated blocks whose first
line is the topic keyword (the greeting comes first, without a keyword). This is the layout
the `u7_npcs` parser already reads. `message("...")` pieces are joined; each `say()` ends a
text box (a new line). Spliced-in variables (the Avatar's name, he/she) appear as [...].
Text under every condition is kept, so all variants of an answer are shown.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HEADERS = {
    "bg": "content/bgkeyring/src/headers/bg/bg_npcs.uc",
    "si": "content/sifixes/src/header/si/si_npcs.uc",
}

FUNC = re.compile(r"^void Func([0-9A-Fa-f]+) object#\(0x([0-9A-Fa-f]+)\)")
CASE = re.compile(r"^\s*case ((?:\"(?:[^\"\\]|\\.)*\"(?:,\s*)?)+)\s*attend\b")
MSG_STR = re.compile(r"^\s*message\(\"((?:[^\"\\]|\\.)*)\"\);")
MSG_VAR = re.compile(r"^\s*message\(\w+\);")
SAY = re.compile(r"^\s*say\(\);")


def npc_names(exult: Path, game: str) -> dict[int, str]:
    names: dict[int, str] = {}
    text = (exult / HEADERS[game]).read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*-(\d+)", text, re.M):
        n = int(m.group(2))
        if n < 357 and n not in names:  # -356/-357 are AVATAR / PARTY pseudo-ids
            names[n] = m.group(1).replace("_", " ").title()
    return names


def unescape(s: str) -> str:
    s = s.replace("~", " ").replace("*", " ")  # ~ = pause, * = wait for a key
    return re.sub(r"\\(.)", lambda m: {"n": " ", "t": " "}.get(m.group(1), m.group(1)), s)


def topics_of(arg: str) -> str:
    return ", ".join(unescape(t) for t in re.findall(r"\"((?:[^\"\\]|\\.)*)\"", arg))


def convert_function(lines: list[str]) -> list[tuple[str, list[str]]]:
    """-> [(topic, [text box, ...]), ...] in order; topic '' is the greeting."""
    out: list[tuple[str, list[str]]] = []
    topic, boxes, buf = "", [], ""

    def end_box():
        nonlocal buf
        if buf.strip():
            boxes.append(re.sub(r"\s+", " ", buf).strip())
        buf = ""

    def end_topic():
        nonlocal boxes
        end_box()
        if boxes:
            out.append((topic, boxes))
        boxes = []

    for line in lines:
        m = CASE.match(line)
        if m:
            end_topic()
            topic = topics_of(m.group(1))
            continue
        m = MSG_STR.match(line)
        if m:
            buf += unescape(m.group(1))
        elif MSG_VAR.match(line):
            buf += "[...]"
        elif SAY.match(line):
            end_box()
    end_topic()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("game", choices=["bg", "si"])
    ap.add_argument("uc", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--exult", type=Path, default=Path(__file__).resolve().parents[2] / "exult")
    args = ap.parse_args()

    names = npc_names(args.exult, args.game)
    text = args.uc.read_text(encoding="latin-1")
    funcs: list[tuple[int, list[str]]] = []
    cur: list[str] | None = None
    for line in text.splitlines():
        m = FUNC.match(line)
        if m:
            obj = int(m.group(2), 16)
            cur = [] if 0x400 <= obj <= 0x7FF else None
            if cur is not None:
                funcs.append((obj - 0x400, cur))
        elif cur is not None:
            cur.append(line)

    label = {"bg": "Ultima VII: The Black Gate", "si": "Ultima VII Part 2: Serpent Isle"}[args.game]
    parts = [
        f"<!-- {label}: conversations decompiled from the game's USECODE with Exult's ucxt "
        f"(-fs -a), by src/ucxt_extract.py. NPC names from Exult's {HEADERS[args.game].split('/')[-1]}. -->\n"
    ]
    n_npc = n_blocks = 0
    for npc, lines in sorted(funcs):
        blocks = convert_function(lines)
        if not blocks:
            continue
        if npc not in names and npc >= 256:
            # Functions 0x500+ are mostly not NPCs (book dispatchers, cutscenes, debug code).
            # Keep only those that hold a topic conversation (trial witnesses, mirror spirits).
            if not any(t for t, _ in blocks):
                continue
            label = f"Usecode {0x400 + npc:#05x}"
        else:
            label = names.get(npc, f"NPC {npc}")
        n_npc += 1
        parts.append(f"### {label}\n")
        for topic, boxes in blocks:
            n_blocks += 1
            body = "\n".join(boxes)
            parts.append(f"{topic}\n{body}\n" if topic else f"{body}\n")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(parts), encoding="utf-8", newline="\n")
    named = sum(1 for npc, l in funcs if npc in names and convert_function(l))
    print(f"{args.out}: {n_npc} NPCs ({named} named), {n_blocks} blocks", file=sys.stderr)


if __name__ == "__main__":
    main()

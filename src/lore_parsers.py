"""Split raw source files into passages.

A passage is the unit shown in the side bar and the unit used for co-occurrence: a
book (or part of a long one), one NPC's answer to one topic, a paragraph of a manual.
Every parser yields dicts with:

    work     title of the book / NPC / document section the passage belongs to
    text     the passage text (reflowed, trimmed)
    speaker  NPC name for dialogue, else None
    place    location header when the source has one, else None
    topic    dialogue keyword when the source has one, else None

Add a new parser by writing a function `name(text, title) -> Iterator[dict]` and
registering it in PARSERS. Keep them dumb and forgiving: transcripts are hand-made.
"""

from __future__ import annotations

import re
from typing import Iterator

MAX_CHARS = 1400  # longer passages are split on paragraph / sentence boundaries
MIN_CHARS = 40  # shorter prose fragments are merged into the next one


def _p(work, text, speaker=None, place=None, topic=None) -> dict:
    return {"work": work, "text": text.strip(), "speaker": speaker, "place": place, "topic": topic}


def _blocks(text: str) -> list[str]:
    """Blank-line separated blocks."""
    return [b.strip("\n") for b in re.split(r"\n\s*\n", text) if b.strip()]


def _reflow(block: str) -> str:
    """Join hard-wrapped lines (OCR, transcripts) into one paragraph."""
    block = re.sub(r"(\w)-\n(\w)", r"\1\2", block)  # de-hyphenate line breaks
    return re.sub(r"\s*\n\s*", " ", block).strip()


def _split_long(text: str, limit: int = MAX_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) == 1:
        paras = re.split(r"(?<=[.!?])\s+", text)
    out, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) > limit:
            out.append(cur)
            cur = p
        else:
            cur = f"{cur}\n\n{p}" if cur else p
    if cur:
        out.append(cur)
    return out


def _title(s: str) -> str:
    """Title-case without the str.title() "Buccaneer'S" bug."""
    return re.sub(r"(^|[\s(\-/])([a-z])", lambda m: m.group(1) + m.group(2).upper(), s.strip().lower())


def _is_caps_heading(line: str) -> bool:
    s = line.strip()
    letters = re.sub(r"[^A-Za-z]", "", s)
    return 3 <= len(s) <= 80 and len(letters) >= 3 and letters.isupper() and ":" not in s[-1:]


# --------------------------------------------------------------------------- parsers
def whole_file(text: str, title: str) -> Iterator[dict]:
    """One work per file (U8 books). Long ones are split by paragraph."""
    body = text.strip()
    for chunk in _split_long(body):
        yield _p(title, chunk)


def line_chunks(text: str, title: str, lines_per: int = 8) -> Iterator[dict]:
    """U8 dialogue dumps: one NPC per file, one string per line, no structure.

    Lines are grouped into small chunks so that co-occurrence stays local.
    """
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    name = _title(title)
    for i in range(0, len(lines), lines_per):
        yield _p(name, "\n".join(lines[i : i + lines_per]), speaker=name)


def prose(text: str, title: str) -> Iterator[dict]:
    """Manuals, cluebooks, guides, design docs (mostly OCR).

    Blank-line paragraphs are reflowed; short ALL-CAPS lines become the section name.
    """
    section = title
    buf = ""
    for block in _blocks(text):
        first = block.splitlines()[0]
        if _is_caps_heading(first) and len(block.splitlines()) <= 2:
            if buf:
                yield from (_p(section, c) for c in _split_long(buf))
                buf = ""
            section = _title(_reflow(block))
            continue
        para = _reflow(block)
        if len(re.sub(r"[^A-Za-z]", "", para)) < 15:  # OCR debris, page numbers
            continue
        buf = f"{buf}\n\n{para}" if buf else para
        if len(buf) >= MAX_CHARS * 0.7:
            yield from (_p(section, c) for c in _split_long(buf))
            buf = ""
    if buf:
        yield from (_p(section, c) for c in _split_long(buf))


def caps_sections(text: str, title: str) -> Iterator[dict]:
    """Transcripts where ALL-CAPS lines are headings (U1-U3 towns, sections)."""
    section, buf = title, []
    for line in text.splitlines():
        if _is_caps_heading(line):
            if buf:
                yield from (_p(section, c, place=section) for c in _split_long("\n".join(buf)))
            section, buf = _title(line.strip()), []
        elif line.strip():
            buf.append(line.strip())
    if buf:
        yield from (_p(section, c, place=section) for c in _split_long("\n".join(buf)))


def caps_books(text: str, title: str) -> Iterator[dict]:
    """books.md files: each book starts with an ALL-CAPS title after a blank line."""
    lines = text.splitlines()
    work, buf = None, []

    def flush():
        if work and buf:
            body = "\n".join(buf).strip()
            for chunk in _split_long(body):
                yield _p(work, chunk)

    for i, line in enumerate(lines):
        prev_blank = i == 0 or not lines[i - 1].strip()
        if prev_blank and _is_caps_heading(line):
            yield from flush()
            work, buf = _title(line.strip()), []
        else:
            buf.append(line)
    yield from flush()


def lines(text: str, title: str) -> Iterator[dict]:
    """Signs and plaques: each blank-separated block is one passage."""
    for block in _blocks(text):
        yield _p(title, block)


def u4_npcs(text: str, title: str) -> Iterator[dict]:
    """Ultima IV: town headers, then NAME:/LOOK:/JOB:/keyword: blocks."""
    place = None
    for block in _blocks(text):
        rows = [r.strip() for r in block.splitlines() if r.strip()]
        if len(rows) == 1 and _is_caps_heading(rows[0]):
            place = _title(rows[0])
            continue
        name = next((r.split(":", 1)[1].strip() for r in rows if r.upper().startswith("NAME:")), None)
        if not name:
            if place and len(rows) > 0:
                yield _p(place, "\n".join(rows), place=place)
            continue
        body = [r for r in rows if not r.upper().startswith(("NAME:", "PRONOUN:"))]
        yield _p(name, "\n".join(body), speaker=name, place=place)


def u5_npcs(text: str, title: str) -> Iterator[dict]:
    """Ultima V: 'Name:' blocks, keywords marked with '-->'."""
    chunks = re.split(r"\n(?=Name:)", text)
    for chunk in chunks:
        m = re.match(r"Name:\s*(.+)", chunk)
        if not m:
            continue
        name = m.group(1).strip()
        # header (You see / Job / Greeting) + each keyword answer, grouped to size
        parts = re.split(r"\n(?=--> )", chunk)
        head = parts[0].split("\n", 1)[1] if "\n" in parts[0] else ""
        yield _p(name, head, speaker=name, topic="intro")
        buf, topic = "", None
        for part in parts[1:]:
            kw = part.splitlines()[0].replace("-->", "").strip()
            if buf and len(buf) + len(part) > 900:
                yield _p(name, buf, speaker=name, topic=topic)
                buf = ""
            topic = topic if buf else kw
            buf = f"{buf}\n{part.strip()}" if buf else part.strip()
        if buf:
            yield _p(name, buf, speaker=name, topic=topic)


def u6_npcs(text: str, title: str) -> Iterator[dict]:
    """Ultima VI: '<n>. Name' followed by 'You see ...', then keyword blocks."""
    starts = [
        m for m in re.finditer(r"^\d+\.\s+(.+)\n(?=You see|\")", text, re.M)
    ]
    for i, m in enumerate(starts):
        name = m.group(1).strip()
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        body = text[m.end() : end]
        yield from _keyword_blocks(name, body)


def u7_npcs(text: str, title: str) -> Iterator[dict]:
    """Ultima VII: '###  NAME' sections, blank-line blocks starting with a keyword."""
    sections = re.split(r"^###\s+(.+)$", text, flags=re.M)
    # sections = [pre, name1, body1, name2, body2, ...]
    for name, body in zip(sections[1::2], sections[2::2]):
        yield from _keyword_blocks(_title(name), body)


def _keyword_blocks(name: str, body: str) -> Iterator[dict]:
    buf, topic = "", None
    for block in _blocks(body):
        first = block.splitlines()[0].strip()
        kw = first if (len(first) < 40 and re.fullmatch(r"[@(]?[\w' ,/()-]+[)]?", first)) else None
        if buf and len(buf) + len(block) > 900:
            yield _p(name, buf, speaker=name, topic=topic)
            buf = ""
        if not buf:
            topic = kw.strip("@()") if kw else None
        buf = f"{buf}\n\n{block}" if buf else block
    if buf:
        yield _p(name, buf, speaker=name, topic=topic)


PARSERS = {
    f.__name__: f
    for f in (
        whole_file,
        line_chunks,
        prose,
        caps_sections,
        caps_books,
        lines,
        u4_npcs,
        u5_npcs,
        u6_npcs,
        u7_npcs,
    )
}

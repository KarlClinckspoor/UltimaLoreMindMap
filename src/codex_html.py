"""Convert a saved Ultima Codex (MediaWiki) transcript page into clean Markdown.

Usage:
    python src/codex_html.py <page.htm> <out.md> --url <page url>

Only the standard library is used. The conversion keeps what the transcripts need:
headings, paragraphs, bold/italic, list nesting (the U9 transcript nests choices in <dl>),
and table rows (the U4 NPC cards) as "KEY: value" lines. Navigation, the table of contents,
edit links, images and scripts are dropped. Links become plain text.
"""

from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

SKIP_TAGS = {"script", "style", "noscript", "sup", "img", "figure", "svg"}
SKIP_CLASSES = {"mw-editsection", "toc", "thumb", "printfooter", "catlinks", "mw-empty-elt"}
SKIP_IDS = {"toc", "catlinks"}
VOID_TAGS = {"br", "img", "hr", "meta", "link", "input", "wbr"}
BLOCK_TAGS = {"p", "div", "tr", "dl", "ul", "ol", "table", "blockquote", "pre"}


def read_html(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


class Converter(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []  # finished lines
        self.cur = ""  # line being built
        self.in_content = False
        self.done = False
        self.skip_depth = 0  # >0 while inside a skipped element
        self.skip_stack: list[str] = []
        self.list_depth = 0
        self.in_cell = False
        self.cells: list[str] = []
        self.cell_buf = ""
        self.heading = 0
        self.depth_stack: list[str] = []  # tags opened inside content, to track skips

    # ---- output helpers
    def _emit(self, s: str) -> None:
        if self.in_cell:
            self.cell_buf += s
        else:
            self.cur += s

    def _close(self, marker: str) -> None:
        """Close bold/italic without leaving the space inside the markers."""
        if self.in_cell:
            gap = len(self.cell_buf) - len(self.cell_buf.rstrip())
            self.cell_buf = self.cell_buf.rstrip() + marker + " " * gap
        else:
            gap = len(self.cur) - len(self.cur.rstrip())
            self.cur = self.cur.rstrip() + marker + " " * gap

    def _newline(self, blank: bool = False) -> None:
        line = self.cur.rstrip()
        if line.strip():
            self.out.append(line)
            if blank:
                self.out.append("")
        elif blank and self.out and self.out[-1] != "":
            self.out.append("")
        self.cur = ""

    # ---- parser callbacks
    def handle_startendtag(self, tag: str, attrs: list) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        if not self.in_content:
            if a.get("id") == "mw-content-text":
                self.in_content = True
            return
        if self.skip_depth:
            if tag not in VOID_TAGS:
                self.skip_depth += 1
            return
        if tag in SKIP_TAGS or classes & SKIP_CLASSES or a.get("id") in SKIP_IDS:
            if tag not in VOID_TAGS:
                self.skip_depth = 1
            return
        if re.fullmatch(r"h[1-6]", tag):
            self._newline(blank=True)
            self.heading = int(tag[1])
            self._emit("#" * self.heading + " ")
        elif tag == "br":
            if self.in_cell:
                self.cell_buf += " "
            else:
                self._newline()
        elif tag in ("b", "strong"):
            self._emit("**")
        elif tag in ("i", "em"):
            self._emit("*")
        elif tag in ("ul", "ol", "dl"):
            self._newline()
            self.list_depth += 1
        elif tag in ("li", "dd", "dt"):
            self._newline()
            self._emit("  " * max(self.list_depth - 1, 0) + "- ")
        elif tag == "tr":
            self._newline()
            self.cells = []
        elif tag in ("td", "th"):
            self.in_cell = True
            self.cell_buf = ""
        elif tag in BLOCK_TAGS:
            self._newline(blank=tag in ("p", "table"))

    def handle_endtag(self, tag: str) -> None:
        if not self.in_content or self.done or tag in VOID_TAGS:
            return
        if self.skip_depth:
            self.skip_depth -= 1
            return
        if re.fullmatch(r"h[1-6]", tag):
            self._newline(blank=True)
            self.heading = 0
        elif tag in ("b", "strong"):
            self._close("**")
        elif tag in ("i", "em"):
            self._close("*")
        elif tag in ("ul", "ol", "dl"):
            self.list_depth = max(self.list_depth - 1, 0)
            self._newline(blank=self.list_depth == 0)
        elif tag in ("li", "dd", "dt"):
            self._newline()
        elif tag in ("td", "th"):
            txt = re.sub(r"\s+", " ", self.cell_buf.replace("\xa0", " ")).strip()
            self.in_cell = False
            if txt:
                self.cells.append(txt)
        elif tag == "tr":
            if self.cells:
                self.cur = ": ".join(self.cells)
            self._newline()
            self.cells = []
        elif tag in ("p", "table"):
            self._newline(blank=True)
        elif tag in BLOCK_TAGS:
            self._newline()

    def handle_data(self, data: str) -> None:
        if not self.in_content or self.skip_depth or self.done:
            return
        data = data.replace("\xa0", " ")
        data = re.sub(r"\s+", " ", data)
        if self.heading:
            data = data.strip() if not self.cur.endswith(" ") or data.strip() else data
        if not data.strip() and (not self.cur and not self.cell_buf):
            return
        self._emit(data)

    def handle_comment(self, data: str) -> None:
        if "NewPP limit report" in data:
            self.done = True


def tidy(lines: list[str]) -> str:
    text = "\n".join(l for l in lines if "☥" not in l)  # wiki navigation footer
    text = text.replace("****", "").replace("** **", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"(?m)^ +(?!- )(?=\S)", "", text)  # continuation lines after <br>
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.replace("�", "'")  # cp1252 apostrophes lost when the page was saved
    return text.strip() + "\n"


def convert(path: Path) -> str:
    c = Converter()
    c.feed(read_html(path))
    c._newline()
    return tidy(c.out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("html", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--url", default="")
    ap.add_argument("--title", default="")
    args = ap.parse_args()
    md = convert(args.html)
    head = f"<!-- Converted from {args.url or args.html.name} by src/codex_html.py -->\n\n"
    if args.title:
        head += f"# {args.title}\n\n"
    args.out.write_text(head + md, encoding="utf-8", newline="\n")
    print(f"{args.out}: {len(md):,} chars, {md.count(chr(10)):,} lines", file=sys.stderr)


if __name__ == "__main__":
    main()

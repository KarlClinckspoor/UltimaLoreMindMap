"""Turn an OCR'd PDF into structured Markdown using where each line sits and how tall it is.

    python src/ocr_layout_md.py in.pdf out.md --names site/data/lore.json

Needs poppler's pdftotext and /usr/share/dict/words; standard library only.
Handles two-page spreads and columns, headings, running headers, paragraphs, hyphenation,
words split by the OCR ("lo ng"), and lead-in headings ("PUB. The ...").
It never invents text: words are only moved, joined or dropped.
"""

from __future__ import annotations

import argparse
import collections
import difflib
import html
import json
import re
import statistics
import subprocess

NS = "{http://www.w3.org/1999/xhtml}"


def load_lines(pdf: str) -> list[list[dict]]:
    """Per page: the text lines with their boxes (regex parse: the XHTML can hold bad chars)."""
    out = subprocess.check_output(["pdftotext", "-bbox-layout", pdf, "-"], text=True, errors="replace")
    pages = []
    for m in re.finditer(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', out, re.S):
        w, h, body = float(m[1]), float(m[2]), m[3]
        lines = []
        for ln in re.finditer(
            r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>',
            body, re.S,
        ):
            words = [html.unescape(x) for x in re.findall(r"<word [^>]*>(.*?)</word>", ln[5])]
            x0, y0, x1, y1 = map(float, ln.groups()[:4])
            if words:
                lines.append(dict(x0=x0, y0=y0, x1=x1, y1=y1, h=y1 - y0, words=words, pw=w, ph=h))
        pages.append(lines)
    return pages


def reading_order(lines: list[dict]) -> list[list[dict]]:
    """Split a page into columns, left to right. A spread is split in the middle first."""
    if not lines:
        return []
    pw = lines[0]["pw"]
    if pw > lines[0]["ph"]:  # two-page spread
        mid = pw / 2
        left = [l for l in lines if (l["x0"] + l["x1"]) / 2 < mid]
        right = [l for l in lines if (l["x0"] + l["x1"]) / 2 >= mid]
        return columns(left) + columns(right)
    return columns(lines)


def columns(lines: list[dict]) -> list[list[dict]]:
    """Cut at a vertical gutter that few lines cross and that has text on both sides."""
    if len(lines) < 8:
        return [sorted(lines, key=lambda l: l["y0"])] if lines else []
    lo, hi = min(l["x0"] for l in lines), max(l["x1"] for l in lines)
    best = None
    for i in range(30, 71):
        x = lo + (hi - lo) * i / 100
        cross = [l for l in lines if l["x0"] < x - 3 and l["x1"] > x + 3]
        left = sum(l["x1"] <= x + 3 for l in lines)
        right = sum(l["x0"] >= x - 3 for l in lines)
        if len(cross) <= 0.08 * len(lines) and min(left, right) >= 0.2 * len(lines):
            score = (len(cross), abs(i - 50))
            if best is None or score < best[0]:
                best = (score, x)
    if best is None:
        return [sorted(lines, key=lambda l: l["y0"])]
    x = best[1]
    wide = [l for l in lines if l["x0"] < x - 3 and l["x1"] > x + 3]
    rest = [l for l in lines if l not in wide]
    a = sorted((l for l in rest if (l["x0"] + l["x1"]) / 2 < x), key=lambda l: l["y0"])
    b = sorted((l for l in rest if (l["x0"] + l["x1"]) / 2 >= x), key=lambda l: l["y0"])
    top = min((l["y0"] for l in rest), default=0)
    head = sorted((l for l in wide if l["y0"] <= top), key=lambda l: l["y0"])
    foot = sorted((l for l in wide if l["y0"] > top), key=lambda l: l["y0"])
    return [c for c in (head, a, b, foot) if c]


class Words:
    def __init__(self, names: str | None, pages):
        self.ok = {w.strip().lower() for w in open("/usr/share/dict/words")}
        if names:  # game vocabulary from the built map, so Britannian words count as words
            text = " ".join(p["t"] for p in json.load(open(names))["passages"])
            c = collections.Counter(w.lower() for w in re.findall(r"[A-Za-z]+", text))
            self.ok |= {w for w, n in c.items() if n >= 5 and len(w) > 3}
        # single letters and OCR crumbs are not evidence of a real word
        self.ok -= set("bcdefghjklmnpqrstuvwxyz") | {"ng", "th", "er", "nt", "wi", "mo", "lo", "co"}

    def known(self, w: str) -> bool:
        core = re.sub(r"^\W+|\W+$", "", w).lower().replace("’", "'").removesuffix("'s")
        return not core or not core.isalpha() or core in self.ok

    def mend(self, words: list[str]) -> list[str]:
        """Join neighbours when at least one is not a word and together they are."""
        out, i = [], 0
        while i < len(words):
            for n in (4, 3, 2):
                part = words[i : i + n]
                if len(part) < n or not all(x.isalpha() for x in part[:-1]):
                    continue
                joined = "".join(part)
                if not all(self.known(x) for x in part) and self.known(joined) and joined[-1:].isalnum() | (joined[-1:] in ".,;:!?"):
                    out.append(joined)
                    i += n
                    break
            else:
                out.append(words[i])
                i += 1
        return out


def convert(pdf: str, names: str | None) -> tuple[str, list]:
    pages = load_lines(pdf)
    words = Words(names, pages)
    body = statistics.median(l["h"] for p in pages for l in p if len(l["words"]) > 5)
    # running headers/footers: the same text (digits aside) in the margin of several pages
    margin = lambda l: l["y1"] < l["ph"] * 0.09 or l["y0"] > l["ph"] * 0.90
    key = lambda l: re.sub(r"[\d\W]+", "", " ".join(l["words"]).lower())
    repeats = collections.Counter(key(l) for p in pages for l in p if margin(l))
    frequent = [k for k, n in repeats.items() if n >= 4 and len(k) > 5]

    def furniture(l):
        """Page numbers and running headers, including slightly misread ones."""
        if not margin(l):
            return False
        k = key(l)
        return (
            not k
            or repeats[k] >= 4
            or re.fullmatch(r"\D{0,6}\d+\W*", " ".join(l["words"])) is not None
            or bool(difflib.get_close_matches(k, frequent, 1, 0.75))
        )
    blocks: list[tuple[str, str]] = []  # (kind, text)
    dropped: list[tuple[int, str]] = []

    def add(kind, text):
        if kind == "p" and blocks and blocks[-1][0] == "p" and not re.search(r"[.!?:\"”)]$", blocks[-1][1]):
            blocks[-1] = ("p", glue(blocks[-1][1], text))  # paragraph runs over a column or page
        else:
            blocks.append((kind, text))

    def glue(a, b):
        if re.search(r"[A-Za-z]-$", a) and b[:1].islower():
            return a[:-1] + b
        return f"{a} {b}"

    for n, page in enumerate(pages, 1):
        keep = [l for l in page if not furniture(l)]
        for col in reading_order(keep):
            right = sorted(l["x1"] for l in col)[int(len(col) * 0.8)]
            left = statistics.median(l["x0"] for l in col)
            cur, prev = "", None
            for l in col:
                ws = words.mend(l["words"])
                text = " ".join(ws)
                letters = re.sub(r"[^A-Za-z]", "", text)
                if len(letters) < 2 and not cur:
                    continue
                short = len(ws) <= 9 and not re.search(r"[.,;]$", text)
                big = l["h"] > body * 1.3 and short
                caps = short and len(letters) >= 4 and text == text.upper()
                # a short line on its own, all real words, unpunctuated: a heading at body size
                lone = (
                    len(ws) <= 4
                    and len(letters) >= 4
                    and l["x1"] - l["x0"] < (right - left) * 0.45
                    and not re.search(r"[.,;:!?\"”-]$", text)
                    and all(words.known(w) for w in ws)
                    and (not cur or re.search(r"[.!?\"”]$", cur) is not None)
                )
                if (big or caps or lone) and not text.startswith(("—", "–", "-")):  # not a signature
                    if cur:
                        add("p", cur)
                        cur = ""
                    good = sum(words.known(w) for w in ws) / len(ws)
                    # decorative lettering and picture fragments the OCR could not read are dropped
                    if good >= 0.5 and len(letters) >= 4:
                        text = re.sub(r"^[IVXivx]+\.\s*", lambda m: m[0].strip().upper() + " ", text)
                        add("h2" if l["h"] > body * 1.6 else "h3", text[:1].upper() + text[1:])
                    else:
                        dropped.append((n, text))
                    prev = None
                    continue
                gap = prev and l["y0"] - prev["y1"] > body * 0.9
                indent = prev and l["x0"] - left > body * 0.8 and prev["x0"] - left < body * 0.8
                ended = prev and prev["x1"] < right - body * 3 and re.search(r"[.!?:\"”]$", cur)
                if cur and (gap or indent or ended):
                    add("p", cur)
                    cur = ""
                cur = glue(cur, text) if cur else text
                prev = l
            if cur:
                add("p", cur)

    out = []
    for kind, text in blocks:
        if kind == "p":
            # lead-in headings swallowed into the paragraph: "... wealth. PUB. The subjects"
            text = re.sub(r"(^|(?<=[.!?\"”] ))([A-Z]{3,}(?: [A-Z]{2,}){0,3})[.:] (?=[A-Z\"“])",
                          lambda m: f"\n\n### {m[2].title()}\n\n", text)
            out.append(text.strip())
        else:
            out.append(("## " if kind == "h2" else "### ") + text)
    return "\n\n".join(out) + "\n", dropped


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("out")
    ap.add_argument("--names", help="site/data/lore.json, for game vocabulary")
    a = ap.parse_args()
    md, dropped = convert(a.pdf, a.names)
    open(a.out, "w").write(md)
    print(f"{a.out}: {len(re.findall('^#', md, re.M))} headings, {len(dropped)} unreadable ones dropped")

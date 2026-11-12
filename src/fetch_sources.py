"""Download web sources listed in lore/fetch.toml, keeping provenance.

    python src/fetch_sources.py                 # fetch everything not yet downloaded
    python src/fetch_sources.py --only u9       # entries whose id contains "u9"
    python src/fetch_sources.py --force         # re-download

For every entry it writes
    <out>                  the text (HTML converted to plain text, wiki markup stripped)
    <out>.source.json      {"url", "retrieved", "sha256", "kind", "note"}

so that any passage can always be traced to the page it came from. Add the file to
lore/sources.toml afterwards, with the same url.

Fan content guard: URLs matching FAN_PATTERNS are refused unless the entry says
canon = "fan" explicitly (and then the build hides them by default).

Standard library only. Be polite: one request at a time, with a delay.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import sys
import time
import tomllib
import urllib.request
import zipfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "UltimaLoreMindMap/0.1 (+https://github.com/KarlClinckspoor/UltimaLoreMindMap)"
DELAY = 2.0

# Sections of known sites that are fan-written rather than game text.
FAN_PATTERNS = [
    r"notableultima\.com/(history|rhetorical|trivia|FAQ|personal|collectibles)/",
    r"ultimacodex\.com/wiki/.*(fan_fiction|Fan_fiction|fanfic)",
    r"(?<!wiki\.)ultimacodex\.com/(?!archive/)",  # Codex news/blog posts are commentary, not sources
]


class _Text(HTMLParser):
    """Minimal HTML -> text: keeps paragraphs and line breaks, drops scripts/styles."""

    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote", "hr", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n\n" if tag not in ("br", "li", "tr") else "\n")
        if tag in ("h1", "h2", "h3", "h4"):
            self.out.append("## ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(re.sub(r"[ \t\r\n]+", " ", data))

    def text(self):
        t = "".join(self.out)
        t = re.sub(r"[ \t]+\n", "\n", t)
        return re.sub(r"\n{3,}", "\n\n", t).strip() + "\n"


def html_to_text(raw: bytes) -> str:
    enc = "utf-8"
    m = re.search(rb'charset=["\']?([\w-]+)', raw[:2000])
    if m:
        enc = m.group(1).decode()
    p = _Text()
    p.feed(raw.decode(enc, errors="replace"))
    return p.text()


def wikitext_to_text(raw: bytes) -> str:
    """Strip the common MediaWiki markup; keep headings as '## '."""
    t = raw.decode("utf-8", errors="replace")
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", t, flags=re.S)
    for _ in range(3):  # nested templates
        t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"^(=+)\s*(.*?)\s*\1\s*$", lambda m: "## " + m.group(2), t, flags=re.M)
    t = re.sub(r"\[\[(?:File|Image|Category):[^\]]*\]\]", "", t)
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", t)
    t = re.sub(r"'''?", "", t)
    t = re.sub(r"<br\s*/?>", "\n", t)
    t = re.sub(r"</?[a-zA-Z][^>]*>", "", t)
    return html.unescape(re.sub(r"\n{3,}", "\n\n", t)).strip() + "\n"


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def fetch(entry: dict, force: bool) -> None:
    url, out = entry["url"], ROOT / entry["out"]
    if any(re.search(p, url) for p in FAN_PATTERNS) and entry.get("canon") != "fan":
        print(f"  REFUSED (fan/commentary section; set canon = \"fan\" to allow): {url}")
        return
    if out.exists() and not force:
        print(f"  skip (exists) {out.relative_to(ROOT)}")
        return
    kind = entry.get("kind", "html")
    fetch_url = url
    if kind == "mediawiki":
        fetch_url = url + ("&" if "?" in url else "?") + "action=raw"
    print(f"  GET {fetch_url}")
    raw = get(fetch_url)
    if kind == "zip":
        z = zipfile.ZipFile(io.BytesIO(raw))
        names = [n for n in z.namelist() if not n.endswith("/")]
        member = entry.get("member") or names[0]
        data = z.read(member)
        text = html_to_text(data) if member.lower().endswith((".htm", ".html")) else data.decode("cp437", errors="replace")
    elif kind == "mediawiki":
        text = wikitext_to_text(raw)
    elif kind == "text":
        text = raw.decode("utf-8", errors="replace")
    else:
        text = html_to_text(raw)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    meta = {
        "url": url,
        "fetched_from": fetch_url,
        "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "kind": kind,
        "canon": entry.get("canon"),
        "note": entry.get("note", ""),
    }
    Path(str(out) + ".source.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    time.sleep(DELAY)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    entries = tomllib.loads((ROOT / "lore" / "fetch.toml").read_text(encoding="utf-8"))["fetch"]
    for e in entries:
        if args.only and args.only not in e["id"]:
            continue
        print(e["id"])
        try:
            fetch(e, args.force)
        except Exception as ex:  # keep going; report at the end of the line
            print(f"  ! failed: {ex}", file=sys.stderr)


if __name__ == "__main__":
    main()

"""One-shot seeding of lore/entities/*.toml from the dialogue speakers.

    python src/seed_entities.py            # write lore/entities/{u4,u5,u6,u7,u7p2,se,md,uw}.toml
    python src/seed_entities.py --dry-run  # only print counts and what is skipped

Every NPC that speaks becomes a `character` scoped to its game, unless
  * an entity (core.toml, u8.toml, an earlier seeded file) already answers to that name
    in that game, or
  * the name is a role rather than a person (Guard, Tribesmen, the Healer ...), or
  * the name is mostly an ordinary word in the corpus: its lower-case form is used more
    often than the capitalised form in mid-sentence (Water, Honor, Smith ...).
Titled names also answer to the bare name (Dr. Spector -> Spector); two-word names
answer to the first word when it is distinctive.

Entities are per game on purpose: the same name in two games is often a different person.
Merge them by hand (list the games on one entity) once checked. After the first run the
files are curated by hand; do not re-run over them without a diff.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lore_build as LB  # noqa: E402

FILES = {
    "u4": "u4.toml",
    "u5": "u5.toml",
    "u6": "u6.toml",
    "u7": "u7.toml",
    "u7p2": "u7p2.toml",
    "se": "se.toml",
    "md": "md.toml",
    "uw1": "uw.toml",
    "uw2": "uw.toml",
}
TITLES = {
    "dr", "dr.", "captain", "lord", "lady", "sir", "mr", "mr.", "mrs", "mrs.", "miss", "king",
    "queen", "prince", "princess", "father", "brother", "sister", "master", "mayor", "professor",
    "general", "baron", "baroness", "count", "duke", "saint", "mage", "magelord", "praecor",
}
GENERIC = {
    "guard", "guards", "tribesman", "tribesmen", "villager", "villagers", "prisoner", "customer",
    "soldier", "soldiers", "warrior", "warriors", "citizen", "citizens", "merchant", "peasant",
    "man", "woman", "boy", "girl", "child", "children", "beggar", "servant", "slave", "thug",
    "bandit", "pirate", "sailor", "monk", "priest", "healer", "caretaker", "auctioneer",
    "shopkeeper", "innkeeper", "bartender", "maid", "waiter", "wisp", "ghost", "spirit", "mouse",
    "imp", "golem", "door", "conveyor", "unnamed", "stranger", "voice", "narrator", "npc",
    "usecode", "avatar", "party", "chef", "lensmaker", "weaponsmith", "goodscrafter", "fighter",
    "jester", "twins", "reaper", "water", "beauty", "singularity", "dialogician", "historian",
    "futurian", "eloemosynator", "runekeeper", "integrator", "data", "snake", "charmer",
    "sentinel", "gargoyle", "shrine", "horse",
}


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")
    return s or "x"


def toml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    games, sources = LB.load_sources()
    ents = LB.load_entities()
    passages = LB.read_passages(sources)

    # corpus statistics for the "ordinary word" test
    corpus = "\n".join(p["text"] for p in passages)
    lower_words = collections.Counter(re.findall(r"(?<![\w'-])[a-z][a-z'-]*", corpus))

    cap_counts = collections.Counter(re.findall(r"(?<=[a-z,;] )[A-Z][\w'-]*", corpus))

    def mid_caps(word: str) -> int:
        return cap_counts[word]

    # names already claimed per game
    claimed: dict[str, set[str]] = {g: set() for g in games}
    for e in ents.values():
        for g in games:
            if "games" in e and g not in e["games"]:
                continue
            for a in [e["name"].split(" (")[0], *e["aliases"]]:
                claimed[g].add(a.lower())
    used_ids = set(ents)

    speakers: dict[str, collections.Counter] = {g: collections.Counter() for g in FILES}
    for p in passages:
        if p["game"] in FILES and p.get("speaker"):
            speakers[p["game"]][p["speaker"].strip()] += len(p["text"])

    skipped: dict[str, list[str]] = collections.defaultdict(list)
    out: dict[str, list[str]] = collections.defaultdict(list)
    counts = collections.Counter()

    for g in FILES:
        for name, chars in speakers[g].most_common():
            words = re.findall(r"[A-Za-z']+", name)
            bare = name.lower()
            reason = None
            if not words or len(name) < 3 or re.search(r"\d", name) or not name[0].isupper():
                reason = "not a name"
            elif all(w.lower() in GENERIC | {"the", "of", "a", "an", "le"} for w in words):
                reason = "role"
            elif bare in claimed[g]:
                reason = "already an entity"
            elif len(words) == 1 and lower_words[bare] > max(mid_caps(name), 0):
                reason = "ordinary word"
            if reason:
                skipped[reason].append(f"{g}:{name}")
                continue

            aliases: list[str] = []
            if words[0].lower().rstrip(".") in {t.rstrip(".") for t in TITLES} and len(words) > 1:
                rest = " ".join(words[1:])
                aliases.append(rest)
                aliases.append(f"{words[0].rstrip('.')} {rest}") if "." in name.split()[0] else None
            elif len(words) == 2:
                first = words[0]
                if len(first) >= 4 and first.lower() not in GENERIC and mid_caps(first) >= 2 \
                        and lower_words[first.lower()] <= mid_caps(first):
                    aliases.append(first)
            aliases = [a for a in dict.fromkeys(a for a in aliases if a)
                       if a.lower() not in claimed[g] and a.lower() != bare]

            eid = slug(name)
            if eid in used_ids:
                eid = f"{eid}-{g}"
            while eid in used_ids:
                eid += "x"
            used_ids.add(eid)
            claimed[g].add(bare)
            claimed[g].update(a.lower() for a in aliases)

            fname = FILES[g]
            lines = [f"[{eid}]", f"name = {toml_str(name)}", 'type = "character"']
            if aliases:
                lines.append("aliases = [" + ", ".join(toml_str(a) for a in aliases) + "]")
            lines.append(f'games = ["{g}"]')
            out[fname].append("\n".join(lines) + "\n")
            counts[g] += 1

    print("seeded per game:", dict(counts))
    for reason, names in skipped.items():
        print(f"skipped ({reason}): {len(names)}  e.g. {names[:14]}")
    if args.dry_run:
        return
    heads = {
        "u4.toml": "Ultima IV", "u5.toml": "Ultima V", "u6.toml": "Ultima VI", "u7.toml": "Ultima VII",
        "u7p2.toml": "Serpent Isle", "se.toml": "Savage Empire", "md.toml": "Martian Dreams",
        "uw.toml": "Ultima Underworld I and II",
    }
    for fname, blocks in out.items():
        head = (
            f"# {heads[fname]}: every NPC that speaks, seeded by src/seed_entities.py.\n"
            "# All are `character`s scoped to their game. Curate by hand: reclassify places and\n"
            "# groups, merge people who appear in several games (list the games on one entity),\n"
            "# add aliases, and add the places and concepts the dialogue talks about.\n"
            "# Format: see core.toml.\n\n"
        )
        (LB.LORE / "entities" / fname).write_text(head + "\n".join(blocks), encoding="utf-8", newline="\n")
        print(f"wrote lore/entities/{fname}: {len(blocks)} entities")


if __name__ == "__main__":
    main()

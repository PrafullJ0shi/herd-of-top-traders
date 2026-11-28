"""Apply flags.json to the built site. Run before every publish (scripts/publish_pages.sh does) and at the end of research/journal/build_journal.py.

JOURNAL_UNLOCKED=false (the default): the Journal is not shipped. Its data (site/data/journal.json), its figures (site/img/journal/) and its
chapter handwriting are moved out of site/ into private/journal/, so the public page cannot serve them, not merely hide them with CSS.
JOURNAL_UNLOCKED=true: they are moved back and the Journal tab appears. site/data/flags.json is what the page reads."""
import json, re, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SITE, PRIV = ROOT / "site", ROOT / "private" / "journal"


def journal_hand_files():
    ids = set(re.findall(r'hand="(h-ch\d+)"', (ROOT / "research/journal/chapters.py").read_text())) | {"h-journal"}
    used = "".join(p.read_text() for p in (SITE / "js").glob("*.js"))
    # an id that other tabs use (the edge tab uses h-ch13) stays public
    keep = {i for i in ids if re.search(rf'"{i}"', used) and i != "h-journal"}
    return sorted(f"{i}-ink.svg" for i in ids - keep) + ["tab-journal-ink.svg", "tab-journal-blue.svg"]


def move(src: Path, dst: Path):
    if not src.exists(): return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists(): shutil.rmtree(dst) if dst.is_dir() else dst.unlink()
    shutil.move(str(src), str(dst))


def main():
    on = json.loads((ROOT / "flags.json").read_text()).get("JOURNAL_UNLOCKED") is True
    (SITE / "data").mkdir(exist_ok=True)
    (SITE / "data" / "flags.json").write_text(json.dumps({"JOURNAL_UNLOCKED": on}) + "\n")
    items = [(SITE / "data/journal.json", PRIV / "journal.json"), (SITE / "img/journal", PRIV / "img")] + [(SITE / "hand" / f, PRIV / "hand" / f) for f in journal_hand_files()]
    for pub, priv in items:
        if on: move(priv, pub)
        else:
            if pub.exists(): move(pub, priv)
    print("JOURNAL_UNLOCKED =", on)


if __name__ == "__main__":
    main()

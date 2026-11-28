"""Build site/data/journal.json and JOURNAL.md from chapters.py."""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import chapters as C
ROOT = C.ROOT
CH = C.chapters()
v2 = C.J("research/v2/v2.json"); lj = C.J("research/long/long.json"); mj = C.J("research/long/ml_long.json"); pj = C.J("research/long/pairs.json")
total = v2["n_variants_total"] + 30 + lj["reality"]["n_variants"] + mj["reality"]["n_variants"] + pj["reality"]["n_variants"]
out = {"intro": C.INTRO, "cumulative": {"total": total, "v2_reality_check_p": v2["reality_check_p"]}, "chapters": [{**c, "images": [{"src": "img/journal/" + f, "alt": cap, "caption": cap} for f, cap in c["images"]]} for c in CH]}
(ROOT / "site/data/journal.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
md = ["# Journal: Herd of Top Traders", "", C.INTRO, "", f"**Variants tried so far: {total:,}.** Best reality-check p so far: " + f"{v2['reality_check_p']:.2f}" + " (needs 0.05). No proven edge.", "", "*Not financial advice.*", ""]
for c in CH:
    md += [f"## {c['batch']}: {c['title']}", f"*{c['ts']}*", "", f"**The question.** {c['question']}", "", "**What we did**", ""] + [f"- {x}" for x in c["did"]] + ["", "**The real numbers**", ""] + [f"- {x}" for x in c["numbers"] if x] + ["", f"**What it taught us.** {c['taught']}", ""]
    if c.get("dead"): md += [f"**Dead end.** {c['dead']}", ""]
    for f, cap in c["images"]: md += [f"![{cap}](research/journal/img/{f})", f"*{cap}*", ""]
(ROOT / "JOURNAL.md").write_text("\n".join(md))
dst = ROOT / "site/img/journal"; dst.mkdir(exist_ok=True, parents=True)
for f in (ROOT / "research/journal/img").glob("*.svg"): shutil.copy(f, dst / f.name)
print("chapters", len(CH), "total", total)

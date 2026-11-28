"""Add Tom Lea's 'The Two-Thousand Yard Stare' (1944) as a meme card and README entry.

1. Put the image at docs/memes/thousand-yard-stare.jpg
2. python3 research/memes/add_stare.py   (needs Pillow)
Makes site/memes/11-thousand-yard-stare.png (1024x538, painting left, caption right), adds it to site/memes/index.json
and to the README. Credit: Image: Tom Lea, 1944."""
import json, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "docs/memes/thousand-yard-stare.jpg"
CAPTION = "me after watching the 10x backtest go to $0"
CREDIT = "Image: Tom Lea, 1944"
FD = Path("/usr/share/fonts/truetype/sand-box/google")
def font(name, size):
    for p in FD.rglob(name):
        return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()
img = Image.open(SRC).convert("L")
W, H = 1024, 538; PW = 480
card = Image.new("RGB", (W, H), (13, 13, 13))
r = max(PW / img.width, H / img.height); im = img.resize((int(img.width * r) + 1, int(img.height * r) + 1))
x0, y0 = (im.width - PW) // 2, (im.height - H) // 2
card.paste(im.crop((x0, y0, x0 + PW, y0 + H)).convert("RGB"), (0, 0))
d = ImageDraw.Draw(card); big = font("IBMPlexSansCondensed-Bold.ttf", 52); small = font("IBMPlexMono-Regular.ttf", 17); acc = (226, 86, 63)
words = CAPTION.split(); lines, cur = [], ""
for w in words:
    t = (cur + " " + w).strip()
    if d.textlength(t, font=big) > W - PW - 80 and cur: lines.append(cur); cur = w
    else: cur = t
lines.append(cur); y = 120
for i, ln in enumerate(lines):
    d.text((PW + 40, y), ln, font=big, fill=acc if "$0" in ln else (255, 255, 255)); y += 58
d.text((PW + 40, H - 90), "- Prafull Joshi  @PrafullJ0shi", font=small, fill=(200, 200, 200)); d.text((PW + 40, H - 62), CREDIT, font=small, fill=(140, 140, 140))
out = ROOT / "site/memes/11-thousand-yard-stare.png"; card.save(out, optimize=True)
idx = ROOT / "site/memes/index.json"; j = json.loads(idx.read_text())
if not any(m["id"] == "11-thousand-yard-stare" for m in j):
    j.append({"id": "11-thousand-yard-stare", "png": "memes/11-thousand-yard-stare.png", "svg": "memes/11-thousand-yard-stare.png", "alt": f"{CAPTION}. {CREDIT}. - Prafull Joshi @PrafullJ0shi"}); idx.write_text(json.dumps(j, indent=1))
rd = ROOT / "README.md"; s = rd.read_text()
blk = f"<!--STARE-->\n<p align=\"center\"><img src=\"docs/memes/thousand-yard-stare.jpg\" alt=\"{CAPTION}\" width=\"420\"><br><em>{CAPTION}</em><br><sub>{CREDIT}</sub></p>\n<!--/STARE-->"
s = re.sub(r"<!--STARE-->.*?<!--/STARE-->", blk, s, flags=re.S) if "<!--STARE-->" in s else s.replace("## How it is built", blk + "\n\n## How it is built", 1)
rd.write_text(s); print("done", out)

"""Render the site to PNG with headless Chrome via Playwright.
usage: shot.py URL OUT.png [tab] [width] [full]"""
import sys
from playwright.sync_api import sync_playwright
url, out = sys.argv[1], sys.argv[2]
tab = sys.argv[3] if len(sys.argv) > 3 else "live"
width = int(sys.argv[4]) if len(sys.argv) > 4 else 1280
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--disable-gpu"])
    pg = b.new_page(viewport={"width": width, "height": 900}, device_scale_factor=1)
    msgs = []
    pg.on("console", lambda m: msgs.append(f"{m.type}: {m.text}"))
    pg.on("pageerror", lambda e: msgs.append(f"pageerror: {e}"))
    pg.goto(url, wait_until="networkidle")
    pg.click(f'[data-tab="{tab}"]')
    pg.wait_for_timeout(800)
    pg.screenshot(path=out, full_page=True)
    print(out, *msgs, sep="\n")
    b.close()

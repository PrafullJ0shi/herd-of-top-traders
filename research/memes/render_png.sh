#!/usr/bin/env bash
# Render each meme SVG to a 1024x538 PNG with headless Chrome (needs a fresh output name each time on this box).
cd "$(dirname "$0")/../../site/memes"
for f in *.svg; do
  n="${f%.svg}"
  printf '<!doctype html><meta charset=utf-8><style>html,body{margin:0;background:#0a0a0a}img{display:block}</style><img src="%s" width=1024 height=538>' "$f" > "/tmp/m_$n.html"
  cp "/tmp/m_$n.html" "./_m.html"
  /usr/bin/google-chrome --headless=new --no-sandbox --hide-scrollbars --window-size=1024,538 --virtual-time-budget=3000 --screenshot="$PWD/$n.png" "file://$PWD/_m.html" >/dev/null 2>&1
done
rm -f _m.html

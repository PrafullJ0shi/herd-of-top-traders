/* Meme pop-up: a small, non-blocking card that shows up now and then while browsing.
   When: on a notebook tab switch, or after the page is scrolled about 60% with the notebook open. At most one every 2 minutes and 3 per browser session.
   Order: random, with no repeat until every card has been shown (state in localStorage). Close: X, Esc or a click outside.
   "No more memes" switches it off for good (until turned back on in the footer). Nothing here talks to a server. */
const KEY = "hott.memes.v1";          // { seen: [ids], off: bool, last: ms }
const SESSION = "hott.memes.session"; // number shown in this browser session
const GAP_MS = 2 * 60 * 1000, MAX_PER_SESSION = 3, SCROLL_AT = 0.6;

const load = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const save = (s) => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* private mode: still works for this page view */ } };
const shownNow = () => { try { return +sessionStorage.getItem(SESSION) || 0; } catch { return 0; } };
const bump = () => { try { sessionStorage.setItem(SESSION, String(shownNow() + 1)); } catch { /* ignore */ } };

let cards = [], el = null, open = false, mem = { n: 0, last: 0 };

function pick(state) {
  let seen = (state.seen || []).filter((id) => cards.some((c) => c.id === id));
  if (seen.length >= cards.length) seen = [];                       // all shown: start a fresh round
  const pool = cards.filter((c) => !seen.includes(c.id));
  const c = pool[Math.floor(Math.random() * pool.length)];
  state.seen = [...seen, c.id];
  return c;
}

function close() {
  if (!el) return;
  el.classList.remove("on");
  const gone = el; el = null; open = false;
  setTimeout(() => gone.remove(), 220);
  document.removeEventListener("keydown", onKey, true);
  document.removeEventListener("pointerdown", onOutside, true);
}
const onKey = (e) => { if (e.key === "Escape") close(); };
const onOutside = (e) => { if (el && !el.contains(e.target)) close(); };

function show() {
  const st = load();
  if (st.off || open || !cards.length) return;
  const now = Date.now();
  if (shownNow() >= MAX_PER_SESSION) return;
  if (now - (Math.max(st.last || 0, mem.last)) < GAP_MS) return;
  const c = pick(st); st.last = now; mem.last = now; save(st); bump();
  open = true;
  el = document.createElement("aside");
  el.className = "meme";
  el.setAttribute("role", "complementary");
  el.setAttribute("aria-label", "A meme");
  el.innerHTML = `<button class="meme-x" type="button" aria-label="Close meme">×</button>
    <img src="${c.png}" width="1024" height="538" alt="${c.alt.replace(/"/g, "&quot;")}" decoding="async">
    <label class="meme-off"><input type="checkbox"> no more memes</label>`;
  el.querySelector(".meme-x").addEventListener("click", close);
  el.querySelector("input").addEventListener("change", (e) => { const s = load(); s.off = e.target.checked; save(s); if (e.target.checked) setTimeout(close, 350); });
  document.body.appendChild(el);
  requestAnimationFrame(() => el && el.classList.add("on"));
  document.addEventListener("keydown", onKey, true);
  document.addEventListener("pointerdown", onOutside, true);
}

let scrollArmed = true, scrollTick = 0;
function onScroll() {
  if (scrollTick) return;                                     // at most one check per animation frame
  scrollTick = requestAnimationFrame(() => { scrollTick = 0; checkScroll(); });
}
function checkScroll() {
  const h = document.documentElement.scrollHeight - innerHeight;
  if (h <= 200) return;
  const f = scrollY / h;
  if (f >= SCROLL_AT && scrollArmed) { scrollArmed = false; show(); }
  if (f < 0.3) scrollArmed = true;                                // scrolling back up re-arms it
}

export async function initMemes() {
  try {
    const r = await fetch("memes/index.json", { cache: "no-cache" });
    if (!r.ok) return;
    cards = await r.json();
  } catch { return; }
  let tabTimer = 0;                                          // debounced: rapid tab clicks give one pop-up, not a stack of timers
  document.addEventListener("herd:tab", () => { clearTimeout(tabTimer); tabTimer = setTimeout(show, 900); });
  // only while the research notebook is open: the first screens stay free of pop-ups
  addEventListener("scroll", () => { if (document.querySelector("#notebook details[open]")) onScroll(); }, { passive: true });
  // a small switch in the footer to turn them back on
  const foot = document.querySelector("footer");
  if (foot) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "meme-toggle";
    const paint = () => { b.textContent = load().off ? "memes: off (turn on)" : "memes: on (turn off)"; };
    b.addEventListener("click", () => { const s = load(); s.off = !s.off; save(s); paint(); if (s.off) close(); });
    paint(); foot.appendChild(document.createTextNode(" ")); foot.appendChild(b);
  }
}

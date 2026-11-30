/* The herd cat: an SVG cat on a small monitor (img/mascot.svg, drawn by scripts/make_mascot.py).
   The monitor shows today's meter reading per coin. The head and eyes follow the pointer or a touch; when idle the cat
   blinks, twitches an ear and glances down at the screen. Reduced motion: a still cat, no tracking. */
const box = document.getElementById("mascot");
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const WORD = { BUY: "BUY", SELL: "SELL", NEUTRAL: "WAIT" };

async function init() {
  if (!box) return;
  try { box.innerHTML = await (await fetch("img/mascot.svg")).text(); } catch { box.remove(); return; }
  screen();
  if (reduce) return;
  const head = box.querySelector(".cat-head"), pupils = [...box.querySelectorAll(".cat-pupil")];
  const ears = [...box.querySelectorAll(".cat-ear")], svg = box.querySelector("svg");
  let tx = 0, ty = 0, x = 0, y = 0, last = 0, raf = 0, visible = true, glance = false;
  const aim = (cx, cy) => {
    const r = svg.getBoundingClientRect(), hx = r.left + r.width * 0.51, hy = r.top + r.height * 0.22;
    const dx = cx - hx, dy = cy - hy, d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 320);
    tx = (dx / d) * k; ty = (dy / d) * k; glance = false; last = performance.now(); kick();
  };
  const apply = () => {
    head.style.transform = `translate(${(x * 5).toFixed(2)}px, ${(y * 3.5).toFixed(2)}px) rotate(${(x * 7).toFixed(2)}deg)`;
    pupils.forEach((p) => { p.style.transform = `translate(${(x * 3).toFixed(2)}px, ${(y * 2.4).toFixed(2)}px)`; });
  };
  const step = () => {
    raf = 0;
    x += (tx - x) * 0.14; y += (ty - y) * 0.14; apply();
    if (Math.abs(tx - x) + Math.abs(ty - y) > 0.002 && visible) raf = requestAnimationFrame(step);
  };
  const kick = () => { if (!raf && visible) raf = requestAnimationFrame(step); };
  addEventListener("pointermove", (e) => aim(e.clientX, e.clientY), { passive: true });
  addEventListener("pointerdown", (e) => aim(e.clientX, e.clientY), { passive: true });
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; if (visible) kick(); }).observe(box);
  // idle life: glance at the screen, blink, twitch an ear
  setInterval(() => {
    if (!visible || document.hidden) return;
    if (performance.now() - last > 3500) { glance = !glance; tx = glance ? 0.05 : (Math.random() - 0.5) * 0.5; ty = glance ? 0.95 : -0.1; kick(); }
  }, 2600);
  const blink = () => { box.classList.add("blink"); setTimeout(() => box.classList.remove("blink"), 170); setTimeout(blink, 2200 + Math.random() * 4200); };
  setTimeout(blink, 1800);
  const twitch = () => { const e = ears[Math.random() < 0.5 ? 0 : 1]; e.classList.add("twitch"); setTimeout(() => e.classList.remove("twitch"), 420); setTimeout(twitch, 4000 + Math.random() * 7000); };
  setTimeout(twitch, 3000);
  ty = 0.95; glance = true; kick();   // starts by looking at the screen
}

async function screen() {
  try {
    const m = await (await fetch("data/meter.json", { cache: "no-cache" })).json();
    const read = [];
    for (const c of ["HYPE", "SOL"]) {
      const r = m.coins?.[c]; if (!r) continue;
      const w = WORD[r.label] || "WAIT", t = box.querySelector(`#cs-${c}`), b = box.querySelector(`#csb-${c}`);
      t.textContent = w; t.classList.add(`cs-${w.toLowerCase()}`);
      b.setAttribute("width", String(Math.round(Math.min(1, Math.abs(r.score || 0) / 100) * 148)));
      if (w !== "WAIT") b.classList.add("hot");
      read.push(`${c} ${w}`);
    }
    box.querySelector("desc").textContent = `A grey fluffy cat sits on a small monitor showing today's calls: ${read.join(", ")}. It follows your pointer.`;
  } catch { /* the screen keeps its dots */ }
}
init();

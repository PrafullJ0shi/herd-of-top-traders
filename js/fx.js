/* Visual layer: lava logos (a small fragment shader) and the two flat charts. The band has fixed heights, so nothing moves when it fills in. */
import { startLava } from "./lava.js";
import { scatter, heat } from "./viz.js";
const band = document.getElementById("fx");
const tabsHide = () => { const live = !location.hash || location.hash === "#live"; band.hidden = !live; };
tabsHide(); document.addEventListener("herd:tab", tabsHide); addEventListener("hashchange", tabsHide);
let started = false, data = null;
const draw = () => { if (!data || band.hidden) return; scatter(document.getElementById("vizScatter"), data.nodes || []); heat(document.getElementById("vizHeat"), data.bars || []); };
async function go() {
  if (started) return; started = true;
  document.querySelectorAll(".lavabox").forEach((b) => startLava(b));
  try { data = await (await fetch("data/viz.json", { cache: "no-cache" })).json(); } catch { return; }
  draw(); new ResizeObserver(draw).observe(document.getElementById("vizScatter")); document.addEventListener("herd:tab", () => setTimeout(draw, 50));
  const m = data.meta || {}, cap = document.getElementById("vizCap");
  if (cap && m.universe) cap.textContent = `${data.nodes.length} verified and probable wallets out of ${m.universe.toLocaleString("en-US")} scanned. Each dot is one wallet; the arrow marks one above the 400% axis cap.`;
}
if ("IntersectionObserver" in window) new IntersectionObserver((e, o) => { if (e.some((x) => x.isIntersecting)) { o.disconnect(); go(); } }, { rootMargin: "300px" }).observe(band);
else go();

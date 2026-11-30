/* The two flat charts of the research notebook: wallet scatter and backtest heat table. Drawn when the notebook scrolls into view, redrawn on resize. */
import { scatter, heat } from "./viz.js";
const band = document.getElementById("fx");
let started = false, data = null;
const draw = () => { if (!data) return; scatter(document.getElementById("vizScatter"), data.nodes || []); heat(document.getElementById("vizHeat"), data.bars || []); };
async function go() {
  if (started) return; started = true;
  try { data = await (await fetch("data/viz.json", { cache: "no-cache" })).json(); } catch { return; }
  draw(); new ResizeObserver(draw).observe(document.getElementById("vizScatter"));
  const m = data.meta || {}, cap = document.getElementById("vizCap");
  if (cap && m.universe) cap.textContent = `${data.nodes.length} verified and probable wallets out of ${m.universe.toLocaleString("en-US")} scanned. Each dot is one wallet; an arrow marks one above the 400% axis cap.`;
}
if (band) { if ("IntersectionObserver" in window) new IntersectionObserver((e, o) => { if (e.some((x) => x.isIntersecting)) { o.disconnect(); go(); } }, { rootMargin: "400px" }).observe(band); else go(); }

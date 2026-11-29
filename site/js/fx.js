/* Lazy boot of the visual layer: lava logos (raw WebGL) and the 3D charts (three.js). Nothing loads until the band is near the viewport. */
import { startLava, lowEnd } from "./lava.js";
const band = document.getElementById("fx");
const tabsHide = () => { const live = !location.hash || location.hash === "#live"; band.hidden = !live; };
tabsHide(); document.addEventListener("herd:tab", tabsHide); addEventListener("hashchange", tabsHide);
let done = false;
async function go() {
  if (done) return; done = true;
  document.querySelectorAll(".lavabox").forEach((b) => startLava(b));
  const box = document.getElementById("fx3d");
  let data = null; try { data = await (await fetch("data/herd3d.json", { cache: "no-cache" })).json(); } catch { return; }
  const start = async () => { box.dataset.state = "loading"; try { await (await import("./herd3d.js")).start(box, data); box.dataset.state = "ready"; } catch (e) { box.dataset.state = "idle"; } };
  if (lowEnd()) {                                   // phones, low-end devices, reduced motion: keep the picture; opt in with the button
    const sp = box.querySelector("[data-spin]"); let loaded = false;
    box.querySelectorAll("button").forEach((b) => b.addEventListener("click", async () => { if (loaded) return; loaded = true; await start(); }, { once: false }));
    sp.textContent = "load 3D";
  } else await start();
}
if ("IntersectionObserver" in window) new IntersectionObserver((e, o) => { if (e.some((x) => x.isIntersecting)) { o.disconnect(); go(); } }, { rootMargin: "300px" }).observe(band);
else go();

/* Two 3D charts with three.js (vendor/three-lite.js, about 126 KB gzipped, loaded only when the panel scrolls into view):
   1. Herd cloud: each verified (green) or probable (blue) trader is a node. x = log equity, y = 30-day ROI, z = human probability, size = ROI.
   2. Backtest bars: out-of-sample return per variant (rows) and coin/timeframe cell (columns); green up, red down; n shown on hover.
   Drag to rotate. Reduced motion, phones and low-end devices keep the static picture until the reader presses "spin it". */
import { lowEnd } from "./lava.js";
const GREEN = 0x26743B, RED = 0xC8321E, BLUE = 0x2B4FB8, INK = 0x23201B, HAIR = 0xB9AF98;
let T = null;

export async function start(box, data) {
  const stage = box.querySelector(".stage"), tip = box.querySelector(".tip3d");
  T = T || await import("../vendor/three-lite.js");
  const w = () => stage.clientWidth, h = () => stage.clientHeight;
  const r = new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: false });
  r.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5)); r.setSize(w(), h()); r.domElement.className = "cv3d"; r.domElement.setAttribute("aria-hidden", "true");
  const scene = new T.Scene(), cam = new T.PerspectiveCamera(42, w() / h(), 0.1, 100);
  const grp = new T.Group(); scene.add(grp);
  scene.add(new T.AmbientLight(0xffffff, 0.85)); const dl = new T.DirectionalLight(0xffffff, 0.6); dl.position.set(3, 6, 4); scene.add(dl);
  const pickables = [];
  const line = (a, b, c = HAIR) => { const g = new T.BufferGeometry(); g.setAttribute("position", new T.Float32BufferAttribute([...a, ...b], 3)); return new T.LineSegments(g, new T.LineBasicMaterial({ color: c })); };
  const mode = { v: "cloud" };
  const build = (m) => {
    while (grp.children.length) grp.remove(grp.children[0]); pickables.length = 0;
    if (m === "cloud") {
      const ns = data.nodes || [];
      const lg = (v) => Math.log10(Math.max(v, 1));
      const xs = ns.map((n) => lg(n.eq)), x0 = Math.min(...xs, 3), x1 = Math.max(...xs, 6);
      const rc = (v) => Math.sqrt(Math.min(Math.max(v, 0), 25));
      const ymax = Math.max(...ns.map((n) => rc(n.roi)), 1);
      for (const n of ns) {
        const x = ((lg(n.eq) - x0) / (x1 - x0) - 0.5) * 6, y = (rc(n.roi) / ymax - 0.1) * 3, z = ((n.hp == null ? 0.7 : n.hp) - 0.7) / 0.3 * 2.4 - 0.2;
        const m1 = new T.Mesh(new T.SphereGeometry(0.06 + 0.2 * rc(n.roi) / ymax, 14, 10), new T.MeshLambertMaterial({ color: n.t === "V" ? GREEN : BLUE }));
        m1.position.set(x, y, z); m1.userData = n; grp.add(m1); pickables.push(m1);
        grp.add(line([x, y, z], [x, -0.3, z], HAIR));
      }
      for (let i = 0; i <= 6; i++) { grp.add(line([-3 + i, -0.3, -2.6], [-3 + i, -0.3, 2.6])); }
      for (let i = 0; i <= 4; i++) { grp.add(line([-3, -0.3, -2.6 + i * 1.3], [3, -0.3, -2.6 + i * 1.3])); }
      grp.add(line([-3, -0.3, -2.6], [-3, 3, -2.6], INK));
    } else {
      const bs = data.bars || [], vs = [...new Set(bs.map((b) => b.v))], cs = [...new Set(bs.map((b) => b.c))];
      const mx = Math.max(...bs.map((b) => Math.abs(b.ret)), 0.1);
      for (const b of bs) {
        const x = (cs.indexOf(b.c) - (cs.length - 1) / 2) * 0.7, z = (vs.indexOf(b.v) - (vs.length - 1) / 2) * 0.9, hh = Math.max(Math.abs(b.ret) / mx * 2.6, 0.03);
        const m1 = new T.Mesh(new T.BoxGeometry(0.5, hh, 0.6), new T.MeshLambertMaterial({ color: b.ret >= 0 ? GREEN : RED }));
        m1.position.set(x, b.ret >= 0 ? hh / 2 : -hh / 2, z); m1.userData = b; grp.add(m1); pickables.push(m1);
      }
      const gx = (cs.length) * 0.35 + 0.2, gz = vs.length * 0.45 + 0.2;
      for (let i = 0; i <= vs.length; i++) grp.add(line([-gx, 0, (i - vs.length / 2) * 0.9], [gx, 0, (i - vs.length / 2) * 0.9]));
      for (let i = 0; i <= cs.length; i++) grp.add(line([(i - cs.length / 2) * 0.7, 0, -gz], [(i - cs.length / 2) * 0.7, 0, gz]));
      data._axes = { vs, cs };
    }
    box.dataset.mode = m;
  };
  let yaw = 0.6, pitch = 0.42, dist = 9, spin = !lowEnd(), drag = null, need = true, vis = true, raf = 0;
  const place = () => { dist = box.dataset.mode === "bars" ? 12.5 : 9; cam.position.set(Math.sin(yaw) * Math.cos(pitch) * dist, Math.sin(pitch) * dist + 1, Math.cos(yaw) * Math.cos(pitch) * dist); cam.lookAt(0, 1, 0); };
  const render = () => { place(); r.render(scene, cam); need = false; };
  const loop = () => { raf = 0; if (!vis || document.hidden) return; if (spin && !drag) { yaw += 0.0035; need = true; } if (need) render(); raf = requestAnimationFrame(loop); };
  const kick = () => { need = true; if (!raf) raf = requestAnimationFrame(loop); };
  stage.appendChild(r.domElement); build("cloud"); render(); box.classList.add("live");
  r.domElement.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY }; r.domElement.setPointerCapture(e.pointerId); });
  r.domElement.addEventListener("pointermove", (e) => {
    if (drag) { yaw -= (e.clientX - drag.x) * 0.008; pitch = Math.min(1.3, Math.max(0.05, pitch + (e.clientY - drag.y) * 0.006)); drag = { x: e.clientX, y: e.clientY }; kick(); }
    else if (tip) {                                    // hover read-out
      const rc = new T.Raycaster(), p = new T.Vector2(); const b = r.domElement.getBoundingClientRect();
      p.set(((e.clientX - b.left) / b.width) * 2 - 1, -((e.clientY - b.top) / b.height) * 2 + 1); rc.setFromCamera(p, cam);
      const hit = rc.intersectObjects(pickables, false)[0];
      if (hit) { const d = hit.object.userData;
        tip.textContent = d.a ? `${d.a}  ${d.t === "V" ? "verified" : "probable"}  30d ROI ${(d.roi * 100).toFixed(0)}%  equity $${d.eq.toLocaleString("en-US")}` : `${d.v}, ${d.c.replace("|", " ")}: ${(d.ret * 100).toFixed(0)}% on ${d.n} out-of-sample trades (tiny sample)`; tip.hidden = false; }
      else tip.hidden = true;
    }
  });
  const up = () => { drag = null; }; r.domElement.addEventListener("pointerup", up); r.domElement.addEventListener("pointercancel", up);
  new IntersectionObserver((e) => { vis = e[0].isIntersecting; if (vis) kick(); }).observe(box);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) kick(); });
  new ResizeObserver(() => { r.setSize(w(), h()); cam.aspect = w() / h(); cam.updateProjectionMatrix(); kick(); }).observe(stage);
  box.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
    mode.v = b.dataset.mode; build(mode.v); box.querySelectorAll("[data-mode]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    box.querySelector(".axes3d").textContent = mode.v === "cloud"
      ? "x: equity (log), y: 30-day ROI, z: human probability. Bigger node, bigger ROI. Yes, size matters."
      : `Rows, back to front: ${(data._axes.vs || []).join(", ")}. Columns: ${(data._axes.cs || []).join(", ")}. Out-of-sample return, after costs.`;
    kick();
  }));
  const sp = box.querySelector("[data-spin]"); if (sp) sp.addEventListener("click", () => { spin = !spin; sp.setAttribute("aria-pressed", String(spin)); sp.textContent = spin ? "pause" : "spin it"; kick(); });
  if (sp) { sp.setAttribute("aria-pressed", String(spin)); sp.textContent = spin ? "pause" : "spin it"; }
  kick();
}

/* Hero: the herd of real traders as a live 3D particle field (three.js, vendored).
   One dot per real trader. The ones holding the chosen coin leave the globe: shorts gather on the left, longs on the right.
   Counts come from data/universe.json and data/signals_now.json. Reduced motion gets one still frame; the loop pauses off screen. */
import * as THREE from "../vendor/three.module.min.js";
import { startLava } from "./lava.js";

const cv = document.getElementById("herd3d"), hero = document.getElementById("hero"), key = document.getElementById("herdkey");
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const fmt = (n) => Math.round(n).toLocaleString("en-US");
const get = (f) => fetch(`data/${f}.json`, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(f))));

document.querySelectorAll(".lavabox").forEach((b) => { try { startLava(b); } catch { /* the poster stays */ } });

function rngOf(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

async function main() {
  let u, sn;
  try { [u, sn] = await Promise.all([get("universe"), get("signals_now")]); } catch { key.textContent = "The herd data could not be loaded."; return; }
  const N = Math.max(50, Math.min(4000, u.real_humans_total || 1204));
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: false, alpha: true, powerPreference: "high-performance" }); } catch { cv.remove(); }
  const coins = sn.coins || {};
  const describe = (coin) => {
    const v = coins[coin]?.verified || {}, p = coins[coin]?.persistent || {};
    const lean = !p.voters ? "no holders" : p.p_long >= 0.7 ? `long lean (${Math.round(p.p_long * 100)}% long)` : p.p_long <= 0.3 ? `short lean (${Math.round((1 - p.p_long) * 100)}% short)` : `no lean (${Math.round(p.p_long * 100)}% long)`;
    return `${coin}: ${v.short ?? 0} short and ${v.long ?? 0} long among ${fmt(v.tier_total ?? 0)} tracked real traders. Persistent traders: ${lean}. Read ${sn.built_at_ist}.`;
  };
  let coin = "HYPE";
  key.textContent = describe(coin);
  if (!renderer) return wire(() => { key.textContent = describe(coin); });

  const dpr = Math.min(devicePixelRatio || 1, matchMedia("(pointer: coarse)").matches ? 1.5 : 2);
  renderer.setPixelRatio(dpr);
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
  cam.position.set(0, 0.4, 11);

  // base positions: a fibonacci sphere with a little jitter; cluster offsets: a small ball per side
  const r = rngOf(7), base = new Float32Array(N * 3), off = new Float32Array(N * 3), mix = new Float32Array(N), role = new Float32Array(N), seed = new Float32Array(N);
  const g = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < N; i++) {
    const y = 1 - (i / (N - 1)) * 2, rad = Math.sqrt(1 - y * y), th = g * i, R = 3.1 + (r() - 0.5) * 0.35;
    base.set([Math.cos(th) * rad * R, y * R, Math.sin(th) * rad * R], i * 3);
    let x, yy, z; do { x = r() * 2 - 1; yy = r() * 2 - 1; z = r() * 2 - 1; } while (x * x + yy * yy + z * z > 1);
    off.set([x, yy, z], i * 3); seed[i] = r();
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(base, 3));
  geo.setAttribute("aOff", new THREE.BufferAttribute(off, 3));
  geo.setAttribute("aMix", new THREE.BufferAttribute(mix, 1));
  geo.setAttribute("aRole", new THREE.BufferAttribute(role, 1));
  geo.setAttribute("aSeed", new THREE.BufferAttribute(seed, 1));
  const uni = { uTime: { value: 0 }, uSize: { value: 5.0 * dpr }, uR: { value: 1.0 }, uSide: { value: 4.6 }, uC: { value: 1.0 } };
  const mat = new THREE.ShaderMaterial({
    uniforms: uni, transparent: true, depthWrite: false, blending: THREE.NormalBlending,
    vertexShader: `attribute vec3 aOff; attribute float aMix; attribute float aRole; attribute float aSeed;
      uniform float uTime; uniform float uSize; uniform float uR; uniform float uSide; uniform float uC; varying float vMix; varying float vRole; varying float vDepth;
      vec3 rotY(vec3 p, float a){ float c=cos(a), s=sin(a); return vec3(c*p.x+s*p.z, p.y, -s*p.x+c*p.z); }
      void main(){
        vec3 g = rotY(position*uR, uTime*0.06);
        float side = aRole > 1.5 ? 1.0 : -1.0;                       // role 2 = long (right), role 1 = short (left)
        vec3 c = vec3(side*uSide, 0.0, 0.6) + rotY(aOff*uC, uTime*0.25 + aSeed*6.28) ;
        c.y += sin(uTime*0.9 + aSeed*12.0)*0.12;
        vec3 p = mix(g, c, smoothstep(0.0, 1.0, aMix));
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        vMix = aMix; vRole = aRole; vDepth = clamp((-mv.z - 6.0)/9.0, 0.0, 1.0);
        gl_PointSize = uSize * mix(0.7, 1.35, aMix) * (10.0 / -mv.z);
      }`,
    fragmentShader: `varying float vMix; varying float vRole; varying float vDepth;
      void main(){
        vec2 q = gl_PointCoord - 0.5; float d = length(q); if (d > 0.5) discard;
        float a = smoothstep(0.5, 0.18, d);
        vec3 neutral = vec3(0.55, 0.52, 0.58);
        vec3 col = vRole > 1.5 ? vec3(0.953, 0.933, 0.894) : vec3(0.886, 0.282, 0.431);
        vec3 c = mix(neutral, col, vMix);
        float alpha = a * mix(mix(0.95, 0.4, vDepth), 1.0, vMix);
        gl_FragColor = vec4(c, alpha);
      }`,
  });
  const pts = new THREE.Points(geo, mat);
  scene.add(pts);
  // a faint equator ring for depth
  const ring = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(Array.from({ length: 128 }, (_, i) => new THREE.Vector3(Math.cos(i / 128 * 6.283) * 3.9, 0, Math.sin(i / 128 * 6.283) * 3.9))), new THREE.LineBasicMaterial({ color: 0x5e5a62, transparent: true, opacity: 0.35 }));
  ring.rotation.x = 0.32; scene.add(ring);

  // roles for a coin: the first L dots long, the next S short (a stable, seeded order)
  const order = Array.from({ length: N }, (_, i) => i).sort((a, b) => seed[a] - seed[b]);
  const target = new Float32Array(N), delay = new Float32Array(N);
  const assign = (c) => {
    const v = coins[c]?.verified || {}, L = Math.min(v.long || 0, N), S = Math.min(v.short || 0, N - L);
    for (let k = 0; k < N; k++) {
      const i = order[k], nr = k < L ? 2 : k < L + S ? 1 : 0;
      if (nr && role[i] !== nr && mix[i] > 0.01) { target[i] = 0; delay[i] = 0; continue; }   // fly back first, then out
      if (nr) role[i] = nr;
      target[i] = nr ? 1 : 0; delay[i] = seed[i] * 0.6;
    }
    geo.attributes.aRole.needsUpdate = true;
    pending = c;
  };
  let pending = null;

  let cx = 0, cy = 0, z0 = 11;
  const size = () => {
    const w = hero.clientWidth, h = hero.clientHeight, wide = w > 900;
    renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix();
    // wide screens: the herd sits right of the headline; narrow screens: it fills the top, behind the title
    z0 = wide ? 11 : 13; cx = wide ? 2.7 : 0; cy = wide ? 0.9 : 2.6;
    uni.uR.value = wide ? 0.66 : 0.36; uni.uSide.value = wide ? 2.95 : 1.5; uni.uC.value = wide ? 0.9 : 0.42;
    pts.position.set(cx, cy, 0); ring.position.set(cx, cy, 0); ring.scale.setScalar(uni.uR.value);
  };
  size(); addEventListener("resize", size);

  let mx = 0, my = 0, px = 0, py = 0, visible = true, t0 = performance.now(), last = t0, since = 0;
  addEventListener("pointermove", (e) => { mx = e.clientX / innerWidth - 0.5; my = e.clientY / innerHeight - 0.5; }, { passive: true });
  const frame = (now) => {
    const dt = Math.min(0.05, (now - last) / 1000); last = now; since += dt;
    uni.uTime.value = (now - t0) / 1000;
    let moving = false;
    for (let i = 0; i < N; i++) {
      if (since < delay[i]) { moving = true; continue; }
      const d = target[i] - mix[i];
      if (Math.abs(d) > 0.002) { mix[i] += d * Math.min(1, dt * 2.6); moving = true; } else mix[i] = target[i];
    }
    if (!moving && pending) {                                   // second pass: dots that had to fly back now go out with their new role
      let again = false;
      const v = coins[pending]?.verified || {}, L = Math.min(v.long || 0, N), S = Math.min(v.short || 0, N - L);
      for (let k = 0; k < L + S; k++) { const i = order[k], nr = k < L ? 2 : 1; if (target[i] === 0) { role[i] = nr; target[i] = 1; delay[i] = 0; again = true; } }
      if (again) { geo.attributes.aRole.needsUpdate = true; since = 0; }
      pending = null;
    }
    geo.attributes.aMix.needsUpdate = true;
    px += (mx - px) * 0.04; py += (my - py) * 0.04;
    const sc = Math.min(1, scrollY / innerHeight);
    cam.position.set(px * 1.6, 0.4 - py * 1.0 + sc * 1.5, z0 + sc * 2); cam.lookAt(0, sc * 0.8, 0);
    pts.rotation.z = px * 0.05;
    renderer.render(scene, cam);
    if (visible && !reduce && !document.hidden) requestAnimationFrame(frame);
  };
  const kick = () => { last = performance.now(); requestAnimationFrame(frame); };
  const still = () => { for (let i = 0; i < N; i++) mix[i] = target[i]; geo.attributes.aMix.needsUpdate = true; renderer.render(scene, cam); };

  assign(coin);
  if (reduce) { // no motion: settle instantly and draw once
    const v = coins[coin]?.verified || {}; const L = Math.min(v.long || 0, N), S = Math.min(v.short || 0, N - L);
    for (let k = 0; k < N; k++) { const i = order[k]; role[i] = k < L ? 2 : k < L + S ? 1 : 0; target[i] = role[i] ? 1 : 0; }
    geo.attributes.aRole.needsUpdate = true; pending = null; still();
  } else {
    new IntersectionObserver((es) => { const v = es[0].isIntersecting; if (v && !visible) { visible = true; kick(); } visible = v; }).observe(hero);
    document.addEventListener("visibilitychange", () => { if (!document.hidden && visible) kick(); });
    kick();
  }
  wire((c) => {
    coin = c; key.textContent = describe(c);
    if (reduce) { const v = coins[c]?.verified || {}; const L = Math.min(v.long || 0, N), S = Math.min(v.short || 0, N - L); for (let k = 0; k < N; k++) { const i = order[k]; role[i] = k < L ? 2 : k < L + S ? 1 : 0; target[i] = role[i] ? 1 : 0; } geo.attributes.aRole.needsUpdate = true; still(); }
    else { since = 0; assign(c); }
  });
}
function wire(onPick) {
  const btns = [...document.querySelectorAll(".coinbtn")];
  btns.forEach((b) => b.addEventListener("click", () => { btns.forEach((x) => x.setAttribute("aria-pressed", String(x === b))); onPick(b.dataset.coin); }));
}
main();

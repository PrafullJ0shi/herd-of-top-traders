/* Crayon furniture drawn in code: filters, underline, circle, highlighter, ticks.
   Everything is seeded, so the marks are identical on every load. */
export const C = { ink: "#23201B", green: "#26743B", red: "#C8321E", blue: "#2B4FB8", yellow: "#E3A900", hair: "#B9AF98", muted: "#56503F" };

export function rng(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
let uid = 0;
export function nextId(p) { uid += 1; return `${p}${uid}`; }

/* a crayon filter whose region covers an svg of w x h user units */
export function crayonFilter(id, w, h, { warp = 2.6, grain = 0.85, seed = 3 } = {}) {
  return `<filter id="${id}" filterUnits="userSpaceOnUse" x="-12" y="-12" width="${w + 24}" height="${h + 24}" color-interpolation-filters="sRGB">
<feTurbulence type="fractalNoise" baseFrequency="0.07" numOctaves="2" seed="${seed}" result="w"/>
<feDisplacementMap in="SourceGraphic" in2="w" scale="${warp}" xChannelSelector="R" yChannelSelector="G" result="d"/>
<feTurbulence type="fractalNoise" baseFrequency="${grain}" numOctaves="2" seed="${seed + 5}" result="g"/>
<feColorMatrix in="g" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.3 2.0" result="s"/>
<feComposite in="d" in2="s" operator="in"/></filter>`;
}

const f1 = (n) => Math.round(n * 10) / 10;

/* wobbly polyline through points, as a smooth path */
function smooth(pts) {
  let d = `M${f1(pts[0][0])},${f1(pts[0][1])}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i][0] + pts[i + 1][0]) / 2, my = (pts[i][1] + pts[i + 1][1]) / 2;
    d += ` Q${f1(pts[i][0])},${f1(pts[i][1])} ${f1(mx)},${f1(my)}`;
  }
  const l = pts[pts.length - 1];
  return d + ` L${f1(l[0])},${f1(l[1])}`;
}

/* hand-drawn double underline, as an svg string sized w x h */
export function underline(w, h, color, seed = 1) {
  const r = rng(seed), id = nextId("u");
  const wob = (y0) => { const pts = []; const n = Math.max(4, Math.round(w / 40)); for (let i = 0; i <= n; i++) pts.push([4 + (w - 8) * i / n + (r() - .5) * 4, y0 + (r() - .5) * h * 0.28]); return smooth(pts); };
  return `<svg class="ul" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><defs>${crayonFilter(id, w, h, { seed: seed % 40 + 1 })}</defs>
<g filter="url(#${id})" fill="none" stroke="${color}" stroke-width="3.2" stroke-linecap="round" vector-effect="non-scaling-stroke"><path d="${wob(h * 0.32)}" vector-effect="non-scaling-stroke"/><path d="${wob(h * 0.72)}" vector-effect="non-scaling-stroke"/></g></svg>`;
}

/* loose circle that overshoots its start, around an w x h box */
export function circle(w, h, color, seed = 2) {
  const r = rng(seed), id = nextId("c");
  const cx = w / 2, cy = h / 2, rx = w / 2 - 4, ry = h / 2 - 4, pts = [];
  const a0 = -2.4 + r() * .5, turns = 1.12;
  for (let i = 0; i <= 28; i++) {
    const a = a0 + (i / 28) * turns * Math.PI * 2, k = 1 + (i / 28) * 0.05 + (r() - .5) * 0.05;
    pts.push([cx + Math.cos(a) * rx * k, cy + Math.sin(a) * ry * k]);
  }
  return `<svg class="hl" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><defs>${crayonFilter(id, w, h, { seed: seed % 40 + 1 })}</defs>
<path d="${smooth(pts)}" filter="url(#${id})" fill="none" stroke="${color}" stroke-width="3.4" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>`;
}

/* rough yellow highlighter block, drawn as a slightly uneven polygon */
export function highlighter(w, h, seed = 5) {
  const r = rng(seed), id = nextId("y");
  const j = () => (r() - .5) * 5;
  const p = [[3 + j(), 4 + j()], [w * .5 + j(), 2 + j()], [w - 3 + j(), 5 + j()], [w - 2 + j(), h - 4 + j()], [w * .5 + j(), h - 2 + j()], [3 + j(), h - 5 + j()]];
  return `<svg class="hl" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><defs>${crayonFilter(id, w, h, { warp: 3.5, grain: 0.9, seed: seed % 40 + 1 })}</defs>
<polygon points="${p.map((q) => q.map(f1).join(",")).join(" ")}" fill="${C.yellow}" filter="url(#${id})" opacity="0.9"/></svg>`;
}

const HAND_DIMS = {"h-cohorts-ink":[954,145],"tab-edge-ink":[560,169],"bt-prof-s-green":[1742,187],"bt-mixed-blue":[381,116],"tab-track-ink":[599,139],"w-none-ink":[531,154],"masthead-blue":[1072,158],"c-hodl-ink":[566,185],"h-quality-ink":[780,146],"v-follow-green":[473,114],"v-long-green":[349,117],"tab-backtest-ink":[435,134],"h-pick-ink":[707,166],"err-red":[1143,181],"h-source-ink":[1393,160],"c-lookahead-red":[792,168],"h-wrong-ink":[985,197],"v-short-red":[351,118],"h-lag-ink":[1069,172],"h-risk-red":[1562,183],"c-ape-green":[314,143],"tab-strategy-blue":[494,199],"h-roi-ink":[1515,205],"v-follow-s-green":[1738,201],"coin-sol-blue":[157,112],"h-baselines-ink":[758,132],"h-why-ink":[1788,206],"tab-method-blue":[364,139],"coin-hype-ink":[195,115],"bt-thin-s-ink":[1547,197],"h-ml-ink":[1401,163],"s-neutral-blue":[1506,174],"tab-strategy-ink":[494,199],"w-printed-green":[358,148],"w-alive-green":[290,127],"stale-red":[1117,168],"tab-live-ink":[209,120],"w-meh-ink":[240,127],"h-comb-ink":[1028,189],"h-booking-ink":[667,186],"v-fade-red":[389,118],"tab-backtest-blue":[435,134],"err-s-ink":[1198,178],"c-fade-red":[688,136],"tab-edge-blue":[560,169],"w-cooked-red":[337,138],"nfa-foot-red":[1986,184],"h-playbook-ink":[1606,204],"bt-mixed-s-blue":[1915,166],"h-regime-ink":[713,181],"h-results-ink":[1219,165],"h-now-ink":[1307,185],"c-be-blue":[444,141],"h-ch13-ink":[506,146],"bt-notprof-red":[557,118],"h-calib-ink":[1159,153],"h-bias-ink":[1156,180],"s-long-green":[1365,179],"h-moved-ink":[876,138],"c-follow-green":[768,144],"a-nothing-blue":[510,172],"h-ignore-red":[1434,202],"v-nothing-blue":[424,115],"c-lev-red":[689,185],"w-thin-blue":[773,200],"h-jlock-ink":[1071,161],"h-states-ink":[1109,170],"h-v2-ink":[1312,170],"bt-thin-green":[746,120],"bt-prof-green":[406,116],"w-rekt-red":[179,112],"a-fade-red":[254,132],"c-honest-green":[705,144],"masthead-ink":[1072,158],"coin-hype-blue":[195,115],"tag-ink":[1851,166],"s-thin-ink":[1367,176],"c-coin-ink":[354,138],"v-fade-s-red":[1871,195],"h-curves-ink":[881,189],"h-edge-intro-ink":[1250,191],"c-sl-red":[403,156],"c-hundred-ink":[537,127],"h-todaycall-ink":[757,193],"bt-notprof-s-red":[891,142],"h-rules-ink":[530,158],"c-liq-red":[470,176],"h-meter-ink":[709,165],"h-hurdle-ink":[1356,191],"c-flip-ink":[872,160],"tab-track-blue":[599,139],"h-robust-ink":[802,174],"a-follow-green":[313,145],"tab-method-ink":[364,139],"h-noedge-ink":[858,164],"coin-sol-ink":[157,112],"v-thin-ink":[522,117],"h-call-ink":[373,117],"h-cleanraw-ink":[1384,172],"h-herd-ink":[1034,181],"c-tp-green":[523,152],"h-examples-ink":[1750,177],"h-select-ink":[1226,195],"h-track-ink":[599,139],"h-nfa-red":[920,151],"s-short-red":[1390,207],"v-neutral-blue":[713,118],"h-predict-ink":[1458,181],"c-trail-blue":[372,123],"h-long-ink":[969,180],"h-credits-ink":[1239,148],"v-nothing-s-blue":[1344,183],"h-variants-ink":[803,146],"tab-live-blue":[209,120],"empty-ink":[863,183],"h-window-ink":[791,135],"h-flow-ink":[735,158],"h-verdict-ink":[510,154],"c-winner-green":[351,120],"c-time-ink":[486,160],"h-kelly-ink":[705,142]};   // intrinsic viewBox sizes, so the img gets its aspect ratio before the SVG loads (no layout shift)
export function hand(id, colour, alt, cls = "") {
  const d = HAND_DIMS[`${id}-${colour}`], wh = d ? ` width="${d[0]}" height="${d[1]}"` : "";
  return `<img class="hand ${cls}" src="hand/${id}-${colour}.svg"${wh} alt="${alt.replace(/"/g, "&quot;")}">`;
}

/* Molten-lava SOL and HYPE logos: a small fragment shader (no library). The logo shape is drawn on a 2D canvas, used as a mask,
   and filled with flowing noise in a red-to-yellow lava ramp; a blurred copy of the mask is the soft aura.
   Reduced motion, phones and low-end devices get one still frame (or the static SVG poster when the shader cannot run). */
const LOGOS = {
  hype: { vb: 144, fill: ["M144 71.6991C144 119.306 114.866 134.582 99.5156 120.98C86.8804 109.889 83.1211 86.4521 64.116 84.0456C39.9942 81.0113 37.9057 113.133 22.0334 113.133C3.5504 113.133 0 86.2428 0 72.4315C0 58.3063 3.96809 39.0542 19.736 39.0542C38.1146 39.0542 39.1588 66.5722 62.132 65.1073C85.0007 63.5379 85.4184 34.8689 100.247 22.6271C113.195 12.0593 144 23.4641 144 71.6991Z"] },
  sol: { vb: 148, fill: ["M44.8098 91.1367C45.3227 90.6208 46.0279 90.3199 46.7759 90.3199H114.607C115.846 90.3199 116.466 91.8245 115.59 92.7058L102.19 106.183C101.677 106.699 100.972 107 100.224 107H32.3934C31.1539 107 30.5342 105.495 31.4104 104.614L44.8098 91.1367Z",
    "M44.8098 40.8168C45.3441 40.3009 46.0493 40 46.7759 40H114.607C115.846 40 116.466 41.5047 115.59 42.3859L102.19 55.8633C101.677 56.3792 100.972 56.6801 100.224 56.6801H32.3934C31.1539 56.6801 30.5342 55.1755 31.4104 54.2942L44.8098 40.8168Z",
    "M102.19 65.8155C101.677 65.2996 100.972 64.9987 100.224 64.9987H32.3934C31.1539 64.9987 30.5342 66.5034 31.4104 67.3847L44.8098 80.862C45.3227 81.3779 46.0279 81.6789 46.7759 81.6789H114.607C115.846 81.6789 116.466 80.1742 115.59 79.2929L102.19 65.8155Z"] },
};
const N = 256;
function maskCanvas(def, blur) {
  const c = document.createElement("canvas"); c.width = c.height = N;
  const x = c.getContext("2d"); const k = N / def.vb * 0.62, off = N * 0.19;
  x.translate(off, off); x.scale(k, k);
  if (blur) x.filter = `blur(${blur}px)`;
  x.fillStyle = "#fff"; for (const d of def.fill) x.fill(new Path2D(d));
  return c;
}
const VS = "attribute vec2 p;varying vec2 uv;void main(){uv=p*.5+.5;gl_Position=vec4(p,0.,1.);}";
const FS = `precision mediump float;varying vec2 uv;uniform sampler2D m,a;uniform float t;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float v=0.,s=.5;for(int i=0;i<5;i++){v+=s*n(p);p=p*2.03+vec2(1.7,9.2);s*=.5;}return v;}
vec3 ramp(float v){vec3 c=mix(vec3(.12,.01,.04),vec3(.64,.07,.23),smoothstep(.15,.45,v));c=mix(c,vec3(.92,.32,.45),smoothstep(.4,.7,v));return mix(c,vec3(1.,.88,.9),smoothstep(.72,.95,v));}
void main(){vec2 q=vec2(uv.x,1.-uv.y);float mk=texture2D(m,q).a,au=texture2D(a,q).a;
 vec2 w=q*4.;float f=fbm(w+vec2(t*.05,-t*.08)+1.6*vec2(fbm(w+t*.07),fbm(w-t*.06+4.)));
 float crack=smoothstep(.015,.05,abs(f-.5));float v=clamp(f*1.45+.08+.12*sin(t*.6+f*6.),0.,1.);
 vec3 lava=mix(vec3(.36,.03,.12),ramp(v),crack);
 float pulse=.82+.18*sin(t*.9);float ag=pow(au,.8);vec3 aura=vec3(.88,.2,.36)*ag*pulse;
 float al=clamp(mk+ag*.85*pulse,0.,1.);vec3 col=mix(aura,lava,mk);gl_FragColor=vec4(col*al,al);}`;

export function lowEnd() {
  const m = matchMedia;
  return m("(prefers-reduced-motion: reduce)").matches || (navigator.hardwareConcurrency || 8) <= 4 || (navigator.deviceMemory || 8) <= 2 || (m("(pointer: coarse)").matches && innerWidth < 700);
}
export function startLava(box) {
  const def = LOGOS[box.dataset.logo]; if (!def) return;
  const cv = document.createElement("canvas"); cv.width = cv.height = 320; cv.className = "lavacv"; cv.setAttribute("aria-hidden", "true");
  const gl = cv.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false });
  if (!gl) return;                                   // the SVG poster stays
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); return o; };
  const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr);
  if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) return;
  gl.useProgram(pr);
  const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(pr, "p"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const tex = (unit, canvas, name) => { const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, canvas);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.uniform1i(gl.getUniformLocation(pr, name), unit); };
  tex(0, maskCanvas(def, 0), "m"); tex(1, maskCanvas(def, 20), "a");
  const ut = gl.getUniformLocation(pr, "t");
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.viewport(0, 0, cv.width, cv.height);
  const draw = (t) => { gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.uniform1f(ut, t); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); };
  draw(box.dataset.logo === "sol" ? 7 : 3);
  box.appendChild(cv); box.classList.add("live");
  if (lowEnd()) return;                              // one still frame
  let raf = 0, vis = true; const t0 = performance.now();
  const loop = () => { raf = 0; if (!vis || document.hidden) return; draw(7 + (performance.now() - t0) / 1000); raf = requestAnimationFrame(loop); };
  new IntersectionObserver((e) => { vis = e[0].isIntersecting; if (vis && !raf) raf = requestAnimationFrame(loop); }).observe(box);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && vis && !raf) raf = requestAnimationFrame(loop); });
  raf = requestAnimationFrame(loop);
}

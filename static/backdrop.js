/* Minimal DarkVeil + AudioThreads WebGL2 backdrop (inspired by React Bits DarkVeil & Threads) */
(function () {
  const VERTEX = `#version 300 es
void main() {
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

  const FRAGMENT = `#version 300 es
precision highp float;

uniform vec2 uRes;
uniform float uTime;
uniform vec2 uMouse;
uniform float uHover;
uniform float uEnergy;
uniform vec3 uPrimary;
uniform vec3 uSecondary;
uniform vec3 uAccent;
out vec4 outColor;

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
    mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x),
    f.y
  );
}

float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
  for (int i = 0; i < 4; i++) {
    v += a * noise(p);
    p = rot * p * 2.02;
    a *= 0.5;
  }
  return v;
}

void main() {
  vec2 uv = gl_FragCoord.xy / max(uRes, vec2(1.0));
  float aspect = uRes.x / max(uRes.y, 1.0);
  vec2 p = (uv - 0.5) * vec2(aspect, 1.0);
  vec2 mp = (uMouse - 0.5) * vec2(aspect, 1.0);

  // Subtle cursor gravitational bend
  vec2 dMouse = p - mp;
  float distM = length(dMouse);
  float cursorPull = exp(-distM * distM * 5.0) * uHover;
  vec2 warped = p - dMouse * cursorPull * 0.14;

  // 1. Silky DarkVeil atmospheric folds
  float t = uTime * 0.18;
  float q = fbm(warped * 1.4 + vec2(t, -t * 0.6));
  float r = fbm(warped * 1.8 + vec2(q * 1.6 - t * 0.4, q * 1.2 + t * 0.3));
  float veil = smoothstep(0.18, 0.88, r);
  float fold = pow(sin(r * 3.14159) * 0.5 + 0.5, 2.2);

  vec3 base = vec3(0.028, 0.036, 0.058); // Deep obsidian oklch ~0.13
  vec3 col = base;
  col += uPrimary * veil * 0.28;
  col += uSecondary * fold * 0.18;
  col += uAccent * cursorPull * 0.08;

  // 2. Minimal luminous Audio Threads (12 delicate wave lines)
  float threadSum = 0.0;
  float threadAccent = 0.0;
  float ampBoost = 1.0 + uEnergy * 0.65;
  for (int i = 0; i < 12; i++) {
    float fi = float(i);
    float normI = fi / 11.0;
    float baseY = (normI - 0.5) * 0.72;
    float freq = 2.1 + fi * 0.28;
    float speed = (0.38 + normI * 0.35) * (mod(fi, 2.0) < 0.5 ? 1.0 : -1.0);
    float envelope = exp(-warped.x * warped.x * 1.35);
    float wave = sin(warped.x * freq + uTime * speed + fi * 1.3) * 0.045 * ampBoost * envelope;
    wave += cos(warped.x * freq * 1.9 - uTime * speed * 0.7 + fi) * 0.018 * ampBoost * envelope;
    // Part threads softly around cursor
    wave += (warped.y - baseY) * cursorPull * 0.18;

    float d = abs(warped.y - (baseY + wave));
    float thickness = mix(0.0018, 0.0032, sin(normI * 3.14159));
    float line = smoothstep(thickness, 0.0, d) * (0.28 + 0.45 * envelope);
    float glow = exp(-d * 48.0) * 0.09 * envelope;
    threadSum += line + glow;
    threadAccent += (line * 0.7 + glow) * normI;
  }

  vec3 threadCol = mix(uPrimary, uAccent, clamp(threadAccent / max(threadSum, 0.001), 0.0, 1.0));
  col += threadCol * threadSum * (0.42 + uEnergy * 0.25);

  // Soft vignette & ultra-fine film grain (eliminates gradient banding)
  float vig = 1.0 - smoothstep(0.35, 1.35, length(p));
  col *= mix(0.55, 1.0, vig);
  float grain = (hash(gl_FragCoord.xy + fract(uTime) * 37.0) - 0.5) * 0.016;
  col = clamp(col + grain, 0.0, 1.0);

  outColor = vec4(col, 1.0);
}`;

  const parseHex = (hex, fb) => {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
    if (!m) return fb;
    const n = parseInt(m[1], 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  };

  window.initBackdrop = function (container) {
    if (!container) return;
    const canvas = document.createElement('canvas');
    canvas.className = 'backdrop-canvas';
    canvas.setAttribute('aria-hidden', 'true');
    container.appendChild(canvas);

    const gl = canvas.getContext('webgl2', { alpha: false, antialias: false, depth: false, stencil: false });
    if (!gl) { canvas.remove(); return; }

    const compile = (type, src) => {
      const s = gl.createShader(type);
      if (!s) return null;
      gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { gl.deleteShader(s); return null; }
      return s;
    };
    const vs = compile(gl.VERTEX_SHADER, VERTEX), fs = compile(gl.FRAGMENT_SHADER, FRAGMENT);
    if (!vs || !fs) { canvas.remove(); return; }
    const prog = gl.createProgram();
    gl.attachShader(prog, vs); gl.attachShader(prog, fs); gl.linkProgram(prog);
    gl.deleteShader(vs); gl.deleteShader(fs);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) { canvas.remove(); return; }

    const u = {};
    ['uRes', 'uTime', 'uMouse', 'uHover', 'uEnergy', 'uPrimary', 'uSecondary', 'uAccent']
      .forEach(n => { u[n] = gl.getUniformLocation(prog, n); });
    const vao = gl.createVertexArray();

    const themes = {
      dl: { primary: parseHex('#14788E'), secondary: parseHex('#1E3A6E'), accent: parseHex('#B6F21E') },
      lib: { primary: parseHex('#2B58C8'), secondary: parseHex('#157A8C'), accent: parseHex('#5EA2FF') }
    };
    const cur = {
      primary: [...themes.dl.primary],
      secondary: [...themes.dl.secondary],
      accent: [...themes.dl.accent]
    };
    let target = themes.dl;
    let energyGoal = 0, energy = 0;

    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const state = { time: 0, last: 0, mx: 0.5, my: 0.5, tx: 0.5, ty: 0.5, hover: 0, hGoal: 0, lost: false };

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const w = Math.max(1, Math.round(container.clientWidth * dpr));
      const h = Math.max(1, Math.round(container.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    };

    const lerp3 = (a, b, k) => { for (let i = 0; i < 3; i++) a[i] += (b[i] - a[i]) * k; };

    const tick = now => {
      requestAnimationFrame(tick);
      if (document.hidden || state.lost) { state.last = now; return; }
      const dt = state.last ? Math.min((now - state.last) / 1000, 0.05) : 1 / 60;
      state.last = now;
      if (!reduce) state.time += dt * (1 + energy * 0.55);

      const k = 1 - Math.exp(-dt * 4);
      state.mx += (state.tx - state.mx) * k;
      state.my += (state.ty - state.my) * k;
      state.hover += (state.hGoal - state.hover) * k;
      energy += (energyGoal - energy) * (1 - Math.exp(-dt * 3));
      lerp3(cur.primary, target.primary, k);
      lerp3(cur.secondary, target.secondary, k);
      lerp3(cur.accent, target.accent, k);

      resize();
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.useProgram(prog);
      gl.bindVertexArray(vao);
      gl.uniform2f(u.uRes, canvas.width, canvas.height);
      gl.uniform1f(u.uTime, state.time);
      gl.uniform2f(u.uMouse, state.mx, 1 - state.my);
      gl.uniform1f(u.uHover, state.hover);
      gl.uniform1f(u.uEnergy, energy);
      gl.uniform3fv(u.uPrimary, cur.primary);
      gl.uniform3fv(u.uSecondary, cur.secondary);
      gl.uniform3fv(u.uAccent, cur.accent);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindVertexArray(null);
    };

    window.addEventListener('pointermove', e => {
      state.tx = e.clientX / Math.max(window.innerWidth, 1);
      state.ty = e.clientY / Math.max(window.innerHeight, 1);
      state.hGoal = 1;
    }, { passive: true });
    document.documentElement.addEventListener('pointerleave', () => { state.hGoal = 0; });
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); state.lost = true; });

    window.setBackdropMode = mode => { target = themes[mode] || themes.dl; };
    window.setBackdropEnergy = val => { energyGoal = Math.max(0, Math.min(1, val)); };

    resize();
    requestAnimationFrame(tick);
  };
})();

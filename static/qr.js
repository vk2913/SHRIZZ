/* Minimal zero-dependency QR code SVG renderer (byte mode, version 1-6, ECC L) */
(function () {
  const EXP = new Uint8Array(512), LOG = new Uint8Array(256);
  let x = 1;
  for (let i = 0; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 256) x ^= 0x11d; }
  for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
  const mul = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

  function rsGen(deg) {
    let g = [1];
    for (let i = 0; i < deg; i++) {
      const ng = new Array(g.length + 1).fill(0);
      for (let j = 0; j < g.length; j++) { ng[j] ^= g[j]; ng[j + 1] ^= mul(g[j], EXP[i]); }
      g = ng;
    }
    return g;
  }

  function rsRem(data, deg) {
    const gen = rsGen(deg), res = data.concat(new Array(deg).fill(0));
    for (let i = 0; i < data.length; i++) {
      const f = res[i];
      if (!f) continue;
      for (let j = 0; j < gen.length; j++) res[i + j] ^= mul(gen[j], f);
    }
    return res.slice(data.length);
  }

  const VERS = [
    null,
    { size: 21, total: 26, data: 19, ec: 7, align: [] },
    { size: 25, total: 44, data: 34, ec: 10, align: [6, 18] },
    { size: 29, total: 70, data: 55, ec: 15, align: [6, 22] },
    { size: 33, total: 100, data: 80, ec: 20, align: [6, 26] },
    { size: 37, total: 134, data: 108, ec: 26, align: [6, 30] },
    { size: 41, total: 172, data: 136, ec: 18, blocks: 2, align: [6, 34] }
  ];

  function encodeQR(text) {
    const bytes = Array.from(new TextEncoder().encode(text));
    const vIdx = VERS.findIndex((v, i) => i > 0 && bytes.length + 2 <= v.data);
    if (vIdx < 0) return null;
    const v = VERS[vIdx], N = v.size;
    const bits = [];
    const push = (val, len) => { for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1); };
    push(0b0100, 4);
    push(bytes.length, 8);
    bytes.forEach(b => push(b, 8));
    if (bits.length + 4 <= v.data * 8) push(0, 4);
    while (bits.length % 8) bits.push(0);
    const codewords = [];
    for (let i = 0; i < bits.length; i += 8) codewords.push(parseInt(bits.slice(i, i + 8).join(''), 2));
    for (let p = 0; codewords.length < v.data; p++) codewords.push(p % 2 === 0 ? 0xec : 0x11);

    let full = [];
    if (v.blocks === 2) {
      const half = v.data / 2, b1 = codewords.slice(0, half), b2 = codewords.slice(half);
      const e1 = rsRem(b1, v.ec), e2 = rsRem(b2, v.ec);
      for (let i = 0; i < half; i++) { full.push(b1[i], b2[i]); }
      for (let i = 0; i < v.ec; i++) { full.push(e1[i], e2[i]); }
    } else {
      full = codewords.concat(rsRem(codewords, v.ec));
    }

    const m = Array.from({ length: N }, () => new Int8Array(N).fill(-1));
    const setFinder = (r, c) => {
      for (let dr = -1; dr <= 7; dr++) for (let dc = -1; dc <= 7; dc++) {
        const rr = r + dr, cc = c + dc;
        if (rr < 0 || rr >= N || cc < 0 || cc >= N) continue;
        const on = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6 && (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        m[rr][cc] = on ? 1 : 0;
      }
    };
    setFinder(0, 0); setFinder(0, N - 7); setFinder(N - 7, 0);
    for (let i = 8; i < N - 8; i++) { m[6][i] = i % 2 === 0 ? 1 : 0; m[i][6] = i % 2 === 0 ? 1 : 0; }
    m[N - 8][8] = 1;
    if (v.align.length) {
      for (const r of v.align) for (const c of v.align) {
        if (m[r][c] !== -1) continue;
        for (let dr = -2; dr <= 2; dr++) for (let dc = -2; dc <= 2; dc++) {
          m[r + dr][c + dc] = (Math.abs(dr) === 2 || Math.abs(dc) === 2 || (dr === 0 && dc === 0)) ? 1 : 0;
        }
      }
    }
    for (let i = 0; i < 9; i++) { if (m[8][i] === -1) m[8][i] = 0; if (m[i][8] === -1) m[i][8] = 0; }
    for (let i = N - 8; i < N; i++) { if (m[8][i] === -1) m[8][i] = 0; if (m[i][8] === -1) m[i][8] = 0; }

    const dataBits = [];
    full.forEach(b => { for (let i = 7; i >= 0; i--) dataBits.push((b >> i) & 1); });
    let bi = 0, up = true;
    for (let col = N - 1; col > 0; col -= 2) {
      if (col === 6) col--;
      for (let step = 0; step < N; step++) {
        const r = up ? N - 1 - step : step;
        for (const c of [col, col - 1]) {
          if (m[r][c] === -1) {
            const bit = bi < dataBits.length ? dataBits[bi++] : 0;
            m[r][c] = bit ^ ((r + c) % 2 === 0 ? 1 : 0);
          }
        }
      }
      up = !up;
    }
    // Format info for ECC L (01) + mask 0 (000) -> 01000 -> BCH = 111011111000100
    const fmt = '111011111000100'.split('').map(Number);
    for (let i = 0; i <= 5; i++) { m[8][i] = fmt[i]; m[N - 1 - i][8] = fmt[i]; }
    m[8][7] = fmt[6]; m[8][8] = fmt[7]; m[7][8] = fmt[8];
    m[N - 7][8] = fmt[6];
    for (let i = 0; i < 7; i++) m[8][N - 7 + i] = fmt[8 + i];
    for (let i = 0; i < 6; i++) m[5 - i][8] = fmt[9 + i];
    return m;
  }

  window.renderQRSvg = function (el, text) {
    if (!el) return;
    const m = encodeQR(text);
    if (!m) { el.textContent = 'Link too long for QR'; return; }
    const N = m.length, pad = 2, S = N + pad * 2;
    let d = '';
    for (let r = 0; r < N; r++) for (let c = 0; c < N; c++) {
      if (m[r][c] === 1) d += `M${c + pad},${r + pad}h1v1h-1z`;
    }
    el.innerHTML = `<svg viewBox="0 0 ${S} ${S}" width="210" height="210" style="background:#fff;border-radius:12px"><path d="${d}" fill="#070A12"/></svg>`;
  };
})();

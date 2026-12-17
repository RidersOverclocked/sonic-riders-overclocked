// ===========================================================================
// Automatic loop point detection for Sonic Riders Overclocked music.
//
// Idea: a loop end E can jump back to a loop start S without being noticed
// when the music right before E sounds like the music right before S. We
// compute a spectral "fingerprint" every ~85 ms, compare all frame pairs
// along the diagonals of the self-similarity matrix and pick the pair with the
// best matching context, preferring late loop ends (keeps most of the song)
// and loops of at least ~25 s. Finally both points are refined to the single
// sample with waveform cross-correlation so the jump does not click.
//
// find(channels, rate, opt) -> { loopStart, loopEnd (seconds), quality 0..1 }
// Works in Node (require) and in the browser (global LOOPFIND).
// ===========================================================================
var LOOPFIND = (function () {
"use strict";

const AN_RATE = 12000, FFT = 2048, HOP = 1024, BANDS = 36;

function fft(re, im) {                      // in-place radix-2
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = -2 * Math.PI / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const a = i + k, b = a + len / 2;
        const xr = re[b] * cr - im[b] * ci, xi = re[b] * ci + im[b] * cr;
        re[b] = re[a] - xr; im[b] = im[a] - xi; re[a] += xr; im[a] += xi;
        const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t;
      }
    }
  }
}

function mono(channels) {
  const n = channels[0].length, m = new Float32Array(n);
  for (const ch of channels) for (let i = 0; i < n; i++) m[i] += ch[i] / channels.length;
  return m;
}

function downsample(x, rate) {
  const f = rate / AN_RATE, n = Math.floor(x.length / f), y = new Float32Array(n);
  for (let i = 0; i < n; i++) {                 // box filter + decimate (good enough for features)
    const a = Math.floor(i * f), b = Math.max(a + 1, Math.floor((i + 1) * f));
    let s = 0; for (let k = a; k < b; k++) s += x[k];
    y[i] = s / (b - a);
  }
  return y;
}

// log band energies (80 Hz - 5.5 kHz, log spaced), per band mean removed, L2 normalised
function features(x) {
  const frames = Math.max(0, Math.floor((x.length - FFT) / HOP) + 1);
  const edges = [];
  for (let b = 0; b <= BANDS; b++) edges.push(Math.round(80 * Math.pow(5500 / 80, b / BANDS) / AN_RATE * FFT));
  const win = new Float32Array(FFT); for (let i = 0; i < FFT; i++) win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / FFT);
  const F = new Float32Array(frames * BANDS), rms = new Float32Array(frames);
  const re = new Float64Array(FFT), im = new Float64Array(FFT);
  for (let t = 0; t < frames; t++) {
    let e = 0;
    for (let i = 0; i < FFT; i++) { const v = x[t * HOP + i]; re[i] = v * win[i]; im[i] = 0; e += v * v; }
    rms[t] = Math.sqrt(e / FFT);
    fft(re, im);
    for (let b = 0; b < BANDS; b++) {
      let s = 0; const lo = edges[b], hi = Math.max(lo + 1, edges[b + 1]);
      for (let k = lo; k < hi; k++) s += re[k] * re[k] + im[k] * im[k];
      F[t * BANDS + b] = Math.log(1e-9 + s / (hi - lo));
    }
  }
  for (let b = 0; b < BANDS; b++) {
    let m = 0; for (let t = 0; t < frames; t++) m += F[t * BANDS + b]; m /= frames || 1;
    for (let t = 0; t < frames; t++) F[t * BANDS + b] -= m;
  }
  for (let t = 0; t < frames; t++) {
    let n = 0; for (let b = 0; b < BANDS; b++) n += F[t * BANDS + b] ** 2;
    n = Math.sqrt(n) || 1; for (let b = 0; b < BANDS; b++) F[t * BANDS + b] /= n;
  }
  return { F, rms, frames };
}

// normalised cross correlation of the `len` samples before a and before b
function ncc(x, a, b, len) {
  let xy = 0, xx = 0, yy = 0;
  for (let i = 1; i <= len; i++) { const p = x[a - i], q = x[b - i]; xy += p * q; xx += p * p; yy += q * q; }
  return xy / Math.sqrt(xx * yy || 1);
}

function find(channels, rate, opt) {
  opt = Object.assign({ minLoop: 25, context: 8, startAfter: 0, endBefore: Infinity }, opt || {});
  const full = mono(channels), dur = full.length / rate;
  const x = downsample(full, rate);
  const { F, rms, frames } = features(x);
  const fps = AN_RATE / HOP;
  const W = Math.max(8, Math.round(opt.context * fps));
  const minLag = Math.round(Math.min(opt.minLoop, dur * 0.3) * fps);
  if (frames < minLag + 2 * W) return null;

  // loud enough (not intro silence, not fade-out): 35 % of the median level
  const sorted = Array.from(rms).sort((a, b) => a - b), med = sorted[sorted.length >> 1] || 0;
  const loud = t => rms[t] >= 0.35 * med;
  const tMin = Math.max(W, Math.ceil(opt.startAfter * fps));
  const tMax = Math.min(frames - 1, Math.floor(Math.min(opt.endBefore, dur) * fps) - 1);

  const perLag = [];                            // best candidate for every loop length
  const sim = new Float32Array(frames);
  for (let L = minLag; L < frames - W; L++) {
    const n = frames - L;
    for (let t = 0; t < n; t++) {
      let d = 0; const a = t * BANDS, b = (t + L) * BANDS;
      for (let k = 0; k < BANDS; k++) d += F[a + k] * F[b + k];
      sim[t] = d;
    }
    let run = 0, lb = null;
    for (let t = 0; t < n; t++) {
      run += sim[t]; if (t >= W) run -= sim[t - W];
      if (t < tMin || t + L > tMax) continue;
      const S = t, E = t + L;
      if (!loud(E) || !loud(S)) continue;
      const match = run / W;
      const score = match + 0.02 * (E / frames);  // same quality: the later loop end wins
      if (!lb || score > lb.score) lb = { score, match, S, E, L };
    }
    if (lb) perLag.push(lb);
  }
  if (!perLag.length) return null;
  // among the loops that match nearly as well as the best one, take the longest
  const top = Math.max(...perLag.map(c => c.match));
  let best = null;
  for (const c of perLag) if (c.match >= top - (opt.tolerance || 0.03) && (!best || c.L > best.L || (c.L === best.L && c.score > best.score))) best = c;

  // refine: keep E, move S within +-1 hop so the waveforms before both points line up
  const step = rate / AN_RATE;
  let E = Math.round(best.E * HOP * step + FFT / 2 * step), S0 = Math.round(best.S * HOP * step + FFT / 2 * step);
  E = Math.min(E, full.length - 1);
  const ctx = Math.round(rate * 0.12), span = Math.round(HOP * step);
  let bestS = S0, bestC = -2;
  for (let d = -span; d <= span; d += 4) {
    const s = S0 + d; if (s - ctx < 0 || s >= E) continue;
    const c = ncc(full, E, s, ctx); if (c > bestC) { bestC = c; bestS = s; }
  }
  for (let d = -4; d <= 4; d++) {
    const s = bestS + d; if (s - ctx < 0 || s >= E) continue;
    const c = ncc(full, E, s, ctx); if (c > bestC) { bestC = c; bestS = s; }
  }
  return { loopStart: bestS / rate, loopEnd: E / rate, quality: Math.max(0, Math.min(1, best.match)), waveMatch: bestC };
}

return { find };
})();
if (typeof module !== "undefined") module.exports = LOOPFIND;

// ===========================================================================
// Song processing for Sonic Riders Overclocked (shared by Musik-Editor.html and
// tools/remaster.js): cut, loudness normalisation, fades, peak limiter.
//
// Loudness: the average level (RMS) is brought to TARGET_RMS_DB, which matches
// the game's own stage music (S1-S8 measure -8 to -12 dB RMS). A look-ahead
// limiter then catches the peaks this pushes above the ceiling, so dynamic
// songs get as loud as the originals without clipping.
// Works in Node (require) and in the browser (global MUSIKPROC).
// ===========================================================================
var MUSIKPROC = (function () {
"use strict";

const TARGET_RMS_DB = -10;      // game music: median about -10 dB RMS
const MAX_BOOST_DB = 12;
const CEILING = 0.93;           // about -0.6 dBFS (ADX rounding headroom)

function rmsDb(chans) {
  let s = 0, n = 0;
  for (const ch of chans) for (let i = 0; i < ch.length; i += 2) { s += ch[i] * ch[i]; n++; }
  return n ? 10 * Math.log10(s / n + 1e-12) : -120;
}

// look-ahead peak limiter (5 ms look-ahead, 80 ms release), in place
function limit(chans, rate, ceiling) {
  const n = chans[0].length, look = Math.max(1, Math.round(rate * 0.005));
  const need = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let p = 0; for (const ch of chans) { const a = Math.abs(ch[i]); if (a > p) p = a; }
    need[i] = p > ceiling ? ceiling / p : 1;
  }
  // sliding minimum over [i, i + look]
  const minAhead = new Float32Array(n), dq = new Int32Array(n);
  let head = 0, tail = 0;
  for (let j = n - 1; j >= 0; j--) {
    while (tail > head && need[dq[tail - 1]] >= need[j]) tail--;
    dq[tail++] = j;
    while (dq[head] > j + look) head++;
    minAhead[j] = need[dq[head]];
  }
  const rel = 1 - Math.exp(-1 / (rate * 0.08));
  let g = 1, reduced = 0;
  for (let i = 0; i < n; i++) {
    const t = minAhead[i];
    g = t < g ? t : g + (1 - g) * rel;
    if (g > t) g = t;
    if (g < 0.999) reduced++;
    for (const ch of chans) ch[i] *= g;
  }
  return reduced / n;
}

// chans: Float32Array per channel at `rate`; s: { start, end, loop, loopAt, norm, gainDb, fadeIn, fadeOut }
// -> { channels (stereo, new arrays), loopStart (samples), gainDb, limited (share of samples) }
function render(chans, rate, s) {
  const a = Math.max(0, Math.round(s.start * rate));
  const b = Math.min(chans[0].length, Math.max(a + 1, Math.round(s.end * rate)));
  const out = [0, 1].map(c => chans[Math.min(c, chans.length - 1)].slice(a, b));
  let gainDb = s.gainDb || 0;
  if (s.norm) gainDb += Math.min(MAX_BOOST_DB, TARGET_RMS_DB - rmsDb(out));
  const gain = Math.pow(10, gainDb / 20);
  const n = out[0].length, fi = Math.round((s.fadeIn || 0) * rate), fo = s.loop ? 0 : Math.round((s.fadeOut || 0) * rate);
  for (const ch of out) for (let i = 0; i < n; i++) {
    let g = gain;
    if (i < fi) g *= i / fi;
    if (fo && i > n - fo) g *= (n - i) / fo;
    ch[i] *= g;
  }
  const limited = limit(out, rate, CEILING);
  const loopStart = s.loop ? Math.max(0, Math.min(n - 32, Math.round((s.loopAt - s.start) * rate))) : 0;
  return { channels: out, loopStart, gainDb, limited };
}

return { render, rmsDb, limit, TARGET_RMS_DB };
})();
if (typeof module !== "undefined") module.exports = MUSIKPROC;

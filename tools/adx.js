// ===========================================================================
// ADX (CRI) encoder / decoder for Sonic Riders Overclocked.
// Standard ADX: 4-bit ADPCM, 18-byte frames (2-byte scale + 32 samples),
// channels interleaved per frame, fixed predictor from a 500 Hz cutoff.
// Writes version-3 headers with loop info laid out like the game's own files
// (loop start aligned to a 32-sample frame and to a 0x800 byte sector).
// Works in Node (require) and in the browser (global ADX).
// ===========================================================================
var ADX = (function () {
"use strict";

const FRAME_SAMPLES = 32, FRAME_BYTES = 18, CUTOFF = 500, SECTOR = 0x800;

function coeffs(rate, cutoff) {
  const a = Math.SQRT2 - Math.cos(2 * Math.PI * (cutoff || CUTOFF) / rate);
  const b = Math.SQRT2 - 1;
  const c = (a - Math.sqrt((a + b) * (a - b))) / b;
  return [Math.round(c * 2 * 4096), Math.round(-(c * c) * 4096)];
}

const rd16 = (b, o) => (b[o] << 8) | b[o + 1];
const rd32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const wr16 = (b, o, v) => { b[o] = (v >>> 8) & 255; b[o + 1] = v & 255; };
const wr32 = (b, o, v) => { b[o] = (v >>> 24) & 255; b[o + 1] = (v >>> 16) & 255; b[o + 2] = (v >>> 8) & 255; b[o + 3] = v & 255; };

// ---------------------------------------------------------------- header
function parseHeader(b) {
  if (b.length < 0x20 || rd16(b, 0) !== 0x8000) throw new Error("keine ADX-Datei");
  const h = {
    dataStart: rd16(b, 2) + 4, encoding: b[4], frameBytes: b[5], bits: b[6], channels: b[7],
    rate: rd32(b, 8), samples: rd32(b, 12), cutoff: rd16(b, 16), version: b[18], flags: b[19],
    loop: false, loopStart: 0, loopEnd: 0,
  };
  if (h.encoding !== 3 || h.frameBytes !== FRAME_BYTES || h.bits !== 4) throw new Error("nicht unterstütztes ADX-Format");
  if (h.flags >= 8) h.encrypted = true;
  const base = h.version === 4 ? 0x20 : h.version === 3 ? 0x14 : -1;
  if (base > 0 && h.dataStart >= base + 0x18 && rd32(b, base + 4) === 1) {
    h.loop = true; h.loopStart = rd32(b, base + 8); h.loopEnd = rd32(b, base + 16);
  }
  return h;
}

// ---------------------------------------------------------------- decode
// returns { rate, channels: [Float32Array...], loop, loopStart, loopEnd, samples }
function decode(bytes) {
  const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  const h = parseHeader(b);
  if (h.encrypted) throw new Error("verschlüsselte ADX-Datei – Abspielen nicht möglich");
  const [c1, c2] = coeffs(h.rate, h.cutoff);
  const ch = h.channels, n = h.samples;
  const out = []; for (let c = 0; c < ch; c++) out.push(new Float32Array(n));
  const h1 = new Int32Array(ch), h2 = new Int32Array(ch);
  let o = h.dataStart, s = 0;
  while (s < n && o + FRAME_BYTES * ch <= b.length) {
    for (let c = 0; c < ch; c++, o += FRAME_BYTES) {
      const scaleRaw = rd16(b, o);
      if (scaleRaw & 0x8000) { s = n; break; }               // end marker
      const scale = scaleRaw & 0x1FFF;
      let p1 = h1[c], p2 = h2[c];
      const dst = out[c];
      for (let i = 0; i < FRAME_SAMPLES; i++) {
        const byte = b[o + 2 + (i >> 1)];
        let d = (i & 1) ? byte & 15 : byte >> 4;
        if (d & 8) d -= 16;
        let v = d * scale + ((c1 * p1 + c2 * p2) >> 12);
        v = v > 32767 ? 32767 : v < -32768 ? -32768 : v;
        p2 = p1; p1 = v;
        if (s + i < n) dst[s + i] = v / 32768;
      }
      h1[c] = p1; h2[c] = p2;
    }
    s += FRAME_SAMPLES;
  }
  return { rate: h.rate, channels: out, samples: n, loop: h.loop, loopStart: h.loopStart, loopEnd: h.loopEnd, version: h.version };
}

// ---------------------------------------------------------------- encode
// channels: array of Float32Array (-1..1), same length. opt: { rate, loop, loopStart (sample) }
// Returns Uint8Array with a version-3 ADX file.
function encode(channels, opt) {
  const rate = opt.rate, ch = channels.length;
  let n = channels[0].length;
  let pad = 0;
  if (opt.loop) pad = (FRAME_SAMPLES - (opt.loopStart % FRAME_SAMPLES)) % FRAME_SAMPLES;   // align loop start
  const total = n + pad;
  const frames = Math.ceil(total / FRAME_SAMPLES);
  const loopStart = opt.loop ? opt.loopStart + pad : 0;
  const loopEnd = total;
  const loopFrame = loopStart / FRAME_SAMPLES;

  // header size: room for header + "(c)CRI"; with a loop, place the loop start on a sector
  let dataStart = 0x34;
  if (opt.loop) {
    const want = (SECTOR - (loopFrame * FRAME_BYTES * ch) % SECTOR) % SECTOR;
    dataStart = want;
    while (dataStart < 0x34) dataStart += SECTOR;
  }
  const dataEnd = dataStart + frames * FRAME_BYTES * ch;
  let fileLen = dataEnd + 4;
  fileLen = Math.ceil(fileLen / SECTOR) * SECTOR;
  const b = new Uint8Array(fileLen);

  wr16(b, 0, 0x8000); wr16(b, 2, dataStart - 4);
  b[4] = 3; b[5] = FRAME_BYTES; b[6] = 4; b[7] = ch;
  wr32(b, 8, rate); wr32(b, 12, total); wr16(b, 16, CUTOFF); b[18] = 3; b[19] = 0;
  if (opt.loop) {
    wr16(b, 0x14, pad); wr16(b, 0x16, 1);
    wr32(b, 0x18, 1);
    wr32(b, 0x1C, loopStart);
    wr32(b, 0x20, dataStart + loopFrame * FRAME_BYTES * ch);
    wr32(b, 0x24, loopEnd);
    wr32(b, 0x28, dataStart + Math.ceil(loopEnd / FRAME_SAMPLES) * FRAME_BYTES * ch);
  }
  const cr = "(c)CRI";
  for (let i = 0; i < 6; i++) b[dataStart - 6 + i] = cr.charCodeAt(i);

  const [c1, c2] = coeffs(rate, CUTOFF);
  const h1 = new Int32Array(ch), h2 = new Int32Array(ch);
  const pcm = new Int32Array(FRAME_SAMPLES);
  let o = dataStart;
  for (let f = 0; f < frames; f++) {
    for (let c = 0; c < ch; c++, o += FRAME_BYTES) {
      const src = channels[c];
      for (let i = 0; i < FRAME_SAMPLES; i++) {
        const k = f * FRAME_SAMPLES + i - pad;
        let v = (k >= 0 && k < n) ? src[k] : 0;
        v = Math.round(v * 32767);
        pcm[i] = v > 32767 ? 32767 : v < -32768 ? -32768 : v;
      }
      // open-loop estimate of the residual range -> scale
      let p1 = h1[c], p2 = h2[c], max = 0, min = 0;
      for (let i = 0; i < FRAME_SAMPLES; i++) {
        const d = pcm[i] - ((c1 * p1 + c2 * p2) >> 12);
        if (d > max) max = d; if (d < min) min = d;
        p2 = p1; p1 = pcm[i];
      }
      let scale = Math.max(Math.ceil(max / 7), Math.ceil(-min / 8));
      if (scale > 0x1FFF) scale = 0x1FFF;
      // closed loop quantisation with the decoder's history
      const attempt = sc => {
        let q1 = h1[c], q2 = h2[c], err = 0;
        const nib = new Int8Array(FRAME_SAMPLES);
        for (let i = 0; i < FRAME_SAMPLES; i++) {
          const pred = (c1 * q1 + c2 * q2) >> 12;
          let d = sc ? Math.round((pcm[i] - pred) / sc) : 0;
          d = d > 7 ? 7 : d < -8 ? -8 : d;
          let v = d * sc + pred;
          v = v > 32767 ? 32767 : v < -32768 ? -32768 : v;
          err += (v - pcm[i]) * (v - pcm[i]);
          nib[i] = d; q2 = q1; q1 = v;
        }
        return { nib, q1, q2, err };
      };
      let best = attempt(scale);
      for (const k of [1.25, 1.6]) {                         // a larger scale can win when the open loop guess clips
        const sc = Math.min(0x1FFF, Math.ceil(scale * k));
        const r = attempt(sc);
        if (r.err < best.err) { best = r; scale = sc; }
      }
      wr16(b, o, scale);
      for (let i = 0; i < FRAME_SAMPLES; i += 2) b[o + 2 + (i >> 1)] = ((best.nib[i] & 15) << 4) | (best.nib[i + 1] & 15);
      h1[c] = best.q1; h2[c] = best.q2;
    }
  }
  wr16(b, dataEnd, 0x8001); wr16(b, dataEnd + 2, fileLen - dataEnd - 4);
  return b;
}

return { decode, encode, parseHeader, coeffs, FRAME_SAMPLES };
})();
if (typeof module !== "undefined") module.exports = ADX;

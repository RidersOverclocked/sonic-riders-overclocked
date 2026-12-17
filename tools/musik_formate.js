// ===========================================================================
// Game music readers for Sonic Riders Overclocked (Teil B, own code).
// Decodes streamed music of other games to PCM so the Musik-Editor can cut it
// and turn it into an ADX for the game. Nothing is stored or published: the
// project keeps only a reference (game + file), the music is read from the
// user's own disc every time.
//
// Formats (B1):
//   ADX  CRI ADX (Sonic games, Zero Gravity ...)      -> tools/adx.js
//   AST  Nintendo "STRM" (Twilight Princess, Mario Kart Double Dash):
//        PCM16 or 4-bit ADPCM (same frames as AFC), "BLCK" blocks per channel
//   AFC  Nintendo AFC (Wind Waker, Sunshine): 4-bit ADPCM, 9-byte frames,
//        2 channels interleaved frame by frame
// Formats (B2, 2026-12-12):
//   BRSTM Wii "RSTM" (big endian)        BCSTM 3DS "CSTM" (little endian)
//   BFSTM Wii U "FSTM"                   DSP   GameCube single files (Metroid Prime; L/R pairs = stereo)
//        all DSP ADPCM (8-byte frames, 14 samples, 8 coefficient pairs per channel) or PCM16/PCM8
// All return { rate, channels: [Float32Array...], samples, loop, loopStart, loopEnd, format }.
// Works in Node (require) and in the browser (global MUSIK; needs ADX loaded first).
// ===========================================================================
var MUSIK = (function () {
"use strict";

const ADXlib = typeof ADX !== "undefined" ? ADX : (typeof require !== "undefined" ? require("./adx.js") : null);

const u8 = b => b instanceof Uint8Array ? b : new Uint8Array(b);
const rd16 = (b, o) => (b[o] << 8) | b[o + 1];
const rd32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const ascii = (b, o, n) => String.fromCharCode(...b.subarray(o, o + n));

// ---------------------------------------------------------------- Nintendo AFC ADPCM
// 9-byte frame = 16 samples: high nibble of byte 0 = scale exponent, low nibble = predictor index
const AFC_COEF = [
  [0, 0], [2048, 0], [0, 2048], [1024, 1024], [4096, -2048], [3584, -1536], [3072, -1024], [4608, -2560],
  [4200, -2248], [4800, -2300], [5120, -3072], [2048, -2048], [1024, -1024], [-1024, 1024], [-1024, 0], [-2048, 0]];

// decodes one frame at b[o] into dst[s..s+15]; hist = Int32Array(2) [h1, h2] of this channel
function afcFrame(b, o, dst, s, hist, n) {
  const head = b[o], scale = 1 << (head >> 4), [k1, k2] = AFC_COEF[head & 15];
  let h1 = hist[0], h2 = hist[1];
  for (let i = 0; i < 16; i++) {
    const byte = b[o + 1 + (i >> 1)];
    let d = (i & 1) ? byte & 15 : byte >> 4;
    if (d & 8) d -= 16;
    let v = ((d * scale) << 11) + k1 * h1 + k2 * h2;
    v >>= 11;
    v = v > 32767 ? 32767 : v < -32768 ? -32768 : v;
    h2 = h1; h1 = v;
    if (s + i < n) dst[s + i] = v / 32768;
  }
  hist[0] = h1; hist[1] = h2;
}

// ---------------------------------------------------------------- AFC file
function afcHeader(b) {
  if (b.length < 0x20) return null;
  const size = rd32(b, 0), samples = rd32(b, 4), rate = rd16(b, 8), bits = rd16(b, 0x0A), spf = rd16(b, 0x0C);
  if (bits !== 4 || spf !== 16 || rate < 4000 || rate > 96000 || !samples) return null;
  const frames = Math.ceil(samples / 16);
  if (Math.abs(frames * 9 * 2 - size) > 9 * 2 * 4) return null;               // 2 channels × 9-byte frames
  return { size, samples, rate, loop: rd32(b, 0x10) !== 0, loopStart: rd32(b, 0x14) };
}
function decodeAfc(bytes) {
  const b = u8(bytes), h = afcHeader(b);
  if (!h) throw new Error("keine AFC-Datei");
  const n = h.samples, out = [new Float32Array(n), new Float32Array(n)], hist = [new Int32Array(2), new Int32Array(2)];
  let o = 0x20;
  for (let s = 0; s < n && o + 18 <= b.length; s += 16)
    for (let c = 0; c < 2; c++, o += 9) afcFrame(b, o, out[c], s, hist[c], n);
  return { rate: h.rate, channels: out, samples: n, loop: h.loop, loopStart: h.loopStart, loopEnd: n, format: "AFC" };
}

// ---------------------------------------------------------------- AST ("STRM")
// header 0x40: +4 data size, +8 u16 format (0 ADPCM, 1 PCM16), +0xA bits, +0xC channels,
// +0xE loop (0xFFFF = on), +0x10 rate, +0x14 samples, +0x18 loop start, +0x1C loop end, +0x20 block size.
// Blocks: "BLCK", u32 size per channel, 0x18 more header bytes, then each channel's data in turn.
function astHeader(b) {
  if (b.length < 0x40 || ascii(b, 0, 4) !== "STRM") return null;
  return { format: rd16(b, 8), bits: rd16(b, 0x0A), channels: rd16(b, 0x0C), loop: rd16(b, 0x0E) === 0xFFFF,
           rate: rd32(b, 0x10), samples: rd32(b, 0x14), loopStart: rd32(b, 0x18), loopEnd: rd32(b, 0x1C) };
}
function decodeAst(bytes) {
  const b = u8(bytes), h = astHeader(b);
  if (!h) throw new Error("keine AST-Datei");
  if (h.format > 1) throw new Error("unbekannte AST-Kodierung " + h.format);
  const ch = h.channels, n = h.samples, out = [], hist = [];
  for (let c = 0; c < ch; c++) { out.push(new Float32Array(n)); hist.push(new Int32Array(2)); }
  let o = 0x40, s = 0;
  while (s < n && o + 0x20 <= b.length && ascii(b, o, 4) === "BLCK") {
    const size = rd32(b, o + 4), data = o + 0x20;
    let got = 0;
    for (let c = 0; c < ch; c++) {
      const p = data + c * size;
      if (h.format === 1) {                                   // PCM16 big endian
        got = size >> 1;
        for (let i = 0; i < got && s + i < n; i++) { const v = rd16(b, p + 2 * i); out[c][s + i] = (v & 0x8000 ? v - 0x10000 : v) / 32768; }
      } else {                                                // 4-bit ADPCM, 9-byte frames
        got = Math.floor(size / 9) * 16;
        for (let f = 0; f * 9 + 9 <= size; f++) afcFrame(b, p + f * 9, out[c], s + f * 16, hist[c], n);
      }
    }
    s += got; o = data + ch * size;
  }
  return { rate: h.rate, channels: out, samples: n, loop: h.loop, loopStart: h.loopStart, loopEnd: h.loopEnd || n, format: h.format === 1 ? "AST (PCM)" : "AST (ADPCM)" };
}

// ---------------------------------------------------------------- Nintendo DSP ADPCM (B2)
// 8-byte frame = 14 samples: byte 0 = predictor index (high nibble) + scale exponent (low nibble).
// Used by BRSTM (Wii), BCSTM (3DS), BFSTM (Wii U) and the plain GameCube .dsp files.
function dspDecode(b, o, coef, dst, start, n, hist) {   // n samples from b[o..] into dst[start..]
  let h1 = hist[0], h2 = hist[1], s = 0;
  while (s < n) {
    const ps = b[o++], c1 = coef[(ps >> 4) * 2], c2 = coef[(ps >> 4) * 2 + 1], sc = 1 << (ps & 15);
    for (let i = 0; i < 14 && s < n; i++, s++) {
      const by = b[o + (i >> 1)];
      let nib = i & 1 ? by & 15 : by >> 4;
      if (nib >= 8) nib -= 16;
      let v = ((nib * sc) << 11) + 1024 + c1 * h1 + c2 * h2 >> 11;
      v = v > 32767 ? 32767 : v < -32768 ? -32768 : v;
      dst[start + s] = v / 32768;
      h2 = h1; h1 = v;
    }
    o += 7;
  }
  hist[0] = h1; hist[1] = h2;
}
const dspBytes = n => Math.floor(n / 14) * 8 + (n % 14 ? 1 + Math.ceil((n % 14) / 2) : 0);
const rds16 = (b, o, le) => { const v = le ? b[o] | (b[o + 1] << 8) : (b[o] << 8) | b[o + 1]; return v >= 32768 ? v - 65536 : v; };
const rdu16 = (b, o, le) => le ? b[o] | (b[o + 1] << 8) : (b[o] << 8) | b[o + 1];
const rdu32 = (b, o, le) => le ? (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0 : rd32(b, o);

// the interleaved block layout shared by RSTM / CSTM / FSTM:
// block i = channel 0 data, channel 1 data, ... (block size each, the last block uses its own padded size)
function decodeBlocks(b, s, le, label) {
  if (s.codec > 2) throw new Error(label + ": Kodierung " + s.codec + " wird nicht unterstützt");
  const n = s.samples, out = [];
  for (let c = 0; c < s.ch; c++) out.push(new Float32Array(n));
  const hist = s.coefs.map(() => new Int32Array(2));
  let pos = 0;
  for (let i = 0; i < s.blocks; i++) {
    const last = i === s.blocks - 1, bs = last ? s.lastPadded : s.blockSize, cnt = Math.min(last ? s.lastSamples : s.blockSamples, n - pos);
    for (let c = 0; c < s.ch; c++) {
      const o = s.data + i * s.blockSize * s.ch + c * bs;
      if (cnt <= 0) continue;
      if (s.codec === 2) dspDecode(b, o, s.coefs[c], out[c], pos, cnt, hist[c]);
      else if (s.codec === 1) for (let k = 0; k < cnt; k++) out[c][pos + k] = rds16(b, o + 2 * k, le) / 32768;
      else for (let k = 0; k < cnt; k++) { const v = b[o + k]; out[c][pos + k] = (v >= 128 ? v - 256 : v) / 128; }
    }
    pos += Math.max(0, cnt);
  }
  return out;
}

// BRSTM (Wii, "RSTM", big endian): HEAD chunk with 3 references (stream info, tracks, channels)
function decodeBrstm(bytes) {
  const b = u8(bytes), le = rdu16(b, 4, false) === 0xFFFE;
  const head = rdu32(b, 0x10, le), hb = head + 8, ref = k => hb + rdu32(b, hb + k * 8 + 4, le);
  const si = ref(0);
  const s = { codec: b[si], loop: !!b[si + 1], ch: b[si + 2], rate: rdu16(b, si + 4, le), loopStart: rdu32(b, si + 8, le),
              samples: rdu32(b, si + 0x0C, le), data: rdu32(b, si + 0x10, le), blocks: rdu32(b, si + 0x14, le),
              blockSize: rdu32(b, si + 0x18, le), blockSamples: rdu32(b, si + 0x1C, le), lastSize: rdu32(b, si + 0x20, le),
              lastSamples: rdu32(b, si + 0x24, le), lastPadded: rdu32(b, si + 0x28, le), coefs: [] };
  const ct = ref(2), nch = b[ct];
  for (let c = 0; c < nch; c++) {
    const ci = hb + rdu32(b, ct + 4 + c * 8 + 4, le), ai = hb + rdu32(b, ci + 4, le);
    const cf = new Int32Array(16); for (let k = 0; k < 16; k++) cf[k] = rds16(b, ai + 2 * k, le);
    s.coefs.push(cf);
  }
  s.ch = Math.min(s.ch, nch || s.ch);
  const ch = decodeBlocks(b, s, le, "BRSTM");
  return { rate: s.rate, channels: ch.slice(0, 2), samples: s.samples, loop: s.loop, loopStart: s.loopStart, loopEnd: s.samples, format: "BRSTM" };
}

// BCSTM (3DS, "CSTM", little endian) / BFSTM (Wii U / Switch, "FSTM", mostly big endian):
// header with block references (0x4000 INFO, 0x4002 DATA); INFO = stream info, track table, channel table
function decodeNwStream(bytes) {
  const b = u8(bytes), magic = ascii(b, 0, 4), le = b[4] === 0xFF && b[5] === 0xFE;
  const nb = rdu16(b, 0x10, le);
  let info = -1, data = -1;
  for (let i = 0; i < nb; i++) {
    const o = 0x14 + i * 12, id = rdu16(b, o, le), off = rdu32(b, o + 4, le);
    if (id === 0x4000) info = off; else if (id === 0x4002) data = off;
  }
  if (info < 0 || data < 0) throw new Error(magic + ": INFO/DATA fehlt");
  const ib = info + 8, si = ib + rdu32(b, ib + 4, le), ctRef = rdu32(b, ib + 0x14, le);
  const s = { codec: b[si], loop: !!b[si + 1], ch: b[si + 2], rate: rdu32(b, si + 4, le), loopStart: rdu32(b, si + 8, le),
              samples: rdu32(b, si + 0x0C, le), blocks: rdu32(b, si + 0x10, le), blockSize: rdu32(b, si + 0x14, le),
              blockSamples: rdu32(b, si + 0x18, le), lastSize: rdu32(b, si + 0x1C, le), lastSamples: rdu32(b, si + 0x20, le),
              lastPadded: rdu32(b, si + 0x24, le), coefs: [] };
  s.data = data + 8 + rdu32(b, si + 0x34, le);              // sample data reference, relative to the DATA body
  if (ctRef !== 0xFFFFFFFF && s.codec === 2) {
    const ct = ib + ctRef, n = rdu32(b, ct, le);
    for (let c = 0; c < n; c++) {
      const ci = ct + rdu32(b, ct + 4 + c * 8 + 4, le), ai = ci + rdu32(b, ci + 4, le);
      const cf = new Int32Array(16); for (let k = 0; k < 16; k++) cf[k] = rds16(b, ai + 2 * k, le);
      s.coefs.push(cf);
    }
  } else for (let c = 0; c < s.ch; c++) s.coefs.push(new Int32Array(16));
  const ch = decodeBlocks(b, s, le, magic);
  return { rate: s.rate, channels: ch.slice(0, 2), samples: s.samples, loop: s.loop, loopStart: s.loopStart, loopEnd: s.samples,
           format: magic === "CSTM" ? "BCSTM" : "BFSTM" };
}

// plain DSP (GameCube, e.g. Metroid Prime): 0x60 header, mono; stereo = two files ...L.dsp + ...R.dsp
function dspHeader(b) {
  if (b.length < 0x60) return null;
  const h = { samples: rd32(b, 0), nibbles: rd32(b, 4), rate: rd32(b, 8), loop: rd16(b, 0x0C) === 1, fmt: rd16(b, 0x0E),
              loopStartN: rd32(b, 0x10), loopEndN: rd32(b, 0x14) };
  if (h.fmt !== 0 || !h.samples || h.rate < 4000 || h.rate > 96000 || h.nibbles < h.samples || h.nibbles > h.samples * 2 + 64) return null;
  h.coef = new Int32Array(16); for (let k = 0; k < 16; k++) h.coef[k] = rds16(b, 0x1C + 2 * k, false);
  return h;
}
const nibToSample = n => Math.floor(n / 16) * 14 + Math.max(0, (n % 16) - 2);
function decodeDsp(bytes, bytesR) {
  const parts = [u8(bytes)].concat(bytesR ? [u8(bytesR)] : []), out = [];
  let h0 = null;
  for (const b of parts) {
    const h = dspHeader(b); if (!h) throw new Error("kein DSP-Kopf");
    h0 = h0 || h;
    const d = new Float32Array(h0.samples);
    dspDecode(b, 0x60, h.coef, d, 0, Math.min(h.samples, h0.samples), new Int32Array(2));
    out.push(d);
  }
  return { rate: h0.rate, channels: out, samples: h0.samples, loop: h0.loop, loopStart: nibToSample(h0.loopStartN),
           loopEnd: h0.loop ? Math.min(h0.samples, nibToSample(h0.loopEndN) + 1) : h0.samples, format: bytesR ? "DSP (Stereo)" : "DSP" };
}

// ---------------------------------------------------------------- dispatch
// which format? by content first, the file name only as a tie breaker
function detect(bytes, name) {
  const b = u8(bytes), ext = ((name || "").match(/\.([a-z0-9]+)$/i) || [, ""])[1].toLowerCase();
  if (b.length >= 4 && ascii(b, 0, 4) === "STRM") return "ast";
  if (b.length >= 2 && rd16(b, 0) === 0x8000 && b[4] === 3 && b[5] === 18) return "adx";
  if (b.length >= 4 && ascii(b, 0, 4) === "RSTM") return "brstm";
  if (b.length >= 4 && (ascii(b, 0, 4) === "CSTM" || ascii(b, 0, 4) === "FSTM")) return "nwstm";
  if (afcHeader(b) && (ext === "afc" || ext === "")) return "afc";
  if (dspHeader(b) && (ext === "dsp" || ext === "")) return "dsp";
  return null;
}
function decode(bytes, name, bytesR) {            // bytesR: right channel of a ...L.dsp / ...R.dsp pair
  const f = detect(bytes, name);
  if (f === "brstm") return decodeBrstm(bytes);
  if (f === "nwstm") return decodeNwStream(bytes);
  if (f === "dsp") return decodeDsp(bytes, bytesR);
  if (f === "ast") return decodeAst(bytes);
  if (f === "afc") return decodeAfc(bytes);
  if (f === "adx") { const d = ADXlib.decode(u8(bytes)); d.format = "ADX"; return d; }
  throw new Error("Format nicht erkannt" + (name ? ": " + name : ""));
}
const ENDUNGEN = ["adx", "ast", "afc", "brstm", "bcstm", "bfstm", "dsp"];   // files the game lists offer (B1 + B2)

return { detect, decode, decodeAst, decodeAfc, decodeBrstm, decodeNwStream, decodeDsp, afcHeader, astHeader, dspHeader, ENDUNGEN };
})();
if (typeof module !== "undefined") module.exports = MUSIK;

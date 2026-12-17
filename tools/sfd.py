"""Sofdec videos (*.SFD) of Sonic Riders: shrink or replace them.

Layout (checked on all SFDs of the US disc, 2026-12-02): MPEG-1 program stream in 2048-byte
sectors, video only (the sound comes from separate ADX files).
  sectors 0-2: pack + system header + padding with the "SofdecStream" header, private
               stream 2 (0xBF) with the same header and "CRITAGS" -> copied unchanged
  then every sector: pack header (12 bytes, SCR) + one video PES (0xE0, length 0x7EE):
               9 x 0xFF stuffing, STD buffer 0x602E, 0x0F (no PTS), 2018 bytes payload;
               the first video PES carries PTS = DTS = 0 instead of the stuffing
  end: 0xB9 end code, 0xFF up to the sector end

    python tools/sfd.py shrink <in.SFD> <out.SFD> [kbit/s]     re-encode smaller (ffmpeg)
    python tools/sfd.py stub <in.SFD> <out.SFD>                1 s black placeholder
"""
import os
import struct
import subprocess
import sys
import tempfile

SECTOR = 2048
PAYLOAD = SECTOR - 12 - 6 - 12          # pack header, PES start + length, PES header bytes


def split(path):
    """-> (header sectors, video elementary stream, first pack SCR, mux rate)"""
    d = open(path, "rb").read()
    o = 0
    while not (d[o + 12:o + 16] == b"\0\0\1\xe0"):
        o += SECTOR
    head = d[:o]
    es = bytearray()
    q = o
    while q + 16 <= len(d) and d[q:q + 4] == b"\0\0\1\xba":
        if d[q + 12:q + 16] != b"\0\0\1\xe0":
            break
        n = struct.unpack_from(">H", d, q + 16)[0]
        p = q + 18
        end = p + n
        while d[p] == 0xFF:                       # stuffing
            p += 1
        if d[p] & 0xC0 == 0x40:                   # STD buffer
            p += 2
        if d[p] & 0xF0 == 0x30:                   # PTS + DTS
            p += 10
        elif d[p] & 0xF0 == 0x20:                 # PTS
            p += 5
        else:                                      # 0x0F
            p += 1
        es += d[p:end]
        q += SECTOR
    mux = (int.from_bytes(d[o + 9:o + 12], "big") >> 1) & 0x3FFFFF   # units of 50 bytes/s
    return head, bytes(es), mux


FRAME_TICKS = 3003      # 90 kHz ticks per picture at 29.97 fps (originals: ~3003-3006, encoder rounding)
RATES = {1: "24000/1001", 2: "24", 3: "25", 4: "30000/1001", 5: "30", 6: "50", 7: "60000/1001", 8: "60"}
# frame rate differs per video: TITLE_G (anime intro) is 24 fps, the others 29.97 fps


def frame_rate(es):
    """MPEG-1 sequence header frame rate code -> ffmpeg rate string"""
    i = es.find(bytes.fromhex("000001b3"))
    return RATES.get(es[i + 7] & 0x0F, "30000/1001")


def frame_ticks(es):
    num, _s, den = frame_rate(es).partition("/")
    return round(90000 * int(den or 1) / int(num))


def pictures(es, tick=FRAME_TICKS):
    """[(offset of the picture start code, PTS, DTS or None)]: PTS = (pictures of the earlier
    GOPs + temporal reference) * tick, DTS (I / P pictures) = decode index * tick."""
    out, base, gop_len, n = [], 0, 0, 0
    i = es.find(b"\0\0\1")
    while i >= 0:
        code = es[i + 3]
        if code == 0xB8:                                 # GOP: display numbers continue after the last one
            base += gop_len
            gop_len = 0
        elif code == 0x00:
            tr = (es[i + 4] << 2) | (es[i + 5] >> 6)
            typ = (es[i + 5] >> 3) & 7
            gop_len = max(gop_len, tr + 1)
            out.append((i, (base + tr) * tick, n * tick if typ in (1, 2) else None))
            n += 1
        i = es.find(b"\0\0\1", i + 4)
    return out


def _ts(prefix, v):
    return bytes([(prefix << 4) | ((v >> 29) & 0x0E) | 1, (v >> 22) & 0xFF, ((v >> 14) & 0xFE) | 1, (v >> 7) & 0xFF, ((v << 1) & 0xFE) | 1])


def _scr(v):
    return bytes([0x21 | ((v >> 29) & 0x0E), (v >> 22) & 0xFF, 0x01 | ((v >> 14) & 0xFE), (v >> 7) & 0xFF, 0x01 | ((v << 1) & 0xFE)])


def join(head, es, mux, out):
    """packetize a video elementary stream like the original files"""
    buf = bytearray(head)
    k = len(head) // SECTOR                      # SCR counts the header sectors too (0, 14, 28, 42 ...)
    ticks = SECTOR * 90000 / (mux * 50)          # SCR advance per sector at the mux rate
    pics = pictures(es, frame_ticks(es))
    for i in range(0, len(es), PAYLOAD):
        part = es[i:i + PAYLOAD]
        pack = b"\0\0\1\xba" + _scr(round(k * ticks)) + struct.pack(">I", 0x800001 | (mux << 1))[1:]
        while pics and pics[0][0] < i:
            pics.pop(0)
        if pics and pics[0][0] < i + len(part):        # a picture starts here: its time stamps
            _o, pts, dts = pics.pop(0)
            if dts is not None:
                hdr = b"\x60\x2e" + _ts(3, pts) + _ts(1, dts)
            else:
                hdr = b"\xff" * 5 + b"\x60\x2e" + _ts(2, pts)
        else:
            hdr = b"\xff" * 9 + b"\x60\x2e\x0f"
        pes = b"\0\0\1\xe0" + struct.pack(">H", len(hdr) + len(part)) + hdr + part
        buf += pack + pes
        k += 1
    buf += b"\xff" * (-len(buf) % SECTOR)        # last video sector (shorter PES)
    buf += b"\0\0\1\xb9"                          # end code in a sector of its own, as in the originals
    buf += b"\xff" * (-len(buf) % SECTOR)
    open(out, "wb").write(buf)
    return len(buf)


SCHWARZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sfd_schwarz.m1v")
# own 1 s black MPEG-1 stream (640x480, 29.97 fps, made once with encode(None, 300, 1, black=True) on
# 2026-12-12) -> placeholders work without ffmpeg; the SFD header in front comes from the user's own ROM


def ffmpeg_pfad():
    """ffmpeg.exe or None: 1. config "ffmpeg", 2. PATH, 3. winget, 4. C:\\ffmpeg / Programme, 5. scoop / chocolatey
    (EINE-DATEI.md 4a: external tools are never bundled, found automatically or chosen by the user)"""
    import glob
    import shutil
    try:
        import projconf
        p = projconf.get("ffmpeg")
    except ImportError:
        p = ""
    if p and os.path.isfile(p):
        return p
    p = shutil.which("ffmpeg")
    if p:
        return p
    la = os.environ.get("LOCALAPPDATA", "")
    up = os.environ.get("USERPROFILE", "")
    kandidaten = [os.path.join(la, "Microsoft", "WinGet", "Links", "ffmpeg.exe")]
    kandidaten += sorted(glob.glob(os.path.join(la, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "**", "bin", "ffmpeg.exe"),
                                   recursive=True))
    kandidaten += [r"C:\ffmpeg\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
                   os.path.join(up, "scoop", "shims", "ffmpeg.exe"), r"C:\ProgramData\chocolatey\bin\ffmpeg.exe"]
    for k in kandidaten:
        if k and os.path.isfile(k):
            return k
    return None


def encode(src, kbit, seconds=None, black=False, rate="30000/1001"):
    """MPEG-1 elementary stream like the originals: 640x480, 29.97 fps, GOP 15, IBBP,
    VBV buffer 1966080 bits (sequence header of the original)"""
    ff = ffmpeg_pfad()
    if ff is None:
        raise FileNotFoundError("ffmpeg")
    tmp = tempfile.mkdtemp()
    m1v = os.path.join(tmp, "v.m1v")
    if black:
        inp = ["-f", "lavfi", "-i", "color=c=black:s=640x480:r=30000/1001", "-t", str(seconds or 1)]
    else:
        inp = ["-i", os.path.abspath(src)]           # ffmpeg runs in a temp folder (2-pass logs)
    common = ["-an", "-c:v", "mpeg1video", "-s", "640x480", "-r", rate, "-g", "15", "-bf", "2",
              "-b:v", f"{kbit}k", "-maxrate", f"{int(kbit * 1.6)}k", "-bufsize", "1966080", "-f", "mpeg1video"]
    if black:
        subprocess.run([ff, "-y", "-v", "error", *inp, *common, m1v], check=True)
    else:
        log = os.path.join(tmp, "pass")
        subprocess.run([ff, "-y", "-v", "error", *inp, *common, "-pass", "1", "-passlogfile", log, os.devnull], check=True, cwd=tmp)
        subprocess.run([ff, "-y", "-v", "error", *inp, *common, "-pass", "2", "-passlogfile", log, m1v], check=True, cwd=tmp)
    return open(m1v, "rb").read()


def shrink(src, out, kbit=3500):
    head, es, mux = split(src)
    new = encode(src, kbit, rate=frame_rate(es))
    size = join(head, new, max(1, int(kbit * 1000 / 8 / 50 * 1.1)), out)
    print(f"{os.path.basename(src)}: {os.path.getsize(src) / 1e6:.1f} MB -> {size / 1e6:.1f} MB ({kbit} kbit/s)")
    return size


def stub(src, out):
    head, _es, _mux = split(src)
    new = open(SCHWARZ, "rb").read()                # own black second, no ffmpeg needed
    size = join(head, new, 750, out)
    print(f"{os.path.basename(src)}: Platzhalter {size / 1e3:.0f} KB")
    return size


if __name__ == "__main__":
    cmd, a, b = sys.argv[1:4]
    if cmd == "shrink":
        shrink(a, b, int(sys.argv[4]) if len(sys.argv) > 4 else 3500)
    else:
        stub(a, b)

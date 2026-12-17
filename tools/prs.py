"""SEGA PRS decompression (LZ77 with interleaved control bits) - used by many SEGA GameCube games."""


def prs_decompress(src):
    """SEGA PRS (LZ77 with interleaved control bits, LSB first)."""
    out = bytearray()
    pos = 0
    ctrl = 0
    bits = 0
    n = len(src)

    def bit():
        nonlocal ctrl, bits, pos
        if bits == 0:
            ctrl = src[pos]
            pos += 1
            bits = 8
        b = ctrl & 1
        ctrl >>= 1
        bits -= 1
        return b

    while pos < n:
        if bit():
            out.append(src[pos])
            pos += 1
            continue
        if bit():
            if pos + 1 >= n:
                break
            data = src[pos] | (src[pos + 1] << 8)
            pos += 2
            if data == 0:
                break
            offset = (data >> 3) - 0x2000
            size = data & 7
            if size == 0:
                size = src[pos] + 1
                pos += 1
            else:
                size += 2
        else:
            size = ((bit() << 1) | bit()) + 2
            offset = src[pos] - 0x100
            pos += 1
        start = len(out) + offset
        if start < 0:
            raise ValueError("PRS: bad offset")
        if -offset >= size:
            out += out[start:start + size]
        else:
            for k in range(size):
                out.append(out[start + k])
    return bytes(out)


# --------------------------------------------------------------------- ONE

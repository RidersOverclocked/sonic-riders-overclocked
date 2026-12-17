"""LZ4 block decompression (pure Python, for PACx v4 chunks)."""


def decompress(src, limit, history=b""):
    """history: previous output (linked blocks may copy from it)"""
    out = bytearray(history)
    limit += len(history)
    i, n = 0, len(src)
    while i < n:
        t = src[i]
        i += 1
        ll = t >> 4
        if ll == 15:
            while True:
                x = src[i]
                i += 1
                ll += x
                if x != 255:
                    break
        out += src[i:i + ll]
        i += ll
        if i >= n or len(out) >= limit:
            break
        off = src[i] | src[i + 1] << 8
        i += 2
        ml = t & 15
        if ml == 15:
            while True:
                x = src[i]
                i += 1
                ml += x
                if x != 255:
                    break
        ml += 4
        s = len(out) - off
        if off >= ml:
            out += out[s:s + ml]
        else:
            for k in range(ml):
                out.append(out[s + k])
    return bytes(out[len(history):])

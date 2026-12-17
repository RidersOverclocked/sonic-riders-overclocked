"""GameCube / Wii texture files: TPL (magic 00 20 AF 30) and BTI (.bti, header without magic)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gc_nintendo  # noqa: E402

NAME = "GC/Wii-Texturen (TPL/BTI)"
PRIO = 60


def erkenne(name, d):
    return d[:4] == b"\x00\x20\xaf\x30" or (name.lower().endswith(".bti") and len(d) > 0x20)


def lesen(name, d, ctx):
    basis = os.path.basename(name).rsplit(".", 1)[0]
    if d[:4] == b"\x00\x20\xaf\x30":
        bilder = gc_nintendo.tpl(d)
        for i, im in enumerate(bilder):
            ctx.textur(basis if len(bilder) == 1 else "%s_%d" % (basis, i), im)
    else:
        ctx.textur(basis, gc_nintendo.bti(d))

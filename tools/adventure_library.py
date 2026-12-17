"""Sonic Adventure 2 Battle / Sonic Adventure DX (GameCube) -> editor-format library.

SA2B: stage modules stgNND.rel (REL, relocated with tools/rel.py) hold the LandTable
(found via its pointer to the texture file name "landtxNN"); visible geometry =
first <visible count> COL entries (SA2B GC attaches, tools/ninja.py), textures from
landtxNN.prs (GVM, PRS compressed) through the LandTable's NJS_TEXLIST.

Output: strecken/_sa2b/<stgNN>/ level.bin + level.json + tex/, index.json
Usage: python tools/adventure_library.py sa2b [stage ...]
"""
import json
import os
import re
import struct
import sys
import traceback

sys.path.insert(0, os.path.dirname(__file__))
import export_level  # noqa: E402
import gvm  # noqa: E402
import heroes  # noqa: E402
import ninja  # noqa: E402
import rel as relmod  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
SA2B = os.path.join(ROOT, "work", "iso", "sa2b", "files")


def cstr(r, a, n=64):
    b = r.read(a, n)
    return b.split(bytes(1))[0].decode("latin-1") if b else ""


def find_landtables(r):
    """LandTables = relocated pointers to a 'landtx..' string sitting at table + 0x18."""
    out = []
    for where, typ, mod, sec, S in r.relocs:
        if typ != 1 or mod != r.id:
            continue
        try:
            s = r.read(S, 8)
        except Exception:
            continue
        if s and s[:6].lower() == b"landtx":
            out.append((where - 0x18, cstr(r, S)))
    return out


def find_landtables_struct(r):
    """Fallback: structural search. LandTable: s16 COL count > 0, s16 visible count <= COL count,
    relocated COL pointer at +0x10 and texlist pointer at +0x1C, first COL entry has a relocated
    NJS_OBJECT pointer and a positive radius."""
    sites = {w for (w, t, m, s, S) in r.relocs if t == 1}
    out = []
    for w in sorted(sites):
        lt = w - 0x10
        if lt + 0x1C not in sites:
            continue
        try:
            ncol, nvis = struct.unpack_from(">hh", r.read(lt, 4))
            colp = struct.unpack_from(">I", r.read(lt + 0x10, 4))[0]
            e = r.read(colp, 0x20)
        except Exception:
            continue
        if not (0 < ncol < 20000 and 0 <= nvis <= ncol) or not e:
            continue
        far = struct.unpack_from(">f", r.read(lt + 0x0C, 4))[0]
        if r.read(lt + 4, 2) != bytes([0xFF, 0xFF]) or not (10.0 < far < 1e6):
            continue
        rad = struct.unpack_from(">f", e, 12)[0]
        if colp + 0x10 in sites and 0 < rad < 1e6:
            out.append((lt, ""))
    return out


def texlist_names(r, tl):
    if not tl:
        return []
    ents, n = struct.unpack_from(">II", r.read(tl, 8))
    names = []
    for i in range(min(n, 4096)):
        np_ = struct.unpack_from(">I", r.read(ents + 12 * i, 4))[0]
        names.append(cstr(r, np_) if np_ else "")
    return names


def _valid(r, lt):
    try:
        ncol, nvis = struct.unpack_from(">hh", r.read(lt, 4))
        return 0 < ncol < 20000 and 0 <= nvis <= ncol
    except Exception:
        return False


def sa2b_stage(relpath, out_dir):
    r = relmod.Rel(relpath, base=0x80800000)
    lts = [(lt, n) for lt, n in find_landtables(r) if _valid(r, lt)]
    if not lts:
        lts = find_landtables_struct(r)
    if not lts:
        raise ValueError("no LandTable")
    tris, layers = [], ["visible"]
    images = []
    texfile = None
    for lt, texname in lts:
        ncol, nvis = struct.unpack_from(">hh", r.read(lt, 4))
        colp, _anim, _tn, tl = struct.unpack_from(">IIII", r.read(lt + 0x10, 16))
        names = texlist_names(r, tl)
        texfile = texname
        if not texname:
            sid = re.search(r"stg([0-9]+)", os.path.basename(relpath), re.I).group(1)
            texname = "landtx" + sid
            texfile = texname
        prs = os.path.join(SA2B, texname + ".prs")
        if os.path.exists(prs) and not images:
            images = [(re.sub(r"[^A-Za-z0-9_.-]", "_", n), img) for n, img in gvm.read_gvm(heroes.prs_decompress(open(prs, "rb").read()))]
        for i in range(max(0, nvis)):
            e = r.read(colp + 0x20 * i, 0x20)
            obj = struct.unpack_from(">I", e, 0x10)[0]
            for att, m in ninja.walk_objects(r, obj):
                try:
                    meshes = ninja.read_gc_attach(r, att)
                except Exception:
                    continue
                for mesh in meshes:
                    tid = mesh["texture"]
                    tex = names[tid] if tid is not None and tid < len(names) else ""
                    tex = re.sub(r"[^A-Za-z0-9_.-]", "_", tex)
                    for tri in mesh["tris"]:
                        tris.append((tex, 0, 0, tuple((ninja._xf(m, p), uv, c) for p, uv, c in tri)))
    meta = export_level.write_level(tris, layers, out_dir, images, relpath, units="sa2b")
    return meta, texfile


def sa2b(stages=None):
    out = os.path.join(ROOT, "strecken", "_sa2b")
    os.makedirs(out, exist_ok=True)
    idx_path = os.path.join(out, "index.json")
    index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    rels = sorted(f for f in os.listdir(SA2B) if re.fullmatch(r"stg\d+D\.rel", f, re.I))
    for f in rels:
        sid = f[:5].lower()
        if stages and sid not in stages:
            continue
        try:
            meta, texfile = sa2b_stage(os.path.join(SA2B, f), os.path.join(out, sid))
            sample = [m["texture"] for m in meta["materials"][:6]]
            index[sid] = {"id": sid, "triangles": meta["triangles"], "materials": len(meta["materials"]),
                          "textures": texfile, "sample": sample}
            print(sid, meta["triangles"], "tris", texfile, sample[:4], flush=True)
        except Exception:
            print(sid, "FEHLER", traceback.format_exc().splitlines()[-1], flush=True)
        json.dump(index, open(idx_path, "w"), indent=1)





# ----------------------------------------------------------------------------- models
def scan_objects(mem, sites, lo, hi):
    """Find NJS_OBJECT trees in a relocated image: plausible flags/scale, relocated attach or child.
    Returns root objects (not referenced as child/sibling of another found object)."""
    found = set()
    for s in sites:
        o = s - 4                                         # attach pointer at +4
        if not lo <= o < hi:
            continue
        try:
            b = mem.read(o, 0x34)
        except Exception:
            continue
        if not b or len(b) < 0x34:
            continue
        flags = struct.unpack_from(">I", b, 0)[0]
        scl = struct.unpack_from(">3f", b, 32)
        if flags > 0xFF or not all(0.0001 < abs(v) < 1000 for v in scl):
            continue
        found.add(o)
    refs = set()
    for o in found:
        child, sib = struct.unpack_from(">II", mem.read(o + 44, 8))
        refs.add(child)
        refs.add(sib)
    return sorted(o for o in found if o not in refs)


class FileMem:
    def __init__(self, b):
        self.b = b

    def read(self, a, n):
        return self.b[a:a + n]


def sa2b_models():
    import model_library
    out = os.path.join(ROOT, "strecken", "_sa2b", "models")
    os.makedirs(out, exist_ok=True)
    summary = {}
    # character / object model files (*mdl.prs): list of (id, offset), offsets file relative
    for f in sorted(os.listdir(SA2B)):
        low = f.lower()
        items = []
        print("..", f, flush=True)
        if low.endswith("mdl.prs"):
            try:
                b = heroes.prs_decompress(open(os.path.join(SA2B, f), "rb").read())
                m = FileMem(b)
                o = 0
                while o + 8 <= len(b):
                    i, off = struct.unpack_from(">iI", b, o)
                    o += 8
                    if i == -1:
                        break
                    tris = ninja.model_tris(m, off)
                    if tris:
                        items.append(("%s_%d" % (f[:-4], i), tris))
            except Exception:
                pass
            prefix = f[:-7] + "tex#"
        elif re.fullmatch(r"stg\d+d\.rel", low) or (low.endswith(".rel") and not low.startswith("stg")):
            try:
                r = relmod.Rel(os.path.join(SA2B, f), base=0x80800000)
            except Exception:
                continue
            sites = [w for (w, t, mo, sec, S) in r.relocs if t == 1]
            lo, hi = 0x80800000, 0x80800000 + len(r.mem)
            for root in scan_objects(r, sites, lo, hi):
                try:
                    tris = ninja.model_tris(r, root)
                except Exception:
                    continue
                if len(tris) >= 4:
                    items.append(("%s_%08X" % (f[:-4], root), tris))
            sid = re.match(r"stg(\d+)", low)
            prefix = ("objtex_stg%s#" % sid.group(1)) if sid else (f[:-4] + "#")
        else:
            continue
        models = []
        for name, tris in items:
            meshes = {}
            mats = []
            for tid, tri in tris:
                key = prefix + str(tid)
                if key not in meshes:
                    meshes[key] = len(mats)
                    mats.append({"texture": key})
            c = {"materials": mats, "meshes": [{"material": meshes[prefix + str(tid)], "tris": [tri]} for tid, tri in tris]}
            models.append((name, c))
        n = model_library.write_archive_models(os.path.join(out, f.rsplit(".", 1)[0]), models)
        if n:
            summary[f] = n
            print(f, n, "Modelle", flush=True)
    json.dump(summary, open(os.path.join(out, "index.json"), "w"), indent=1)
    print(sum(summary.values()), "Modelle in", len(summary), "Dateien")


# ----------------------------------------------------------------------------- SADX
SADX = os.path.join(ROOT, "work", "iso", "sadx", "files")


def sadx_rel(path):
    import sacomp
    b = open(path, "rb").read()
    if b"SaCo" in b:
        b = sacomp.sacompgc_decompress(b)
    return relmod.Rel(b, base=0x80800000)


def find_landtables_sa1(r):
    """SA1 LandTable (0x24): s16 COL count, s16 anim count, s16 attr, s16 flags, f32 far,
    COL* @0x0C, anim* @0x10, char* @0x14, texlist* @0x18. COL entry (0x24): NJS_OBJECT* @0x18."""
    sites = {w for (w, t, m, s, S) in r.relocs if t == 1}
    out = []
    for w in sorted(sites):
        lt = w - 0x0C
        if lt + 0x18 not in sites:
            continue
        try:
            ncol, nanim = struct.unpack(">hh", r.read(lt, 4))
            colp = struct.unpack(">I", r.read(lt + 0x0C, 4))[0]
            if not (0 < ncol < 20000 and 0 <= nanim < 5000) or colp + 0x18 not in sites:
                continue
            r.read(colp, 4)
            out.append(lt)
        except Exception:
            continue
    return out


_GVM_INDEX = None


def gvm_index():
    """texture name (lower) -> set of GVM files containing it (SADX, headers only)"""
    global _GVM_INDEX
    if _GVM_INDEX is None:
        _GVM_INDEX = {}
        for f in os.listdir(SADX):
            if not f.lower().endswith(".gvm"):
                continue
            b = open(os.path.join(SADX, f), "rb").read(0x10000)
            if b[:4] != b"GVMH":
                continue
            flags, n = struct.unpack_from(">HH", b, 8)
            es = 2 + 28 + (2 if flags & 8 else 0) + (2 if flags & 4 else 0) + (4 if flags & 3 else 0)
            for i in range(n):
                nm = b[0x0C + es * i + 2:0x0C + es * i + 30].split(bytes(1))[0].decode("latin-1").lower()
                _GVM_INDEX.setdefault(nm, set()).add(f)
    return _GVM_INDEX


def best_gvm(names):
    idx = gvm_index()
    score = {}
    for n in names:
        for f in idx.get(n.lower(), ()):
            score[f] = score.get(f, 0) + 1
    return max(score, key=score.get) if score else None


def _clean(n):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", n)


def sadx_levels(only=None):
    out = os.path.join(ROOT, "strecken", "_sadx")
    os.makedirs(out, exist_ok=True)
    idx_path = os.path.join(out, "index.json")
    index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    rels = sorted(f for f in os.listdir(SADX) if f.lower().endswith(".rel") and not f.lower().startswith("ev"))
    for f in rels:
        base = f[:-4].lstrip("_")
        if only and base not in only:
            continue
        try:
            r = sadx_rel(os.path.join(SADX, f))
            lts = find_landtables_sa1(r)
        except Exception:
            print(f, "FEHLER", traceback.format_exc().splitlines()[-1], flush=True)
            continue
        for k, lt in enumerate(lts):
            sid = "%s_%d" % (base, k)
            try:
                ncol = struct.unpack(">h", r.read(lt, 2))[0]
                colp = struct.unpack(">I", r.read(lt + 0x0C, 4))[0]
                tl = struct.unpack(">I", r.read(lt + 0x18, 4))[0]
                names = texlist_names(r, tl) if tl else []
                gfile = best_gvm(names)
                images = []
                if gfile:
                    images = [(_clean(n), img) for n, img in gvm.read_gvm(open(os.path.join(SADX, gfile), "rb").read())]
                tris = []
                for i in range(ncol):
                    e = r.read(colp + 0x24 * i, 0x24)
                    obj, fl = struct.unpack_from(">I", e, 0x18)[0], struct.unpack_from(">I", e, 0x20)[0]
                    if not fl & 0x80000000:
                        continue
                    for tid, tri in ninja.model_tris(r, obj, basic=True):
                        tex = names[tid] if tid is not None and tid < len(names) else ""
                        tris.append((_clean(tex), 0, 0, tri))
                if len(tris) < 20:
                    continue
                meta = export_level.write_level(tris, ["visible"], os.path.join(out, sid), images, f, units="sadx")
                index[sid] = {"id": sid, "triangles": meta["triangles"], "materials": len(meta["materials"]), "textures": gfile}
                print(sid, meta["triangles"], "tris", gfile, flush=True)
            except Exception:
                print(sid, "FEHLER", traceback.format_exc().splitlines()[-1], flush=True)
        json.dump(index, open(idx_path, "w"), indent=1)


def sadx_models():
    """object/character models from all SADX RELs (basic attaches), named by file + address"""
    import model_library
    out = os.path.join(ROOT, "strecken", "_sadx", "models")
    os.makedirs(out, exist_ok=True)
    summary = {}
    for f in sorted(os.listdir(SADX)):
        if not f.lower().endswith(".rel"):
            continue
        print("..", f, flush=True)
        try:
            r = sadx_rel(os.path.join(SADX, f))
        except Exception:
            continue
        sites = [w for (w, t, mo, sec, S) in r.relocs if t == 1]
        lo, hi = 0x80800000, 0x80800000 + len(r.mem)
        land = set()                     # landtable geometry is already in the level export
        for lt in find_landtables_sa1(r):
            try:
                ncol = struct.unpack(">h", r.read(lt, 2))[0]
                colp = struct.unpack(">I", r.read(lt + 0x0C, 4))[0]
                for i in range(ncol):
                    land.add(struct.unpack(">I", r.read(colp + 0x24 * i + 0x18, 4))[0])
            except Exception:
                pass
        models = []
        for root in scan_objects(r, sites, lo, hi):
            if root in land:
                continue
            try:
                tris = ninja.model_tris(r, root, basic=True)
            except Exception:
                continue
            if len(tris) < 4:
                continue
            keys, mats = {}, []
            for tid, _ in tris:
                k = "%s#%s" % (f[:-4], tid)
                if k not in keys:
                    keys[k] = len(mats)
                    mats.append({"texture": k})
            meshes = [{"material": keys["%s#%s" % (f[:-4], tid)], "tris": [tri]} for tid, tri in tris]
            models.append(("%s_%08X" % (f[:-4], root), {"materials": mats, "meshes": meshes}))
        n = model_library.write_archive_models(os.path.join(out, f[:-4]), models)
        if n:
            summary[f] = n
            print(f, n, "Modelle", flush=True)
    json.dump(summary, open(os.path.join(out, "index.json"), "w"), indent=1)
    print(sum(summary.values()), "Modelle in", len(summary), "Dateien")


if __name__ == "__main__":
    if sys.argv[1] == "sa2b":
        sa2b(sys.argv[2:] or None)
    elif sys.argv[1] == "sa2b-models":
        sa2b_models()
    elif sys.argv[1] == "sadx":
        sadx_levels(sys.argv[2:] or None)
    elif sys.argv[1] == "sadx-models":
        sadx_models()

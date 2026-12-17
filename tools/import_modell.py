"""Import own 3D models into the BOOST library: OBJ (+MTL), glTF 2.0 (.gltf / .glb), FBX (binary).

    python tools/import_modell.py <file> [--name NAME] [--scale S] [--up y|z] [--pro-objekt]

Writes the library format the Strecken-Editor, Baukasten and Bibliothek read
(model_library.write_archive_models):
    strecken/_import/models/<name>.bin/.json     one model per file (--pro-objekt: one per object)
    strecken/_import/textures/<name>/<tex>.png   its textures as PNG
and rebuilds the catalogue (library_index). Units: 1 model unit (after --scale) = 1 Riders unit
(about 1 m: a rider is ~1.7 units tall). Up axis: glTF Y, OBJ Y (default), FBX from its file
settings; --up z turns Z-up models upright.
Nothing is uploaded anywhere; the user's own models stay in the project folder.
"""
import json
import math
import os
import re
import shutil
import struct
import sys
import zlib

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_library  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "strecken")
GAME = "import"


def safe(n):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", n).strip("._") or "modell"


class Mesh:
    """collects triangles per material: tris[mat] = list of (P (3,3), UV (3,2), C (3,4))"""
    def __init__(self, name):
        self.name, self.tris, self.textures = name, {}, {}

    def add(self, mat, P, UV, C):
        self.tris.setdefault(mat, []).append((P, UV, C))


# ------------------------------------------------------------------ OBJ
def read_obj(path):
    base = os.path.dirname(path)
    V, VT, VC = [], [], []
    meshes, cur, mat = [], None, "default"
    mtl_tex = {}

    def mesh(name):
        m = Mesh(name)
        meshes.append(m)
        return m
    for line in open(path, encoding="utf-8", errors="replace"):
        t = line.split()
        if not t:
            continue
        if t[0] == "v":
            V.append([float(x) for x in t[1:4]])
            VC.append([float(x) for x in t[4:7]] if len(t) >= 7 else None)
        elif t[0] == "vt":
            VT.append([float(t[1]), float(t[2]) if len(t) > 2 else 0.0])
        elif t[0] in ("o", "g"):
            cur = mesh(" ".join(t[1:]) or "objekt")
        elif t[0] == "usemtl":
            mat = " ".join(t[1:])
        elif t[0] == "mtllib":
            p = os.path.join(base, " ".join(t[1:]))
            if os.path.exists(p):
                name = None
                for ml in open(p, encoding="utf-8", errors="replace"):
                    mt = ml.split()
                    if not mt:
                        continue
                    if mt[0] == "newmtl":
                        name = " ".join(mt[1:])
                    elif mt[0].lower() == "map_kd" and name:
                        mtl_tex[name] = os.path.join(base, mt[-1])
        elif t[0] == "f":
            if cur is None:
                cur = mesh(os.path.splitext(os.path.basename(path))[0])
            idx = []
            for c in t[1:]:
                s = c.split("/")
                vi = int(s[0])
                ti = int(s[1]) if len(s) > 1 and s[1] else 0
                idx.append((vi - 1 if vi > 0 else len(V) + vi, (ti - 1 if ti > 0 else len(VT) + ti) if ti else None))
            for k in range(1, len(idx) - 1):                 # fan triangulation
                tri = (idx[0], idx[k], idx[k + 1])
                P = np.array([V[a] for a, _b in tri])
                UV = np.array([VT[b] if b is not None and b < len(VT) else [0, 0] for _a, b in tri])
                C = np.array([[*(np.array(VC[a]) * 255 if VC[a] else [255] * 3), 255] for a, _b in tri])
                cur.add(mat, P, UV, C)
            if mat in mtl_tex:
                cur.textures[mat] = mtl_tex[mat]
    return [m for m in meshes if m.tris], "y"


# ------------------------------------------------------------------ glTF / GLB
def read_gltf(path):
    base = os.path.dirname(path)
    data = open(path, "rb").read()
    bin_chunk = None
    if data[:4] == b"glTF":                                   # GLB container
        n = struct.unpack_from("<I", data, 12)[0]
        gl = json.loads(data[20:20 + n])
        o = 20 + n
        if o + 8 <= len(data):
            ln = struct.unpack_from("<I", data, o)[0]
            bin_chunk = data[o + 8:o + 8 + ln]
    else:
        gl = json.loads(data.decode("utf-8"))
    buffers = []
    for b in gl.get("buffers", []):
        uri = b.get("uri")
        if uri is None:
            buffers.append(bin_chunk)
        elif uri.startswith("data:"):
            import base64
            buffers.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            buffers.append(open(os.path.join(base, uri), "rb").read())
    CT = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
    NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def acc(i):
        a = gl["accessors"][i]
        bv = gl["bufferViews"][a["bufferView"]]
        buf = buffers[bv["buffer"]]
        dt = np.dtype(CT[a["componentType"]])
        nc = NC[a["type"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride", 0) or dt.itemsize * nc
        raw = np.frombuffer(buf, np.uint8, stride * (a["count"] - 1) + dt.itemsize * nc, off)
        out = np.lib.stride_tricks.as_strided(raw, (a["count"], stride), (stride, 1))[:, :dt.itemsize * nc]
        arr = np.frombuffer(out.tobytes(), dt).reshape(a["count"], nc).astype(np.float64)
        if a.get("normalized") and dt.kind in "iu":
            arr /= np.iinfo(dt).max
        return arr

    def image_file(ti):
        tex = gl["textures"][ti]
        img = gl["images"][tex["source"]]
        if "uri" in img and not img["uri"].startswith("data:"):
            return os.path.join(base, img["uri"])
        if "uri" in img:
            import base64
            blob = base64.b64decode(img["uri"].split(",", 1)[1])
        else:
            bv = gl["bufferViews"][img["bufferView"]]
            blob = buffers[bv["buffer"]][bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]]
        import io
        return Image.open(io.BytesIO(blob))

    def node_matrix(nd):
        if "matrix" in nd:
            return np.array(nd["matrix"], float).reshape(4, 4).T
        m = np.eye(4)
        if "scale" in nd:
            m = np.diag([*nd["scale"], 1.0]) @ m
        if "rotation" in nd:
            x, y, z, w = nd["rotation"]
            r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            R = np.eye(4)
            R[:3, :3] = r
            m = R @ m
        if "translation" in nd:
            T = np.eye(4)
            T[:3, 3] = nd["translation"]
            m = T @ m
        return m
    meshes = []

    def visit(ni, parent):
        nd = gl["nodes"][ni]
        M = parent @ node_matrix(nd)
        if "mesh" in nd:
            gm = gl["meshes"][nd["mesh"]]
            mesh = Mesh(nd.get("name") or gm.get("name") or "objekt%d" % ni)
            for pr in gm["primitives"]:
                if pr.get("mode", 4) != 4:
                    continue
                at = pr["attributes"]
                P = acc(at["POSITION"])
                P = (np.c_[P, np.ones(len(P))] @ M.T)[:, :3]
                UV = acc(at["TEXCOORD_0"]) if "TEXCOORD_0" in at else np.zeros((len(P), 2))
                C = acc(at["COLOR_0"]) if "COLOR_0" in at else np.ones((len(P), 4))
                if C.shape[1] == 3:
                    C = np.c_[C, np.ones(len(C))]
                mat, col = "default", np.ones(4)
                if "material" in pr:
                    mi = gl["materials"][pr["material"]]
                    mat = mi.get("name") or "mat%d" % pr["material"]
                    pbr = mi.get("pbrMetallicRoughness", {})
                    col = np.array(pbr.get("baseColorFactor", [1, 1, 1, 1]))
                    if "baseColorTexture" in pbr:
                        mesh.textures[mat] = image_file(pbr["baseColorTexture"]["index"])
                C = np.clip(C * col * 255, 0, 255)
                I = acc(pr["indices"]).astype(int).ravel() if "indices" in pr else np.arange(len(P))
                for k in range(0, len(I) - 2, 3):
                    t = I[k:k + 3]
                    mesh.add(mat, P[t], UV[t], C[t])
            if mesh.tris:
                meshes.append(mesh)
        for c in nd.get("children", []):
            visit(c, M)
    scene = gl.get("scenes", [{}])[gl.get("scene", 0)] if gl.get("scenes") else {"nodes": list(range(len(gl.get("nodes", []))))}
    for ni in scene.get("nodes", []):
        visit(ni, np.eye(4))
    return meshes, "y"


# ------------------------------------------------------------------ FBX (binary)
def _fbx_nodes(d, o, ver, end):
    out = []
    w = 8 if ver >= 7500 else 4
    while o < end:
        if w == 8:
            eo, np_, plen = struct.unpack_from("<QQQ", d, o)
        else:
            eo, np_, plen = struct.unpack_from("<III", d, o)
        nl = d[o + 3 * w]
        if eo == 0:
            break
        name = d[o + 3 * w + 1:o + 3 * w + 1 + nl].decode("latin-1")
        p = o + 3 * w + 1 + nl
        props = []
        for _ in range(np_):
            t = chr(d[p])
            p += 1
            if t in "YCILFD":
                f = {"Y": "<h", "C": "<?", "I": "<i", "L": "<q", "F": "<f", "D": "<d"}[t]
                props.append(struct.unpack_from(f, d, p)[0])
                p += struct.calcsize(f)
            elif t in "SR":
                ln = struct.unpack_from("<I", d, p)[0]
                v = d[p + 4:p + 4 + ln]
                props.append(v.decode("latin-1") if t == "S" else v)
                p += 4 + ln
            elif t in "fdlibc":
                n, enc, ln = struct.unpack_from("<III", d, p)
                raw = d[p + 12:p + 12 + ln]
                if enc == 1:
                    raw = zlib.decompress(raw)
                dt = {"f": "<f4", "d": "<f8", "l": "<i8", "i": "<i4", "b": "?", "c": "u1"}[t]
                props.append(np.frombuffer(raw, dt, n))
                p += 12 + ln
            else:
                raise ValueError("FBX: unbekannter Eigenschaftstyp %r" % t)
        children = _fbx_nodes(d, p, ver, eo) if p < eo else []
        out.append((name, props, children))
        o = eo
    return out


def _find(nodes, name):
    return [n for n in nodes if n[0] == name]


def read_fbx(path):
    d = open(path, "rb").read()
    if not d.startswith(b"Kaydara FBX Binary"):
        raise SystemExit("FBX im Textformat wird nicht unterstützt - bitte als binäres FBX oder als glTF speichern.")
    ver = struct.unpack_from("<I", d, 23)[0]
    top = _fbx_nodes(d, 27, ver, len(d))
    up, unit = "y", 1.0
    for gs in _find(top, "GlobalSettings"):
        for p70 in _find(gs[2], "Properties70"):
            for P in p70[2]:
                if P[1][0] == "UpAxis":
                    up = {1: "y", 2: "z"}.get(P[1][4], "y") if isinstance(P[1][4], int) else "y"   # 0 X, 1 Y, 2 Z
                if P[1][0] == "UnitScaleFactor":
                    unit = float(P[1][4]) / 100.0          # FBX units are cm -> m
    objs = {}
    for ob in _find(top, "Objects"):
        for n in ob[2]:
            objs[n[1][0]] = n
    conns = []
    for cs in _find(top, "Connections"):
        for c in cs[2]:
            conns.append((c[1][0], c[1][1], c[1][2]))           # type, child, parent
    parent_of = {}
    for t, ch, par in conns:
        parent_of.setdefault(ch, []).append(par)

    def props70(n):
        out = {}
        for p70 in _find(n[2], "Properties70"):
            for P in p70[2]:
                out[P[1][0]] = P[1][4:]
        return out

    def model_matrix(mid):
        m = np.eye(4)
        node = objs.get(mid)
        if not node:
            return m
        pr = props70(node)
        t = pr.get("Lcl Translation", (0, 0, 0))
        r = [math.radians(v) for v in pr.get("Lcl Rotation", (0, 0, 0))]
        s = pr.get("Lcl Scaling", (1, 1, 1))
        cx, sx, cy, sy, cz, sz = math.cos(r[0]), math.sin(r[0]), math.cos(r[1]), math.sin(r[1]), math.cos(r[2]), math.sin(r[2])
        Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
        Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
        m[:3, :3] = (Rz @ Ry @ Rx) @ np.diag(s)                   # FBX default order XYZ
        m[:3, 3] = t
        for par in parent_of.get(mid, []):
            if par in objs and objs[par][0] == "Model":
                return model_matrix(par) @ m
        return m

    def texture_of(mat_id):
        for t, ch, par in conns:
            if par == mat_id and ch in objs and objs[ch][0] == "Texture":
                tx = objs[ch]
                for key in ("RelativeFilename", "FileName"):
                    f = _find(tx[2], key)
                    if f and f[0][1] and f[0][1][0]:
                        cand = f[0][1][0]
                        for c in (os.path.join(os.path.dirname(path), cand), cand,
                                  os.path.join(os.path.dirname(path), os.path.basename(cand.replace("\\", "/")))):
                            if os.path.exists(c):
                                return c
        return None
    meshes = []
    for gid, g in objs.items():
        if g[0] != "Geometry" or len(g[1]) < 3 or g[1][2] != "Mesh":
            continue
        V = _find(g[2], "Vertices")
        PV = _find(g[2], "PolygonVertexIndex")
        if not V or not PV:
            continue
        V = np.asarray(V[0][1][0], float).reshape(-1, 3)
        PV = np.asarray(PV[0][1][0], int)
        uv_v = uv_i = None
        uv_map = "ByPolygonVertex"
        for le in _find(g[2], "LayerElementUV")[:1]:
            uv_v = np.asarray(_find(le[2], "UV")[0][1][0], float).reshape(-1, 2)
            mi_ = _find(le[2], "MappingInformationType")
            uv_map = mi_[0][1][0] if mi_ else uv_map
            ri = _find(le[2], "ReferenceInformationType")
            if ri and ri[0][1][0] == "IndexToDirect":
                uv_i = np.asarray(_find(le[2], "UVIndex")[0][1][0], int)
        mats_poly = None
        for le in _find(g[2], "LayerElementMaterial")[:1]:
            mm = _find(le[2], "Materials")
            mp = _find(le[2], "MappingInformationType")
            if mm and (not mp or mp[0][1][0] != "AllSame"):
                mats_poly = np.asarray(mm[0][1][0], int)
        model_ids = [p for p in parent_of.get(gid, []) if p in objs and objs[p][0] == "Model"]
        mid = model_ids[0] if model_ids else None
        mat_ids = [ch for t, ch, par in conns if par == mid and ch in objs and objs[ch][0] == "Material"] if mid else []
        M = model_matrix(mid) if mid else np.eye(4)
        Vw = (np.c_[V, np.ones(len(V))] @ M.T)[:, :3]
        name = (objs[mid][1][1].split("\x00")[0] if mid else "objekt") or "objekt"
        mesh = Mesh(name)
        poly, corner, pi = [], 0, 0
        for k, raw in enumerate(PV):
            vi = raw if raw >= 0 else ~raw
            poly.append((vi, corner))
            corner += 1
            if raw < 0:
                mi_ = int(mats_poly[pi]) if mats_poly is not None and pi < len(mats_poly) else 0
                mat_id = mat_ids[mi_] if mi_ < len(mat_ids) else None
                mat = (objs[mat_id][1][1].split("\x00")[0] if mat_id else "default") or "default"
                if mat_id and mat not in mesh.textures:
                    tf = texture_of(mat_id)
                    if tf:
                        mesh.textures[mat] = tf
                for j in range(1, len(poly) - 1):
                    tri = (poly[0], poly[j], poly[j + 1])
                    P = np.array([Vw[a] for a, _c in tri])
                    if uv_v is not None:
                        key = [(c if uv_map == "ByPolygonVertex" else a) for a, c in tri]
                        UV = np.array([uv_v[uv_i[q]] if uv_i is not None else uv_v[q] for q in key])
                    else:
                        UV = np.zeros((3, 2))
                    mesh.add(mat, P, UV, np.full((3, 4), 255.0))
                poly = []
                pi += 1
        if mesh.tris:
            meshes.append(mesh)
    for m in meshes:                                            # FBX cm -> m (UnitScaleFactor)
        for mat in m.tris:
            m.tris[mat] = [(P * unit, UV, C) for P, UV, C in m.tris[mat]]
    return meshes, up


# ------------------------------------------------------------------ writing
def to_png(src, dst):
    img = src if isinstance(src, Image.Image) else Image.open(src)
    img.convert("RGBA").save(dst)


HERKUNFT = os.path.join(LIB, "_" + GAME, "herkunft.json")


def herkunft_lesen():
    """model name -> {"art": "selbst"} or {"art": "spiel", "quelle": "<game / mod>"} (07.12.: only self-made
    models go into recipes; for the statement the user is responsible)"""
    try:
        return json.load(open(HERKUNFT, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def herkunft_merken(name, art, quelle=""):
    h = herkunft_lesen()
    h[name] = {"art": art, **({"quelle": quelle} if art == "spiel" else {})}
    os.makedirs(os.path.dirname(HERKUNFT), exist_ok=True)
    json.dump(h, open(HERKUNFT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def import_file(path, name=None, scale=1.0, up=None, per_object=False, herkunft=None, quelle=""):
    ext = os.path.splitext(path)[1].lower()
    reader = {".obj": read_obj, ".gltf": read_gltf, ".glb": read_gltf, ".fbx": read_fbx}.get(ext)
    if not reader:
        raise SystemExit("Format %s wird nicht unterstützt (OBJ, glTF, GLB, FBX)." % ext)
    meshes, file_up = reader(path)
    flip_v = ext != ".gltf" and ext != ".glb"          # glTF: v already downwards; OBJ / FBX: upwards
    up = up or file_up
    name = safe(name or os.path.splitext(os.path.basename(path))[0])
    tdir = os.path.join(LIB, "_" + GAME, "textures", name)
    mdir = os.path.join(LIB, "_" + GAME, "models")
    shutil.rmtree(tdir, ignore_errors=True)
    os.makedirs(tdir, exist_ok=True)
    os.makedirs(mdir, exist_ok=True)
    R = np.eye(3) if up == "y" else np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)   # Z-up -> Y-up
    groups = [[m] for m in meshes] if per_object else [meshes]
    models, ntri, ntex = [], 0, 0
    for grp in groups:
        mats, meshes_out = [], []
        for m in grp:
            for mat, tris in m.tris.items():
                key = safe(name + "_" + mat).lower()
                if key not in mats:
                    mats.append(key)
                    tex = m.textures.get(mat)
                    if tex is not None:
                        try:
                            to_png(tex, os.path.join(tdir, key + ".png"))
                            ntex += 1
                        except OSError as e:
                            print("Textur nicht lesbar:", tex, e)
                out = []
                for P, UV, C in tris:
                    Q = (np.asarray(P, float) @ R.T) * scale
                    out.append(tuple((tuple(map(float, Q[k])), (float(UV[k][0]), (1.0 - float(UV[k][1])) if flip_v else float(UV[k][1])),
                                      tuple(int(round(x)) for x in np.clip(C[k], 0, 255))) for k in range(3)))
                meshes_out.append({"material": mats.index(key), "tris": out})
                ntri += len(out)
        mname = name if not per_object else safe(grp[0].name)
        models.append((mname, {"materials": [{"texture": k} for k in mats], "meshes": meshes_out}))
    n = model_library.write_archive_models(os.path.join(mdir, name), models)
    if herkunft in ("selbst", "spiel"):
        herkunft_merken(name, herkunft, quelle)
    print("Import: %s -> _import/models/%s (%d Modell(e), %d Dreiecke, %d Texturen)" % (os.path.basename(path), name, n, ntri, ntex))
    import library_index
    library_index.main()
    return name


def main():
    a = sys.argv[1:]
    if not a:
        raise SystemExit(__doc__)
    opt = {"name": None, "scale": 1.0, "up": None, "herkunft": None, "quelle": ""}
    files, i = [], 0
    while i < len(a):
        if a[i] in ("--name", "--scale", "--up", "--herkunft", "--quelle"):
            opt[a[i][2:]] = float(a[i + 1]) if a[i] == "--scale" else a[i + 1]
            i += 2
        elif a[i] == "--pro-objekt":
            opt["per_object"] = True
            i += 1
        else:
            files.append(a[i])
            i += 1
    for f in files:
        import_file(f, opt["name"] if len(files) == 1 else None, opt["scale"], opt["up"], opt.get("per_object", False),
                    opt["herkunft"], opt["quelle"])


if __name__ == "__main__":
    main()

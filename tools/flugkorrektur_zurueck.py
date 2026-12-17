"""flugkorrektur_zurueck.py [--schreiben] [strecke ...]: A3 ring chains + A5 ramp rotation of the slot tracks
(strecken/zielplaetze.json, places X-3 / X-4) computed with tools/flugkorrektur.py on the collision of the last
export (<track>/spielkollision.bin) and - only with --schreiben - written back into route.json (user decision
15.12. "Variante 2 finde ich einfacher.").
Rules: backup of the whole file before (work/korrektur_sicherung/<track>_<time>.json); only ring pos/yaw/pitch
and ramp heading change, every other field stays as it was; log work/korrektur_sicherung/protokoll_<time>.md.
Never while BOOST has the track open (ask the main session first)."""
import json
import os
import shutil
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import flugkorrektur as fk  # noqa: E402

SICH = os.path.join(ROOT, "work", "korrektur_sicherung")


def strecken(args):
    if args:
        return args
    z = json.load(open(os.path.join(ROOT, "strecken", "zielplaetze.json"), encoding="utf-8"))["plaetze"]
    return [z[k]["strecke"] for k in sorted(z) if int(k.split("-")[1]) >= 3]


def dumps_wie(roh, obj):
    """serialise like the file was written (indent / ascii guessed, checked by round trip)"""
    for ind in (2, 1, None, 4):
        for asc in (False, True):
            t = json.dumps(json.loads(roh), indent=ind, ensure_ascii=asc)
            if t == roh or t + "\n" == roh:
                return json.dumps(obj, indent=ind, ensure_ascii=asc) + ("\n" if t + "\n" == roh else "")
    return None


def main():
    schreiben = "--schreiben" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    zeit = time.strftime("%Y%m%d_%H%M%S")
    prot = ["# Flug-/Rampenkorrektur %s (%s)" % (zeit, "geschrieben" if schreiben else "Probelauf"), ""]
    for tr in strecken(args):
        src = os.path.join(ROOT, "strecken", tr)
        rp = os.path.join(src, "route.json")
        roh = open(rp, encoding="utf-8").read()
        r = json.loads(roh)
        sc = float(r.get("scale", 7))
        if not os.path.exists(os.path.join(src, "spielkollision.bin")):
            prot.append("## %s: keine spielkollision.bin (erst exportieren)" % tr)
            continue
        K = fk.kollision_aus_ordner(src, sc)
        objs, log, pr = fk.ringe_korrigieren(r, K)
        aend, offen = fk.rampen_drehen(r, K)
        prot.append("## %s" % tr)
        for e in pr:
            prot.append("- Kette %d (%s): vorher %s, nachher %s; Ring 1 %s -> %s; Ausgang %s° -> %s°; Abstände %s; Höhen %s" % (
                e["kette"], e["start"] or "ohne Rampe", e["vorher"]["fehler"] or "ok", e["nachher"]["fehler"] or "ok",
                e["vorher"]["ring1"], e["nachher"]["ring1"], e["vorher"]["ausgang"], e["nachher"]["ausgang"],
                e["nachher"]["abstand"], e["nachher"]["dh"]))
        for e in log:
            prot.append("  - Ring %d.%d: pos %s -> %s, yaw %s -> %s, pitch %s -> %s" % (
                e["kette"], e["ring"], [round(c, 1) for c in e["alt"]["pos"]], [round(c, 1) for c in e["neu"]["pos"]],
                e["alt"]["yaw"], e["neu"]["yaw"], e["alt"]["pitch"], e["neu"]["pitch"]))
        for e in aend:
            prot.append("- Rampe %d (%s): heading %s° -> %s°; vorher Wand %d / Winkel %s°, nachher Wand %d / Winkel %s°" % (
                e["index"], e["id"], e["alt"], e["neu"], e["vorher"]["wand"], e["vorher"]["winkel"],
                e["nachher"]["wand"], e["nachher"]["winkel"]))
        for e in offen:
            prot.append("- Rampe %d (%s): NICHT lösbar (±30°), bleibt %s°; Wand %d, Winkel %s°" % (
                e["index"], e["id"], e["alt"], e["vorher"]["wand"], e["vorher"]["winkel"]))
        prot.append("")
        if schreiben and (log or aend):
            neu = json.loads(roh)
            for i, o in enumerate(neu.get("objects", [])):
                n_ = objs[i]
                if o.get("type") == fk.DASHRING and (o["pos"] != n_["pos"] or o.get("yaw") != n_.get("yaw")):
                    o["pos"], o["yaw"], o["pitch"] = n_["pos"], n_["yaw"], n_["pitch"]
            for e in aend:
                neu["ramps"][e["index"]]["heading"] = e["neu"]
            t = dumps_wie(roh, neu)
            if t is None:
                prot.append("**%s: Format nicht erkannt, NICHT geschrieben**" % tr)
                continue
            os.makedirs(SICH, exist_ok=True)
            shutil.copy2(rp, os.path.join(SICH, "%s_%s.json" % (tr, zeit)))
            open(rp, "w", encoding="utf-8", newline="").write(t)
    os.makedirs(SICH, exist_ok=True)
    pf = os.path.join(SICH, "protokoll_%s%s.md" % (zeit, "" if schreiben else "_probe"))
    open(pf, "w", encoding="utf-8").write("\n".join(prot) + "\n")
    print("\n".join(prot))
    print("Protokoll:", pf)


if __name__ == "__main__":
    main()

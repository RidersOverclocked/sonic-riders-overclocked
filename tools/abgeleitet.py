"""Derived images: own track textures computed from a game texture (brightened copy, alpha from brightness).
The result contains game pixels, so a recipe never carries it - it carries the step (source + kind) and the
receiver computes it from their own library. Same code as the build scripts use."""
import os

import numpy as np
from PIL import Image

import baukasten as bk


def glow(src, out, tint=None):
    """Mystic Jungle: brightened, more saturated copy of a glowing plant texture (optional tint)"""
    im = np.asarray(Image.open(src).convert("RGBA")).astype(np.float32)
    rgb = im[..., :3] / 255.0
    if tint:
        lum = rgb.mean(-1, keepdims=True)
        rgb = np.clip(lum * 1.6, 0, 1) * np.array(tint)
    grey = rgb.mean(-1, keepdims=True)
    rgb = np.clip(grey + (rgb - grey) * 1.5, 0, 1)            # saturation
    rgb = 1 - (1 - rgb) ** 2.2                                 # lift brightness
    im[..., :3] = rgb * 255
    Image.fromarray(im.astype(np.uint8), "RGBA").save(out)


def flamme(src, out):
    """Oasis Ruins: additive fire texture -> alpha from brightness"""
    im = np.array(Image.open(src).convert("RGBA")).astype(float)
    a = np.clip(im[..., :3].max(2) * 1.6, 0, 255)
    im[..., 3] = a
    im[..., :3] = np.clip(im[..., :3] * 255.0 / np.maximum(a[..., None], 1), 0, 255)
    Image.fromarray(im.astype(np.uint8)).save(out)


def toenung(src, out, color, amount):
    """night/colour tint of the track build (baukasten.bake, plan "tint"), same formula, pixel-identical -
    18.12. (1.0.1): Mystic's red plank path uses the tinted tex/n1_3011.png as an own surface texture"""
    tc = np.array([int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    a = np.asarray(Image.open(src).convert("RGBA"), np.float32)
    a[..., :3] = np.clip(a[..., :3] * (1 - amount) + a[..., :3] * tc * 1.6 * amount, 0, 255)
    Image.fromarray(a.astype(np.uint8), "RGBA").save(out)


ARTEN = {"glow": glow, "flamme": flamme, "toenung": toenung}


def erzeugen(schritt, ordner):
    """schritt = {"pfad": file in the track folder, "art", "quelle": library path, "param": {...}}"""
    out = os.path.join(ordner, schritt["pfad"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    ARTEN[schritt["art"]](os.path.join(bk.LIB, schritt["quelle"]), out, **schritt.get("param", {}))
    return out


DATEI = "abgeleitet.json"


def merken(ordner, schritte):
    """record the steps in the track folder (replaces entries with the same file name)"""
    import json
    p = os.path.join(ordner, DATEI)
    alt = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []
    neu = {s["pfad"] for s in schritte}
    json.dump([s for s in alt if s["pfad"] not in neu] + schritte, open(p, "w", encoding="utf-8"), indent=1)


def lesen(ordner):
    import json
    p = os.path.join(ordner, DATEI)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []

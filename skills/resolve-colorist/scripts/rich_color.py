"""Cumulative SDR finishing LUTs for a verified native HSV S gain of 1.02."""
import argparse
from pathlib import Path

import numpy as np

from protected_look import smooth

STAGES = ("guard", "skin", "density", "tone")
LUMA = np.array([.2126, .7152, .0722])


def polar(rgb):
    y = rgb @ LUMA
    cb = (rgb[..., 2]-y)/1.8556
    cr = (rgb[..., 0]-y)/1.5748
    return y, np.hypot(cb, cr), np.degrees(np.arctan2(cr, cb))


def outside_skin(angle):
    # Feather a broad warm key. It can also protect warm objects.
    return smooth((np.abs((angle-119+180) % 360-180)-22)/18)


def chroma_sample(before, after):
    """Measure the same colored pixels on both sides, excluding warm hues."""
    if before.shape != after.shape:
        raise ValueError("Unaligned color samples")
    y, c, h = polar(before)
    keep = (outside_skin(h) == 1) & (c > .035) & (y > .1) & (y < .9)
    count = int(keep.sum())
    if not count:
        return dict(pixels=0, before=None, after=None)
    return dict(pixels=count, before=float(c[keep].mean()),
                after=float(polar(after[keep])[1].mean()))


def background_readings(before, after, index, mark, bounds):
    """Creative patches track intended changes separately from protected neutrals."""
    left, top, right, bottom = bounds
    readings = []
    for frame, x, y, radius in mark.get("background", []):
        if frame != index:
            continue
        if not 0 < radius <= min(x-left, right-x, y-top, bottom-y):
            raise ValueError("Background patch outside active picture")
        for f, u, v, r in mark.get("check", []) + mark.get("skin", []):
            if f == frame and max(abs(x-u), abs(y-v)) < radius+r:
                raise ValueError("Keep creative patches clear of skin and neutral samples")
        a, b = [rgb[y-radius:y+radius, x-radius:x+radius] for rgb in (before, after)]
        ya, ca, _ = polar(a.mean((0, 1)))
        yb, cb, _ = polar(b.mean((0, 1)))
        readings.append(dict(frame=index, x=x, y=y, before=float(ca), after=float(cb),
                             chroma_pct=float(100*(cb/ca-1)) if ca >= .02 else None,
                             luma_delta=float(yb-ya), outside_warm_key=chroma_sample(a,b)))
    return readings


def finish(native, stage, strength=1.0):
    """Input is normalized RGB after the HSV node. Each stage replaces the prior LUT."""
    if stage not in STAGES or not 0 <= strength <= 1:
        raise ValueError("Check stage and strength")
    # Invert the native S gain locally where the warm key protects skin.
    v = native.max(axis=-1, keepdims=True)
    base = v + (native-v)/1.02
    y, c, h = polar(base)
    key = outside_skin(h)
    # High-chroma reds overlap skin hues. Open the key only beyond typical skin chroma.
    red = smooth((c-.19)/.06)*smooth((115-h)/12)*smooth((h-65)/20)
    key = np.maximum(key, red)
    result = native
    if stage != "guard":
        result = base + key[..., None]*(native-base)
    if stage in ("density", "tone"):
        weight = key * strength * smooth((c-.052)/.052)
        weight *= smooth((y-.055)/.15)*smooth((.96-y)/.17)
        # Deeper greens and blues, more restrained reds near the warm key.
        r, g, b = np.moveaxis(base, -1, 0)
        boost = .13 + .10*smooth((np.maximum(g,b)-r)/.13)
        result = result + (weight*boost)[..., None]*(base-y[..., None])
        if stage == "tone":
            # Lower colorful midtones gently, preserving whites and near blacks.
            result = result + (weight*(.045*(y-.45)-.022))[..., None]
    # Smooth toe and shoulder with unit slope at the join.
    low = .022 + .043*np.exp(np.minimum(result-.065, 0)/.043)
    high = .978 - .043*np.exp(np.minimum(.935-result, 0)/.043)
    return np.where(result < .065, low, np.where(result > .935, high, result))


def write_cube(path, stage, strength):
    b, g, r = np.mgrid[0:1:65j, 0:1:65j, 0:1:65j]
    rgb = np.stack((r,g,b), axis=-1).reshape(-1,3)
    values = finish(rgb, stage, strength)
    with path.open("x") as f:
        np.savetxt(f, values, fmt="%.7f", header="LUT_3D_SIZE 65", comments="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("output", type=Path)
    parser.add_argument("--strength", type=float, default=1.)
    args = parser.parse_args()
    write_cube(args.output, args.stage, args.strength)

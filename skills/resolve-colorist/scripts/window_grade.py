"""Outside-window SDR density and measured holdout coverage in Resolve proofs."""
import argparse
import json
from pathlib import Path

import av
import numpy as np

from protected_look import smooth
from rich_color import polar, outside_skin


def outside(rgb, strength, *, shape=True):
    """Follow native HSV and the skin/guard LUT. Apply outside tracked faces only."""
    if not 0 <= strength <= 1:
        raise ValueError("Choose a strength in [0,1]")
    y, c, h = polar(rgb)
    # A secondary warm roll-off reduces spill on hands and incidental faces.
    cool = outside_skin(h)
    red = smooth((c-.19)/.065)*smooth((117-h)/12)*smooth((h-60)/30)
    palette = np.maximum(cool, red)
    amount = strength*smooth((c-.055)/.055)*smooth((y-.06)/.16)*smooth((.97-y)/.16)
    boost = amount*(.045 + .36*palette)
    delta = boost[..., None]*(rgb-y[..., None])
    if shape:
        # Subtract more light from dense midtones, tapering at both ends.
        delta -= (boost*(.115+.075*(.45-y)))[..., None]
    value = rgb + delta
    toe = .021 + .044*np.exp(np.minimum(value-.065,0)/.044)
    shoulder = .979 - .044*np.exp(np.minimum(.935-value,0)/.044)
    rolled = np.where(value < .065, toe, np.where(value > .935, shoulder, value))
    return rgb + strength*(rolled-value) + delta


def inspect_matte(mattes, marks):
    """Input is face protection, with 1 meaning complete exclusion of the look."""
    rows = []
    index = 0
    for shot in marks:
        flags, samples, trail = set(), [], []
        points = shot["skin"]
        if len({p[0] for p in points}) < 2:
            raise ValueError("Require skin samples across the shot")
        for _ in range(shot["frames"]):
            matte = next(mattes, None)
            if matte is None:
                raise ValueError("Short matte proof")
            height, width = matte.shape
            l,t,r,b = [round(v*s) for v,s in zip(shot["crop"],(width,height)*2,strict=True)]
            if not (0 <= l < r <= width and 0 <= t < b <= height):
                raise ValueError("Invalid crop")
            active = matte[t:b,l:r]
            yy,xx = np.nonzero(active > .5)
            if not len(xx) or len(xx) == active.size:
                flags.add("missing or full matte")
                trail.append(None)
            else:
                trail.append([float(xx.mean()+l), float(yy.mean()+t)])
            for frame,x,y,size in points:
                if frame != index:
                    continue
                if not 0 < size <= min(x-l,r-x,y-t,b-y):
                    raise ValueError("Skin mark outside active picture")
                coverage = float(matte[y-size:y+size,x-size:x+size].mean())
                samples.append(dict(frame=index,x=x,y=y,protected=coverage))
                if coverage < .95:
                    flags.add("unprotected skin")
            index += 1
        if len(samples) != len(points):
            raise ValueError("Skin mark outside shot")
        centers = [p for p in trail if p]
        if not centers or np.ptp(centers,axis=0).max() < 1:
            flags.add("static matte")
        rows.append(dict(id=shot["id"], flags=sorted(flags), samples=samples, centers=trail))
    if next(mattes,None) is not None:
        raise ValueError("Long matte proof")
    return rows


def decode_mattes(black, white):
    # Identical upstream image and inverted key. White minus black is look opacity.
    with av.open(str(black)) as a, av.open(str(white)) as b:
        streams = [c.streams.video[0] for c in (a,b)]
        if not streams[0].average_rate or streams[0].average_rate != streams[1].average_rate:
            raise ValueError("Mismatched frame rates")
        for x,y in zip(a.decode(video=0),b.decode(video=0),strict=True):
            if x.time is None or x.time != y.time or (x.width,x.height)!=(y.width,y.height):
                raise ValueError("Mismatched matte frames")
            low,high = [f.to_ndarray(format="gray").astype(np.float32) for f in (x,y)]
            if (low-high).max() > 8:
                raise ValueError("Check black and white pass order")
            yield np.clip(1-(high-low)/255,0,1)


def blanking(width, height, left, right):
    """Restore baked black side bars only at the measured raster size."""
    if not (height > 0 and 0 < left < right < width):
        raise ValueError("Check pillarbox geometry")
    return """__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B) {
    if (p_Width == %d && p_Height == %d && (p_X < %d || p_X >= %d)) return make_float3(0.0f,0.0f,0.0f);
    return make_float3(p_R,p_G,p_B);
}""" % (width, height, left, right)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="action", required=True)
    matte = cmds.add_parser("matte")
    for name in ("marks","black","white","output"):
        matte.add_argument(name,type=Path)
    cube = cmds.add_parser("cube")
    cube.add_argument("output",type=Path)
    cube.add_argument("--strength",type=float,default=1.)
    cube.add_argument("--chroma-only",action="store_true")
    bars = cmds.add_parser("bars")
    for name in ("width", "height", "left", "right"):
        bars.add_argument(name, type=int)
    cmds.add_parser("diagnostics").add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.action == "bars":
        print(blanking(args.width, args.height, args.left, args.right))
        return 0
    if args.action == "diagnostics":
        args.folder.mkdir()
        for value, name in enumerate(("Black", "White")):
            (args.folder / (name+".cube")).write_text("LUT_3D_SIZE 2\n" + (f"{value} {value} {value}\n"*8))
        return 0
    if args.action == "matte":
        rows = inspect_matte(decode_mattes(args.black,args.white), json.loads(args.marks.read_text()))
        with args.output.open("x") as f:
            json.dump(rows,f,indent=2)
        return int(any(row["flags"] for row in rows))
    b,g,r = np.mgrid[0:1:65j,0:1:65j,0:1:65j]
    rgb = np.stack((r,g,b),axis=-1).reshape(-1,3)
    data = outside(rgb,args.strength,shape=not args.chroma_only)
    with args.output.open("x") as f:
        np.savetxt(f,data,fmt="%.7f",header="LUT_3D_SIZE 65",comments="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

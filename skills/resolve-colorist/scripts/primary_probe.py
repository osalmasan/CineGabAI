"""Sample marked regions on verified video-range SDR proofs. No editor access."""
import argparse
import json
from math import atan2, degrees, hypot
from pathlib import Path

import av
import numpy as np


def apply_gain(linear_rgb, gain):
    """Multiply verified linear-light arrays without clipping or transfer conversion."""
    rgb = np.asarray(linear_rgb, dtype=float)
    scale = np.asarray(gain, dtype=float)
    if (rgb.ndim != 3 or rgb.shape[-1] != 3 or scale.shape != (3,)
            or not np.isfinite(rgb).all() or not np.isfinite(scale).all() or min(scale) <= 0):
        raise ValueError("Require linear RGB and positive channel gains")
    return rgb * scale


def measure(rgb, boxes):
    """Return Rec.709 display patch vectors using positive Cb as zero degrees."""
    h, w, channels = rgb.shape
    if channels != 3:
        raise ValueError("Expected RGB")
    result, bounds = {}, []
    for name in ("subject", "background"):
        box = boxes[name]
        if len(box) != 4 or any(type(v) is not int for v in box):
            raise ValueError("Expected pixel x,y,width,height")
        x, y, dx, dy = box
        if not (0 <= x <= w-dx and 0 <= y <= h-dy and min(dx,dy) >= 3):
            raise ValueError("Invalid region")
        for l, t, r, b in bounds:
            if x < r and x+dx > l and y < b and y+dy > t:
                raise ValueError("Overlapping regions")
        bounds.append((x,y,x+dx,y+dy))
        patch = rgb[y:y+dy,x:x+dx]
        if not np.isfinite(patch).all() or patch.min() <= 0 or patch.max() >= 1:
            raise ValueError("Clipped or invalid patch")
        r, g, b = np.median(patch,axis=(0,1))
        luma = .2126*r + .7152*g + .0722*b
        cb, cr = (b-luma)/1.8556, (r-luma)/1.5748
        result[name] = [degrees(atan2(cr,cb)) % 360, hypot(cb,cr)]
    return result


def scan(spec):
    if spec.get("video_range_709_verified") is not True:
        raise ValueError("Verify SDR output, matrix and range")
    marks = spec["marks"]
    wanted = {m["frame"]:m for m in marks}
    if (len(wanted) != len(marks) or len(marks) < 2 or
            any(type(i) is not int or i < 0 for i in wanted)):
        raise ValueError("Mark two or more distinct frames")
    result = dict(subject=[],background=[],background_id=spec["background_id"])
    with av.open(str(Path(spec["proof"]).resolve(strict=True))) as video:
        for i, frame in enumerate(video.decode(video=0)):
            if i not in wanted:
                continue
            if frame.color_range != 1 or frame.colorspace not in (1,2):
                raise ValueError("Conflicting proof metadata")
            buf = frame.reformat(format="rgb48le",src_colorspace="ITU709")
            values = measure(buf.to_ndarray()/65535, wanted.pop(i))
            for key,v in values.items():
                result[key].append(v)
            if not wanted:
                return result
    raise ValueError("Missing proof frames")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec",type=Path)
    print(json.dumps(scan(json.loads(parser.parse_args().spec.read_text()))))

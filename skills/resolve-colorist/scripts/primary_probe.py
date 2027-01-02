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


def endpoints(rgb):
    """Fractions at each uint16 endpoint per channel and across any channel."""
    r, g, b = rgb.transpose(2, 0, 1)
    result = []
    for code in (0, 65535):
        x, y, z = r == code, g == code, b == code
        result.append([x.mean(), y.mean(), z.mean(), (x | y | z).mean()])
    return np.array(result)


def pixels(path):
    with av.open(str(Path(path).resolve(strict=True))) as video:
        for frame in video.decode(video=0):
            if frame.color_range != 1 or frame.colorspace not in (1, 2) or frame.pts is None:
                raise ValueError("Require timed video-range Rec.709 proof")
            rgb = frame.reformat(format="rgb48le", src_colorspace="ITU709").to_ndarray()
            yield (frame.time, frame.width, frame.height), rgb


def readings(path):
    for stamp, rgb in pixels(path):
        yield stamp, endpoints(rgb)


def gamma_probe(spec):
    """Measure decoded response to a gamma-only change with matching RGB Gain."""
    paths = spec["gamma_proofs"]
    if (spec.get("video_range_709_verified") is not True or
            spec.get("only_gamma_changed") is not True or
            set(paths) != {"linear", "default"} or
            Path(paths["linear"]).resolve() == Path(paths["default"]).resolve()):
        raise ValueError("Verify paired Gamma settings and distinct SDR proofs")
    total, count = 0., 0
    for (ta, a), (tb, b) in zip(pixels(paths["default"]), pixels(paths["linear"]), strict=True):
        if ta != tb or a.shape != b.shape:
            raise ValueError("Align Gamma frames")
        total += float(np.abs(np.subtract(a, b, dtype=np.int32)).mean()) / 65535
        count += 1
    if not count or count != spec["frames"]:
        raise ValueError("Incomplete Gamma proof")
    return dict(clip=spec["clip"], gain=spec["gain"], frames=count,
                only_gamma_changed=True, mean_delta=round(total/count, 10))


def channel_scans(spec):
    from itertools import zip_longest

    proofs = spec["proofs"]
    methods = ["primaries_offset", "linear_gain"]
    if spec.get("linear_unavailable"):
        methods.pop()
    if (spec.get("video_range_709_verified") is not True or
            set(proofs) != {"preserve", *methods} or
            len({Path(p).resolve() for p in proofs.values()}) != len(proofs)):
        raise ValueError("Supply distinct verified control and candidate proofs")
    peaks = {k: np.zeros((2, 4)) for k in methods}
    streams = [readings(proofs[k]) for k in ["preserve", *methods]]
    count = 0
    for group in zip_longest(*streams):
        if None in group or any(item[0] != group[0][0] for item in group):
            raise ValueError("Mismatched proof length, timing or size")
        for method, (_, values) in zip(methods, group[1:]):
            peaks[method] = np.maximum(peaks[method], values - group[0][1])
        count += 1
    if not count or count != spec["frames"]:
        raise ValueError("Incomplete shot")
    return {k: dict(clip=spec["clip"], base=spec["base"], frames=count, method=k,
                    low=v[0].round(12).tolist(), high=v[1].round(12).tolist())
            for k, v in peaks.items()}


def scan(spec):
    if "gamma_proofs" in spec:
        return {"gamma_test": gamma_probe(spec)}
    if "proofs" in spec:
        return {"channel_scans": channel_scans(spec)}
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

"""Independent density proofs from matching Rec.709 renders."""
import argparse
import json
from pathlib import Path

import av
import numpy as np

from pipeline import PACK, proof, add_review, digest, verified_file
from rich_color import background_readings
from window_check import distance


def native_template(folder=PACK):
    """Local unity HSV still verified by an independent 360-frame grade reload."""
    return verified_file(folder / "native-hsv-03ad746e.drx",
                         "03ad746ec3b84da3b1613db65b9387c28b2aaa65cc82e15274b81e514e86e626")


def hsv_source(gain):
    """Equivalent to scaling HSV S at constant H and V, for normalized SDR."""
    if not 1 < gain <= 1.2:
        raise ValueError("Use a modest saturation gain above 1 and at most 1.2")
    return """
__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B) {
    float r = p_R, g = p_G, b = p_B;
    float v = _fmaxf(r, _fmaxf(g,b));
    float low = _fminf(r, _fminf(g,b));
    if (low < 0.0f || v > 1.0f || v == low) return make_float3(r,g,b);
    float k = _fminf(%0.6ff, v/(v-low));
    return make_float3(v-k*(v-r), v-k*(v-g), v-k*(v-b));
}
""" % gain


def summarize(report, marks):
    add_review(report, marks)
    rows = []
    for shot, review, mark in zip(report["shots"], report["review"], marks, strict=True):
        flags = {issue for _, issue in review["issues"]}
        samples = shot["skin"]
        valid = [(p["before"], p["after"]) for p in samples
                 if p["before"]["angle"] is not None and p["after"]["angle"] is not None]
        if not valid or len(valid) != len(samples) or mark.get("skin_hold"):
            status = "unverified"
            flags.add(mark.get("skin_hold") or "insufficient skin evidence")
        else:
            status = "review" if any(f.startswith("skin ") for f in flags) else "within limits"
        if all(f["before"] == f["after"] for f in shot["frames"]):
            flags.add("no measurable response")
        rows.append(dict(id=shot["id"], scene=mark.get("scene"), skin=status,
                         valid=len(valid), samples=len(samples), flags=sorted(flags),
                         max_hue_deg=max((distance(a["angle"], b["angle"]) for a,b in valid), default=None),
                         max_luma=max((abs(b["luma"]-a["luma"]) for a,b in valid), default=None),
                         max_chroma_pct=max((100*abs(b["chroma"]/a["chroma"]-1) for a,b in valid), default=None),
                         **{key+"_delta": shot["after"][key]-shot["before"][key]
                            for key in ("mid","low","high","chroma90")}))
    return rows


def rgb_signal(frame):
    """Keep excursions beyond legal video levels visible before RGB clamping."""
    if frame.format.name != "yuv444p12le":
        raise ValueError("Use 12-bit video-range Rec.709 4:4:4 proofs")
    y, cb, cr = (np.ndarray((frame.height, frame.width), dtype="<u2", buffer=plane,
                            strides=(plane.line_size, 2)).astype(np.float64)
                 for plane in frame.planes)
    y = (y - 256) / 3504
    cb = (cb - 2048) / 3584
    cr = (cr - 2048) / 3584
    r = y + 1.5748 * cr
    b = y + 1.8556 * cb
    g = y - (.2126 * 1.5748 * cr + .0722 * 1.8556 * cb) / .7152
    return np.stack((r, g, b), axis=-1)


def excursions(a, b):
    """Count new per-channel endpoint crossings even if other pixels recover."""
    def counts(mask):
        return [int(np.count_nonzero(mask[..., i])) for i in range(3)]
    return dict(high=counts((b >= 1) & (a < 1)), low=counts((b <= 0) & (a > 0)))


def check_limits(control, candidate, marks, report):
    with av.open(str(control)) as a, av.open(str(candidate)) as b:
        pairs = zip(a.decode(video=0), b.decode(video=0), strict=True)
        index = 0
        for mark, shot in zip(marks, report["shots"], strict=True):
            if any(not index <= p[0] < index+len(shot["frames"]) for p in mark.get("background", [])):
                raise ValueError("Background patch outside shot")
            for row in shot["frames"]:
                left, right = next(pairs)
                if left.time != right.time or left.time is None:
                    raise ValueError("Misaligned presentation times")
                w, h = left.width, left.height
                x, y, r, d = [round(v*s) for v,s in zip(mark["crop"], (w,h,w,h), strict=True)]
                if not (0 <= x < r <= w and 0 <= y < d <= h):
                    raise ValueError("Invalid active area")
                before, after = rgb_signal(left), rgb_signal(right)
                if mark.get("background"):
                    row["background"] = background_readings(before, after, index, mark, (x,y,r,d))
                changes = excursions(before[y:d,x:r], after[y:d,x:r])
                row["new_endpoints_rgb"] = changes
                for side, counts in changes.items():
                    if any(counts):
                        report["issues"].append([index, "new " + side + " endpoint"])
                index += 1
        if next(pairs, None) is not None:
            raise ValueError("Unexpected extra footage")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("native", help="Locate the verified local unity HSV node (default)")
    hsv = commands.add_parser("dctl", aliases=["hsv"], help="Explicit alternative DCTL only")
    hsv.add_argument("gain", type=float)
    native = commands.add_parser("validate", help="Measure matched native HSV proofs")
    for name in ("marks", "control", "hsv", "output"):
        native.add_argument(name, type=Path)
    check = commands.add_parser("compare")
    for name in ("marks", "control", "hsv", "mixer", "slice", "output"):
        check.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.action in (None, "native"):
        try:
            print(native_template())
        except (OSError, ValueError) as exc:
            parser.error(f"Native HSV still unavailable. Verify the node manually. {exc}")
        return 0
    if args.action in ("dctl", "hsv"):
        print(hsv_source(args.gain))
        return 0
    marks = json.loads(args.marks.read_text())
    native_check = args.action == "validate"
    names = ("control", "hsv") if native_check else ("control", "hsv", "mixer", "slice")
    hashes = {n: digest(getattr(args, n)) for n in (*names, "marks")}
    if native_check and hashes["control"] == hashes["hsv"]:
        raise ValueError("Identical proofs cannot demonstrate a density change")
    if not native_check and len({hashes[n] for n in names}) != 4:
        raise ValueError("Require four distinct proofs")
    args.output.mkdir()
    summary = {}
    for name in names[1:]:
        report = proof("look", args.control, getattr(args, name), marks, batch=True)
        if native_check:
            check_limits(args.control, args.hsv, marks, report)
        summary[name] = summarize(report, marks)
        (args.output / (name + ".json")).write_text(json.dumps(report))
    if any(digest(getattr(args, n)) != stamp for n, stamp in hashes.items()):
        raise ValueError("Inputs changed during review")
    result = dict(sha256=hashes, methods=summary)
    (args.output / "summary.json").write_text(json.dumps(result, indent=2))
    return int(any(row["flags"] for rows in summary.values() for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())

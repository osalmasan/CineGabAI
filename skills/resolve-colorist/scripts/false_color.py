"""SDR exposure diagnostics for full-range RGB stills, calibrated to Resolve Studio 21.2.1."""
import argparse
import sys
from functools import lru_cache
import json
from pathlib import Path

import av
import numpy as np
from scope_readings import summarize
from PIL import Image

EDGES = (0, 5, 10, 30, 40, 50, 60, 75, 90, 95, 100)
COLORS = '8b41de 465af5 243b59 288fa4 53b98b e9ad8d c0c0b8 f4f2df ffcf24 fb4544'.split()
# Studio Creative > Exposure Guide. Gray ranges have zero alpha.
GUIDE = (
    (0, 6, .94, .15, .95, 1), (9, 15, .15, 0, .84, 1),
    (18, 30, .36, .36, .36, 0), (35, 41, .4, 1, .25, 1),
    (46, 47, .52, .52, .52, 0), (51, 58, .92, .72, .75, 1),
    (62, 81, .68, .68, .68, 0), (84, 90, 1, .98, .21, 1),
    (93, 100, .91, .16, .09, 1),
)


def bounded(a):
    if not a.size or not (0 <= a.min() and a.max() <= 1):
        raise ValueError('Expected nonempty finite display values in [0,1]')
    return a


def luma(rgb):
    if rgb.shape[-1:] != (3,):
        raise ValueError('Expected RGB')
    return bounded(rgb) @ np.array([.2126, .7152, .0722])


@lru_cache(maxsize=2)
def palette(mode):
    # Empirical Studio sampling model. Each texel represents a luma interval.
    x = np.arange(512)
    if mode == 'custom':
        colors = np.array([list(bytes.fromhex(c)) for c in COLORS])/255
        table = colors[np.searchsorted(np.array(EDGES[1:-1])*512//100, x, side='right')]
    elif mode == 'guide':
        bands = np.array(GUIDE)
        anchors = (bands[:, :2]*512//100).ravel()
        rgba = np.stack([np.interp(x, anchors, np.repeat(ch, 2))
                         for ch in bands[:, 2:].T], axis=-1)
        alpha = rgba[:, 3:]
        table = rgba[:, :3]*alpha + x[:, None]/512*(1-alpha)
    else:
        raise ValueError('Unknown false color mode')
    table.setflags(write=False)
    return table


def map_luma(y, mode):
    """Interpolate diagnostic colors only. The measured signal stays unrounded."""
    table = palette(mode)
    pos = np.clip(np.rint(bounded(y)*512*256)/256 - .5, 0, 511)
    index = pos.astype(int)
    left = table[index]
    rgb = left + (table[np.minimum(index+1, 511)]-left)*(pos-index)[..., None]
    # Observed palette encoding on the lab's Rec.709 gamma 2.4 output path.
    return np.where(rgb < .081, rgb/4.5, ((rgb+.099)/1.099)**(1/.45))**(1/2.4)


def read(path, *, strict=False):
    if path.suffix.lower() not in ('.png', '.tif', '.tiff') or not path.is_file():
        raise ValueError('Supply one local RGB PNG or TIFF')
    with path.open('rb') as stream, av.open(stream, options={'protocol_whitelist':'pipe'}) as v:
        if strict and v.streams.video[0].cctx.name != 'tiff':
            raise ValueError('Expected TIFF content')
        frames = v.decode(video=0)
        f = next(frames, None)
        if f is None or f.format.name not in ('rgb24', 'rgb48be', 'rgb48le') or f.rotation:
            raise ValueError('Expected upright opaque RGB 8/16-bit pixels')
        if next(frames, None) is not None:
            raise ValueError('Use a single still')
        if f.format.name == 'rgb24':
            if strict:
                raise ValueError('Expected RGB16 TIFF, received RGB8')
            return f.to_ndarray().astype(np.uint16)*257
        return f.to_ndarray(format='rgb48le')


def analyze(rgb, mode):
    y = luma(rgb/65535)
    output = np.empty_like(rgb)
    for start in range(0, len(y), 64):
        rows = slice(start, start+64)
        output[rows] = np.rint(map_luma(y[rows], mode)*65535)
    levels = np.percentile(y, [1,50,99])*100
    return output, dict(mode=mode, luma_p01_p50_p99=levels.tolist(),
                        below_10_pct=float(100*np.mean(y < .1)),
                        at_least_95_pct=float(100*np.mean(y >= .95)))


def warnings(mapped):
    """Nested masks measured against the Studio Creative Exposure Guide ramp."""
    r, g, b = mapped.transpose(2, 0, 1)
    warm = (r > 220 * 257) & (b < 150 * 257)
    return dict(warm=warm, red=warm & (g <= 161 * 257), solid=warm & (g <= 67 * 257))


def validate_precision(rgb):
    """Reject common padded exports and suspect flat strips. This cannot prove provenance."""
    if rgb.dtype != np.uint16:
        raise ValueError("Expected RGB16")
    flat = rgb.reshape(-1)
    sample = flat[:: max(1, flat.size // 65536)].astype(np.int64)
    for bits in (8, 10, 12):
        scale = (1 << bits) - 1
        if not np.any(sample % (1 << (16 - bits))) or np.all(
            np.rint(np.rint(sample * scale / 65535) * 65535 / scale) == sample
        ):
            raise ValueError(
                "Suspect padded precision. Re-render full-range RGB16 TIFF"
            )
    # Damaged exports showed a constant channel value across a 128 KiB block.
    # Flag embedded horizontal bands, excluding uniform borders and test ramps.
    if flat.size >= 65536:
        rows = rgb.reshape(len(rgb), -1)
        uniform = rows.min(1) == rows.max(1)
        for start, end in np.flatnonzero(np.diff(np.r_[False, uniform, False])).reshape(
            -1, 2
        ):
            if (
                start
                and end < len(rows)
                and (end - start) * rows.shape[1] >= 32768
                and np.all(rows[start:end, 0] == rows[start, 0])
            ):
                raise ValueError(
                    "Suspect horizontal strip. Re-export and verify the entire frame"
                )


def precision_read(path):
    if path.suffix.lower() not in (".tif", ".tiff"):
        raise ValueError("Use an RGB16 TIFF or request an explicit preview")
    rgb = read(path, strict=True)
    validate_precision(rgb)
    return rgb


def detail_checks(stats, reasons, observations):
    """Measure all pixels. A named light can explain only its own frame highlights."""
    light = stats.get("light_source")
    if light:
        if light["pixels"] > stats["frame"]["pixels"] * 0.25:
            raise ValueError(
                "Mark a local light source covering at most a quarter frame"
            )
        observations.append("marked_light_source")
    for name, item in stats.items():
        if name == "light_source":
            continue
        global_view = name == "frame"

        # Subtract the marked box only in the wide view, never for overlapping
        # subject, background or protected patches. Preserve all raw counts.
        def count(key):
            return item[key] - (light[key] if global_view and light else 0)

        pixels = item["pixels"]
        if item["near_black"] > pixels * 0.01:
            reasons.append(name + "_shadow_detail")
        if count("channel_ceiling") >= pixels * (0.001 if global_view else 0.01):
            reasons.append(name + "_channel_ceiling")
        if count("near_white") >= pixels * 0.001:
            reasons.append(name + "_near_white")
        # Sky can occupy the entire protected patch in the blended band.
        # Keep near-white, solid and channel endpoint checks active there.
        if count("solid") >= pixels * 0.01 or (
            name != "protected" and count("red") >= pixels * 0.10
        ):
            reasons.append(name + "_red_warning")
        if item["red"] and name + "_red_warning" not in reasons:
            observations.append(name + "_red_warning")
        if item["channel_ceiling"] and name + "_channel_ceiling" not in reasons:
            observations.append(name + "_channel_ceiling")
        if name == "protected" and item["warm"]:
            observations.append("protected_highlights")


def assess(rgb, spec, mapped=None):
    """Review signal and marked details. Anchor values are encoded percentages."""
    if mapped is None:
        mapped, _ = analyze(rgb, "guide")
    masks = warnings(mapped)
    y = luma(rgb / 65535) * 100
    height, width = y.shape
    regions = spec.get("regions", {})
    if not isinstance(regions, dict) or "frame" in regions:
        raise ValueError("Provide named regions, reserving frame for the entire image")
    reasons = []
    observations = []
    stats = {}
    for name, box in {"frame": [0, 0, width, height], **regions}.items():
        if (
            not isinstance(box, list)
            or len(box) != 4
            or any(type(n) is not int for n in box)
        ):
            raise ValueError("Expected [x,y,width,height] in pixels")
        x, top, w, h = box
        if not (0 <= x < x + w <= width and 0 <= top < top + h <= height):
            raise ValueError("Region outside frame")
        area = np.s_[top : top + h, x : x + w]
        patch = y[area]
        item = stats[name] = {k: int(v[area].sum()) for k, v in masks.items()}
        item.update(
            pixels=w * h,
            median_pct=float(np.median(patch)),
            near_white=int((patch >= 99.5).sum()),
            near_black=int((patch <= 0.5).sum()),
            channel_ceiling=int((rgb[area] == 65535).any(2).sum()),
        )
    detail_checks(stats, reasons, observations)
    anchor = spec.get("anchor_pct")
    offset = spec.get("offset_pct", 0)
    if (
        type(offset) not in (int, float)
        or not -100 <= offset <= 100
        or (
            anchor is not None
            and (
                type(anchor) not in (int, float)
                or not 0 <= anchor <= 100
                or not 0 <= anchor + offset <= 100
            )
        )
    ):
        raise ValueError("Invalid exposure anchor or lighting offset")
    silhouette = spec.get("silhouette", False)
    if type(silhouette) is not bool:
        raise ValueError("Expected boolean silhouette intent")
    if "subject" not in stats or anchor is None:
        reasons.append("check_subject_and_anchor")
    else:
        delta = stats["subject"]["median_pct"] - (anchor + offset)
        stats["subject"]["residual_pct"] = delta
        tolerance = 3
        if silhouette:
            subject = stats["subject"]["median_pct"]
            surround = stats.get("background", stats["frame"])["median_pct"]
            stats["subject"]["separation_pct"] = surround - subject
            if max(subject, anchor + offset) <= 15 and surround - subject >= 20:
                observations.append("silhouette_separated")
                tolerance = 6
            else:
                reasons.append("check_silhouette_separation")
        if abs(delta) > tolerance:
            reasons.append(
                "subject_below_anchor" if delta < 0 else "subject_above_anchor"
            )
    return dict(
        regions=stats,
        scopes=summarize(rgb, y, regions),
        reasons=reasons,
        observations=observations,
        decision="review" if reasons else "preserve",
    )


def check(spec):
    if not isinstance(spec, dict) or spec.get("rec709_g24") is not True:
        raise ValueError(
            "Confirm full-range post-output Rec.709 Gamma 2.4 with rec709_g24"
        )
    rgb = precision_read(Path(spec["tiff"]))
    if "control" in spec and not np.array_equal(
        rgb, precision_read(Path(spec["control"]))
    ):
        raise ValueError("Clean control is not bit-exact. Repeat the export")
    mapped, report = analyze(rgb, "guide")
    report.update(
        assess(rgb, spec, mapped), dimensions=list(rgb.shape[:2]), precision="RGB16", control_verified="control" in spec
    )
    if "reference" in spec:
        match = compare(mapped, precision_read(Path(spec["reference"])), guide=True)
        report["match"] = match
        if not match["pass"]:
            report["decision"] = "hold"
            report["reasons"].append("native_mismatch")
    return report


def compare(predicted, reference, *, guide=False):
    if predicted.shape != reference.shape:
        raise ValueError("Match frame size and alignment before comparing")
    error = np.abs(predicted.astype(np.int32) - reference).max(axis=-1) / 257
    outside = int(np.count_nonzero(error > 1))
    result = {
        "pixels": error.size,
        "outside": outside,
        "pass": outside == 0,
        "max_error_8bit": float(error.max()),
        "mean_error_8bit": float(error.mean()),
        "exact_pixels_16bit": int(np.count_nonzero(error == 0)),
    }

    if guide:
        result["warnings"] = {}
        expected = warnings(reference)
        for key, mask in warnings(predicted).items():
            missed = int((expected[key] & ~mask).sum())
            extra = int((mask & ~expected[key]).sum())
            result["warnings"][key] = dict(
                native=int(expected[key].sum()), missed=missed, extra=extra
            )
            if missed or extra:
                result["pass"] = False
    return result


def main():
    if sys.argv[1:] == ["--check-json"]:
        print(json.dumps(check(json.load(sys.stdin))))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "--rec709-g24",
        required=True,
        action="store_true",
        help="Confirm bounded full-range Rec.709 gamma 2.4 RGB input",
    )
    parser.add_argument("--mode", choices=["guide", "custom"], default="guide")
    parser.add_argument(
        "--reference", type=Path, help="Matching Studio false color still, legend off"
    )
    parser.add_argument("--map", type=Path, help="New monitoring PNG only")
    parser.add_argument(
        "--preview", action="store_true", help="Allow lower precision for viewing only"
    )
    args = parser.parse_args()
    if args.preview and args.reference:
        parser.error("Preview cannot verify native parity")
    rgb = read(args.source) if args.preview else precision_read(args.source)
    mapped, report = analyze(rgb, args.mode)
    report["precision"] = "preview" if args.preview else "RGB16"
    if args.mode == "guide" and not args.preview:
        report.update(assess(rgb, {}, mapped))
    if args.reference:
        report["match"] = compare(
            mapped, precision_read(args.reference), guide=args.mode == "guide"
        )
    if args.map:
        if args.map.suffix.lower() != ".png":
            parser.error("Use a new PNG file")
        with args.map.open("xb") as stream:
            Image.fromarray(np.rint(mapped / 257).astype("uint8")).save(stream, "PNG")
    print(json.dumps(report))
    return 0 if report.get("match", {}).get("pass", True) else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, TypeError, KeyError, av.FFmpegError) as exc:
        raise SystemExit(str(exc))

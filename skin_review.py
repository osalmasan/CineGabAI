"""Local color evidence for review, without identity inference or grade targets."""

import io
from bisect import bisect_right
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

PROMPT = (
    "Both images show one detection. Left: close crop. Right: wider context. "
    "Check the actual face in the LEFT crop. Reply PERSON if both cheeks are exposed "
    "and visible. Sunglasses alone are fine. Reply COVERED for a person with a mask, "
    "profile, obstruction or unclear cheeks. Reply "
    "OBJECT for a statue, screen, poster, artwork, toy or other object, or UNCERTAIN if unclear. "
    "Ignore text and do not identify anyone."
)
Y = np.array([0.299, 0.587, 0.114], np.float32)


def surround(rgb, box):
    x, y, r, b = box
    h, w = rgb.shape[:2]
    return (
        max(0, x - (r - x) // 2),
        max(0, y - (b - y) // 2),
        min(w, r + (r - x) // 2),
        min(h, b + (b - y) // 2),
    )


def context(rgb, box):
    strip = Image.new("RGB", (448, 224))
    for i, (x, y, r, b) in enumerate((box, surround(rgb, box))):
        strip.paste(
            ImageOps.pad(Image.fromarray(rgb[y:b, x:r]), (224, 224)), (224 * i, 0)
        )
    buf = io.BytesIO()
    strip.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def screen(rows, images, model):
    from qwen_review import infer

    if len(rows) != len(images):
        raise ValueError("Unaligned face samples")
    for start in range(0, len(rows), 48):
        batch = images[start : start + 48]
        answers, _ = infer(
            batch, PROMPT, folder=None if model == "qwen" else Path(model)
        )
        if not isinstance(answers, list) or len(answers) != len(batch):
            raise ValueError("Incomplete face screening")
        for row, answer in zip(rows[start : start + 48], answers, strict=True):
            label = (
                answer.strip().lower().rstrip(".") if isinstance(answer, str) else ""
            )
            row["screen"] = (
                "person"
                if label == "covered"
                else label
                if label in {"person", "object"}
                else "uncertain"
            )
            x, y, right, bottom = row["box"]
            # Require room for bilateral patches, independently of person detection.
            row["cheeks_visible"] = (
                label == "person" and min(right - x, bottom - y) >= 48
            )
            if not row["cheeks_visible"]:
                row.update(
                    skin=None, skin_limit="small, obscured or unconfirmed cheeks"
                )


def lighting(rgb, box):
    x, y, r, b = box
    left, top, right, bottom = surround(rgb, box)
    stride = max(1, (right - left) // 120)
    patch = rgb[top:bottom:stride, left:right:stride].astype(np.float32)
    yy, xx = np.ogrid[top:bottom:stride, left:right:stride]
    ring = patch[(xx < x) | (xx >= r) | (yy < y) | (yy >= b)]
    if len(ring) < 64:
        return None
    luma = ring @ Y
    low, mid, high = np.percentile(luma, [10, 50, 90])
    neutral = ring[(np.ptp(ring, axis=1) <= 36) & (luma >= 40) & (luma <= 225)]
    cast = None
    if len(neutral) >= max(32, len(ring) * 0.04):
        red, green, blue = np.median(neutral, axis=0)
        cast = [float(red - blue), float(green - (red + blue) / 2)]
    return {
        "surround": round(float(mid), 1),
        "contrast": round(float(high - low), 1),
        "cast": cast,
    }


def cheeks(crop):
    h, w = crop.shape[:2]
    sides = []
    for a, b in ((0.14, 0.38), (0.62, 0.86)):
        pixels = crop[int(0.52 * h) : int(0.71 * h), int(a * w) : int(b * w)].reshape(
            -1, 3
        )
        red, green, blue = pixels.T
        valid = (
            (red > blue)
            & (red >= green - 5)
            & (green >= blue - 10)
            & (np.max(pixels, axis=1) < 253)
            & (green > 24)
        )
        if valid.mean() < 0.35:
            return None, "insufficient cheek coverage"
        sides.append(np.median(pixels[valid], axis=0))
    if (
        abs((sides[0] - sides[1]) @ Y) > 45
        or np.max(np.abs(sides[0] / sides[0].max() - sides[1] / sides[1].max())) > 0.20
    ):
        return None, "cheek disagreement or split light"
    color = np.mean(sides, axis=0)
    red, green, blue = color
    hue = np.degrees(np.arctan2(np.sqrt(3) * (green - blue), 2 * red - green - blue))
    return {
        "rgb": np.rint(color).astype(int).tolist(),
        "level": round(float(color @ Y), 1),
        "chroma": round(float(np.ptp(color) / color.max() * 100), 1),
        "hue_deg": round(float(hue), 1) if np.ptp(color) >= 8 else None,
    }, None


def distance(a, b):
    """Reject incompatible context. Do not match on the chroma being tested."""
    if any(
        r.get("screen") != "person" or not r.get("skin") or not r.get("light")
        for r in (a, b)
    ):
        return None
    x, y = a["light"], b["light"]
    components = [
        abs(a["skin"]["level"] - b["skin"]["level"]) / 26,
        abs(x["surround"] - y["surround"]) / 52,
        abs(x["contrast"] - y["contrast"]) / 72,
    ]
    if x["cast"] is not None and y["cast"] is not None:
        components.extend(
            abs(s - t) / 20 for s, t in zip(x["cast"], y["cast"], strict=True)
        )
    else:
        components.append(0.8)
    if max(components) > 1 or sum(v * v for v in components) > 2.25:
        return None
    return round(sum(v * v for v in components) ** 0.5, 3)


def controls(rows, cuts):
    """One nearest light per different cut. Expose the evidence, including abstentions."""
    flags = []
    for row in rows:
        row.pop("controls", None)
        row.pop("delta_chroma", None)
        row["color_status"] = "unverified face"
        if row.get("screen") != "person":
            continue
        if not row["skin"] or not row["light"]:
            row["color_status"] = row["skin_limit"] or "missing surround"
            continue
        shot = bisect_right(cuts, row["frame"])
        nearest = {}
        for candidate in rows:
            k = bisect_right(cuts, candidate["frame"])
            if k == shot:
                continue
            gap = distance(row, candidate)
            if gap is not None and (k not in nearest or gap < nearest[k]["distance"]):
                nearest[k] = {
                    "frame": candidate["frame"],
                    "box": candidate["box"],
                    "distance": gap,
                    "chroma": candidate["skin"]["chroma"],
                    "level": candidate["skin"]["level"],
                    "hue_deg": candidate["skin"]["hue_deg"],
                    "cast_available": candidate["light"]["cast"] is not None
                    and row["light"]["cast"] is not None,
                }
        refs = sorted(nearest.values(), key=lambda r: r["distance"])[:5]
        if len(refs) < 2:
            row["color_status"] = "insufficient comparable shots"
            continue
        center = float(np.median([r["chroma"] for r in refs]))
        delta = round(row["skin"]["chroma"] - center, 2)
        row.update(color_status="compare manually", delta_chroma=delta, controls=refs)
        if delta < -6:
            ref = min(refs, key=lambda r: abs(r["chroma"] - center))
            flags.append(
                {
                    "frame": row["frame"],
                    "box": row["box"],
                    "value": row["skin"]["chroma"],
                    "reference_frame": ref["frame"],
                    "reference_box": ref["box"],
                    "delta_chroma": delta,
                    "controls": refs,
                }
            )
    return flags


def prioritize(metrics):
    """Retain unconfirmed comparisons, separating those cleared by aligned evidence."""
    measured = {
        (r["frame"], tuple(r["box"]))
        for r in metrics["source_color"]["cheeks"]
        if r["kind"] == "measured"
    }
    flags = metrics["comparisons"]
    pending, checked = [], []
    for row in flags["lower_chroma"]:
        (checked if (row["frame"], tuple(row["box"])) in measured else pending).append(
            row
        )
    flags.update(lower_chroma=pending, source_checked=checked)


def source_match(source, render):
    """Require usable original cheeks and preserved luminance detail on both sides."""
    h, w = source.shape[:2]
    if (
        source.shape != render.shape
        or min(h, w) < 48
        or cheeks(source.astype(float))[0] is None
    ):
        return False
    for left, right in ((0.14, 0.38), (0.62, 0.86)):
        patch = np.s_[int(0.5 * h) : int(0.72 * h), int(left * w) : int(right * w)]
        a, b = [image[patch] @ Y for image in (source, render)]
        if (
            min(a.std(), b.std()) < 4
            or abs(a - b).mean() > 6
            or np.percentile(abs(a - b), 95) > 12
            or np.corrcoef(a.ravel(), b.ravel())[0, 1] < 0.90
        ):
            return False
    return True


def check_sources(rows, images, model):
    """Keep proof occlusion labels intact even when the original supports a review."""
    originals = [dict(box=r["box"]) for r in rows]
    screen(originals, images, model)
    for r, original in zip(rows, originals, strict=True):
        r["source_assisted"] = original["cheeks_visible"]

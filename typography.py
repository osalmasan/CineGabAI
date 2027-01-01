"""Local title planning and quality checks for short, constant-rate proofs."""

import argparse
import json
from pathlib import Path

import av
import numpy as np
from PIL import ImageFont

# Display family, face, companion, type size, tracking, ink, entrance.
STYLES = {
    "minimal": ("Helvetica Neue", "Light", "Georgia", 0.055, 1.18, "FFFFFF", "fade"),
    "analog": ("Bodoni 72", "Bold", "Snell Roundhand", 0.142, 1.02, "FFD478", "rise"),
    "editorial": ("Didot", "Bold", "Helvetica Neue", 0.064, 1.05, "FAEBDC", "fade"),
    "kinetic": ("Poppins", "Black", "Poppins", 0.139, 0.975, "FF5745", "punch"),
    "retro": ("Futura", "Medium", "Courier New", 0.062, 1.12, "7FFFE3", "rise"),
    "journal": ("Georgia", "Italic", "Courier New", 0.061, 1.0, "33291F", "rise"),
    "credits": ("Georgia", "Regular", "Arial", 0.048, 1.15, "EEEEEE", "fade"),
    "swiss": ("Helvetica Neue", "Bold", "Courier New", 0.072, 1.0, "FFFFFF", "punch"),
    "dream": ("Poppins", "Black", "Bodoni 72", 0.13, 0.97, "FFFAF0", "fade"),
    "documentary": ("Courier New", "Bold", "Arial", 0.049, 1.06, "ECF1F5", "fade"),
}
EFFECTS = [
    "occlusion",
    "environment",
    "track",
    "kinetic",
    "wipe",
    "portal",
    "fill",
    "perspective",
    "characters",
    "defocus",
    "match",
    "dates",
]


def fonts(faces=None):
    found = {}
    for folder in [
        Path("/System/Library/Fonts"),
        Path("/Library/Fonts"),
        Path.home() / "Library/Fonts",
    ]:
        for p in sorted(folder.rglob("*")):
            if p.suffix.lower() not in {".otf", ".ttf", ".ttc"}:
                continue
            for i in range(40 if p.suffix.lower() == ".ttc" else 1):
                try:
                    family, face = ImageFont.truetype(str(p), 24, index=i).getname()
                except (ValueError, OSError):
                    break
                if faces is not None:
                    faces.setdefault((family, face), (p, i))
                found.setdefault(family, set()).add(face)
    return found


# One hierarchy per film. The two inks are positive and reverse versions of it.
DIRECTIONS = {
    "nostalgic": (
        "Baskerville",
        "Regular",
        "Avenir Next",
        "FFE6B1",
        "241B16",
        "A warm serif carries the memory. A plain sans keeps dates factual.",
    ),
    "quiet": (
        "Avenir Next",
        "Regular",
        "Avenir Next",
        "F7F5ED",
        "171C21",
        "One family keeps attention on the scene. Scale separates the two voices.",
    ),
    "energetic": (
        "Helvetica Neue",
        "Bold",
        "Helvetica Neue",
        "FFF2D8",
        "1B1918",
        "Bold compact type holds the beat. Keep the supporting line lighter.",
    ),
    "editorial": (
        "Didot",
        "Bold",
        "Helvetica Neue",
        "FFF8EB",
        "201920",
        "Display strokes mark the chapter. Plain supporting text remains legible at small sizes.",
    ),
    "documentary": (
        "Helvetica Neue",
        "Medium",
        "Helvetica Neue",
        "F5F6F5",
        "13191B",
        "Neutral lettering and a stable baseline prioritize place and date.",
    ),
}
ROLES = {"opening": 0.115, "chapter": 0.089, "location": 0.080, "closing": 0.081}


def font_measure():
    faces = {}
    fonts(faces)

    def width(family, face, text):
        if (family, face) not in faces:
            raise ValueError(
                f"Missing {family} {face}. Review the pairing for the whole film."
            )
        path, index = faces[family, face]
        font = ImageFont.truetype(str(path), 128, index=index)
        left, _, right, _ = font.getbbox(text)
        return max(font.getlength(text), right - left) / 128

    return width


HEROES = {
    "signature": "Use the display family's italic for a handwritten inflection.",
    "panorama": "Stretch the title across the horizon with open spacing.",
    "counterpoint": "Step down into an italic second word on the same reading path.",
}


def direct(
    frames,
    fps,
    title,
    detail,
    cues,
    role,
    mood,
    previous,
    avoid,
    box,
    measure,
    hero=None,
):
    if hero and (
        hero not in HEROES or role not in ("opening", "closing") or previous is None
    ):
        raise ValueError("Hero titles require an opening or closing and --follow.")
    if previous is not None:
        prior = previous.get("system", {})
        if mood and mood != prior.get("mood"):
            raise ValueError(
                "Conflicting direction. Reuse the approved film system or develop an explicit alternative."
            )
        mood = prior.get("mood")
    if mood not in DIRECTIONS:
        raise ValueError(
            "Choose a film mood from the brief or pass an approved auto plan with --follow."
        )
    family, face, second, light, dark, reason = DIRECTIONS[mood]
    system = {
        "mood": mood,
        "font": family,
        "face": face,
        "secondary": second,
        "light": light,
        "dark": dark,
    }
    if previous is not None and prior != system:
        raise ValueError(
            "Film system mismatch. Review the approved pairing before continuing."
        )
    if any(not (0 <= x < r <= 1 and 0 <= y < b <= 1) for x, y, r, b in avoid):
        raise ValueError("Invalid protected region")
    # Keep place names intact. Fit actual glyph advances and reserve room for side bearings.
    tracking = 1.055 if title.isupper() and mood != "energetic" else 1
    detail_tracking = 1.12 if detail.isupper() else 1

    def units(f, s, text, spacing):
        return measure(f, s, text) + max(0, len(text) - 1) * (spacing - 1)

    if hero == "signature":
        face = "Italic"
        tracking = 1
    if hero == "panorama":
        tracking = 1.14 if title.isupper() else 1.075
    if hero == "counterpoint":
        parts = title.split()
        if len(parts) != 2 or " ".join(parts) != title:
            raise ValueError("Counterpoint needs two words separated by one space.")
        first = units(family, face, parts[0], tracking)
        last = units(family, "Italic", parts[1], tracking)
        width = first + last + 0.24
    else:
        width = units(family, face, title, tracking)
    detail_face = "Demi Bold" if second == "Avenir Next" else "Regular"
    small = units(second, detail_face, detail, detail_tracking) if detail else 0
    h, w = frames.shape[1:3]
    size = min(0.155 if hero else ROLES[role], 0.76 / max(width, 1))
    detail_size = min(
        0.054 if hero == "counterpoint" else (0.046 if role == "opening" else 0.040),
        size * 0.50,
        0.76 / max(small, 1),
    )
    if size < 0.053 or (detail and detail_size < 0.026):
        raise ValueError(
            "Copy breaks the reading hierarchy. Shorten it or give it a separate card."
        )
    span = max(size * width, detail_size * small) + 0.045
    offset = (0.4 * size + 0.48 * detail_size + 0.006) * w / h
    half = (
        max(0.61 * size * w / h, offset + 0.5 * detail_size * w / h if detail else 0)
        + 0.012
    )

    if hero == "counterpoint":
        step = 0.21 * size * w / h
        offset += step
        half += step

    def luminance(rgb):
        v = np.asarray(rgb, dtype=np.float32) / 255
        return np.where(
            v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4
        ) @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)

    gray = luminance(frames)

    # Only infer symmetric, persistent black borders. Keep a deliberately black card usable.
    def border(axis):
        active = np.flatnonzero(frames.max(axis=axis) > 8)
        if not len(active):
            return 0
        length = h if axis[1] == 2 else w
        return min(active[0], length - 1 - active[-1]) / length

    top = border((0, 2, 3))
    left = border((0, 1, 3))
    positions = []
    if box:
        x, y, r, b = box
        if not (0 <= x < r <= 1 and 0 <= y < b <= 1):
            raise ValueError("Invalid title box")
        positions = [((x + r) / 2, (y + b) / 2)]
    else:
        for cy in (0.5, top + 0.08 + half, 0.92 - top - half):
            for cx in (0.5, left + 0.08 + span / 2, 0.92 - left - span / 2):
                positions.append((cx, cy))
    candidates = []
    for cx, cy in positions:
        x, y, r, b = cx - span / 2, cy - half, cx + span / 2, cy + half
        if min(x - left, y - top, 1 - r - left, 1 - b - top) < 0.065 or any(
            x < R and r > L and y < B and b > T for L, T, R, B in avoid
        ):
            continue
        patch = gray[
            :, int(y * h) : int(np.ceil(b * h)), int(x * w) : int(np.ceil(r * w))
        ]
        low, high = np.percentile(patch, [10, 90], axis=(1, 2))
        texture = float(np.mean(high - low))
        movement = float(np.mean(abs(np.diff(patch, axis=0)))) if len(patch) > 1 else 0
        for ink in (light, dark):
            value = float(luminance(list(bytes.fromhex(ink))))
            contrast = float(
                np.min(
                    np.maximum(
                        (value + 0.05) / (high + 0.05), (low + 0.05) / (value + 0.05)
                    )
                )
            )
            if contrast < 4.5:
                continue
            drift = 0
            if previous and previous.get("role") == role:
                px, py, pr, pb = previous["box"]
                drift = abs(cx - (px + pr) / 2) + abs(cy - (py + pb) / 2)
            cost = texture + movement * 2 + drift * 0.3 + abs(cx - 0.5) * 0.12
            if role in ("opening", "closing"):
                cost += abs(cy - 0.5) * 0.25
            if role == "location":
                cost += abs(cy - 0.7) * 0.15
            if previous and ink != previous["ink"]:
                cost += 0.15
            candidates.append((cost, [x, y, r, b], ink, contrast, movement))
    if not candidates:
        raise ValueError(
            "No safe, consistently readable placement. Retitle a quieter shot or leave this one clean."
        )
    _, bounds, ink, contrast, movement = min(candidates, key=lambda v: v[0])
    punch = (
        mood == "energetic"
        and role in ("opening", "chapter")
        and movement < 0.035
        and bool(cues)
    )
    p = plan(
        "swiss" if punch else "minimal", title, detail, cues, len(frames), fps, bounds
    )
    if punch and p["keys"][0] not in cues:
        p = plan("minimal", title, detail, cues, len(frames), fps, bounds)
    p.update(
        style="auto",
        system=system,
        role=role,
        font=family,
        face=face,
        secondary=second,
        size=size,
        detail_size=detail_size,
        detail_face=detail_face,
        tracking=tracking,
        detail_tracking=detail_tracking,
        ink=ink,
        caption_offset=-offset,
        contrast_estimate=round(contrast, 2),
        why=[
            reason,
            f"{role.capitalize()} scale. Keep the phrase together on one axis.",
            f"Estimated worst frame contrast {contrast:.1f}. "
            + (
                "Accent on an available cue."
                if p["motion"] == "punch"
                else "Use a fade to avoid competing with the picture."
            ),
        ],
    )
    if hero:
        p["hero"] = hero
        p["why"][1] = HEROES[hero]
        if hero == "counterpoint":
            # Text+ rendered advances are about three quarters of the em
            # widths in the reference pair. Keep the larger safety envelope.
            p["centers"] = [
                [-(last * 0.75 + 0.19) * size / 2, step],
                [(first * 0.75 + 0.19) * size / 2, -step],
            ]
    return p


def attacks(wave, rate, fps):
    # Positive changes in short-window energy. No assumed BPM.
    n = max(1, int(rate * 0.01))
    a = np.asarray(wave, dtype=float)
    e = np.sqrt(np.mean(a[: len(a) // n * n].reshape(-1, n) ** 2, axis=1))
    if not len(e):
        return []
    diff = np.diff(e, prepend=e[0])
    selected = []
    for i in np.argsort(-diff):
        if diff[i] <= max(0.0001, np.median(abs(diff)) * 4):
            break
        frame = round(int(i) * n * fps / rate)
        if all(abs(frame - f) > 0.16 * fps for f in selected):
            selected.append(frame)
    return sorted(selected)


def place(frames, protected, style="minimal"):
    light = frames.mean(axis=-1)
    _, h, w = light.shape
    options = []
    if any(not (0 <= x < r <= 1 and 0 <= y < b <= 1) for x, y, r, b in protected):
        raise ValueError("Use normalized left top right bottom coordinates")
    height = {"dream": 0.50, "analog": 0.38, "kinetic": 0.4}.get(style, 0.34)
    width = 0.8 if style == "kinetic" else 0.66
    for y in [0.08, (1 - height) / 2, 0.92 - height]:
        for x in [0.08, (1 - width) / 2, 0.92 - width]:
            box = [x, y, x + width, y + height]
            if any(
                x < r and y < b and box[2] > l and box[3] > t
                for l, t, r, b in protected
            ):
                continue
            patch = light[:, int(y * h) : int(box[3] * h), int(x * w) : int(box[2] * w)]
            cost = (
                np.percentile(patch.std((1, 2)), 90)
                + patch.mean((1, 2)).std()
                + abs(x + width / 2 - 0.5) * 10
            )
            options.append((cost, box))
    if not options:
        raise ValueError("No clear title area. Change shot or protected regions.")
    return min(options)[1]


def plan(style, title, detail, cues, count, fps, box):
    family, face, second, size, tracking, ink, motion = STYLES[style]
    if not title.strip() or any(ord(c) < 32 for c in title + detail):
        raise ValueError("Use a single printable line per field")
    hold = round(max(1.5, len((title + " " + detail).split()) / 3) * fps)
    ramp = max(2, round(fps * (0.1 if motion == "punch" else 0.3)))

    def cue(target, lo, hi):
        return min(
            [x for x in cues if lo <= x <= hi],
            key=lambda x: abs(x - target),
            default=max(lo, min(hi, target)),
        )

    required = hold + 8 + 2 * ramp
    if count < required + 1:
        raise ValueError("Extend shot for reading time")
    start = cue(round(0.34 * fps), 1, min(round(0.85 * fps), count - required))
    end = cue(
        count - round(0.35 * fps),
        max(count - round(0.95 * fps), start + required),
        count,
    )
    keys = [start, start + ramp, end - ramp, end]
    stagger = []
    if style == "dream" and " " in title.strip():
        for target in [31, 70]:
            ideal = start + round(target * fps / 30)
            stagger.append(
                cue(ideal, ideal - round(0.25 * fps), ideal + round(0.25 * fps))
            )
        if stagger[-1] + hold + 8 > end - ramp:
            stagger = [start + ramp, start + ramp + 6]
    if end - ramp - (stagger or [start + ramp])[-1] < 8 + hold:
        raise ValueError("Extend shot to hold the complete title")
    return {
        "stagger": stagger,
        "style": style,
        "title": title,
        "detail": detail,
        "font": family,
        "face": face,
        "secondary": second,
        "size": size,
        "tracking": tracking,
        "ink": ink,
        "motion": motion,
        "keys": keys,
        "synced": [x for x in (start, end) if x in cues],
        "fps": fps,
        "box": box,
    }


def hyperframes(p, count, width, height):
    """Local transparent composition. Only called on a newly directed plan."""
    from html import escape

    if not p.get("hero"):
        raise ValueError("Use --hyperframes with an auto --hero plan.")
    duration = count / p["fps"]
    x, y, r, b = p["box"]
    cx, cy = (x + r) / 2, (y + b) / 2
    a, i, o, z = p["keys"]
    styles, spans = [], []

    def line(text, family, face, size, tracking, dx, dy, start, end):
        name = f"line{len(spans)}"
        weight = {"Bold": 700, "Demi Bold": 600, "Medium": 500}.get(face, 400)
        slant = "italic" if face == "Italic" else "normal"
        styles.append(f"""
@font-face {{
  font-family:"{family}"; font-style:{slant}; font-weight:{weight};
  src:local("{family} {face}"), local("{family.replace(" ", "")}-{face.replace(" ", "")}");
}}
@keyframes {name} {{
  0%, {100 * start / count}% {{ opacity:0 }}
  {100 * end / count}%, {100 * o / count}% {{ opacity:1 }}
  {100 * z / count}%, 100% {{ opacity:0 }}
}}
#{name} {{
  left:{100 * (cx + dx)}%; top:{100 * (cy - dy)}%;
  font:{slant} {weight} {size * width * 0.75}px/1 "{family}";
  letter-spacing:{tracking - 1}em;
  animation:{name} {duration}s linear both;
}}""")
        spans.append(f'<span id="{name}">{escape(text)}</span>')

    words = p["title"].split() if "centers" in p else [p["title"]]
    for j, word in enumerate(words):
        dx, dy = p.get("centers", [(0, 0)])[j]
        line(
            word,
            p["font"],
            "Italic" if j else p["face"],
            p["size"],
            p["tracking"],
            dx,
            dy,
            a + 2 * j,
            i + 2 * j,
        )
    if p["detail"]:
        line(
            p["detail"],
            p["secondary"],
            p["detail_face"],
            p["detail_size"],
            p["detail_tracking"],
            0,
            p["caption_offset"],
            i,
            i + 8,
        )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Hero</title><style>
body {{ margin:0; background:transparent }}
main {{ position:relative; width:{width}px; height:{height}px; color:#{p["ink"]} }}
span {{ position:absolute; transform:translate(-50%,-50%); white-space:pre }}
{"".join(styles)}
</style></head><body>
<main data-composition-id="hero" data-no-timeline data-start="0" data-duration="{duration}"
      data-width="{width}" data-height="{height}">
{"".join(spans)}
</main></body></html>
"""


def inspect_clip(path, with_size=False):
    frames = []
    with (
        path.open("rb") as handle,
        av.open(
            handle,
            options={
                "protocol_whitelist": "file",
                "format_whitelist": "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts",
            },
        ) as c,
    ):
        if not c.streams.video:
            raise ValueError("Missing video stream")
        v = c.streams.video[0]
        fps = float(v.average_rate)
        v.cctx.thread_type = "AUTO"
        for f in c.decode(v):
            if f.pts is None:
                raise ValueError("Missing timestamp")
            t = float(f.pts * f.time_base)
            if not frames:
                first = t
                dims = (
                    (f.width, f.height)
                    if f.rotation % 180 == 0
                    else (f.height, f.width)
                )
            if abs((t - first) * fps - len(frames)) > 0.1:
                raise ValueError("Use a constant frame rate proof")
            if len(frames) > fps * 60:
                raise ValueError("Use a proof under one minute")
            factor = 320 / max(f.width, f.height)
            frame = f.reformat(
                width=round(f.width * factor),
                height=round(f.height * factor),
                format="rgb24",
            ).to_ndarray()
            frames.append(np.rot90(frame, int(f.rotation / 90)))
    if not frames:
        raise ValueError("Empty clip")
    data = np.array(frames), fps, first
    return (*data, dims) if with_size else data


def audio_cues(path, fps, first):
    with (
        path.open("rb") as handle,
        av.open(
            handle,
            options={
                "protocol_whitelist": "file",
                "format_whitelist": "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts",
            },
        ) as c,
    ):
        if not c.streams.audio:
            return []
        chunks = []
        for f in c.decode(audio=0):
            if not chunks:
                offset = float(f.pts * f.time_base) - first
            samples = f.to_ndarray().astype(float)
            chunks.append(
                samples.reshape(-1, len(f.layout.channels)).mean(1)
                if not f.format.is_planar
                else samples.mean(0)
            )
        if not chunks:
            return []
        return [
            i + round(offset * fps)
            for i in attacks(np.concatenate(chunks), f.sample_rate, fps)
        ]


def separated(mask, row, above=False):
    # Look for a clear scan line between caption and display text.
    if above:
        mask = mask[::-1]
        row = len(mask) - 1 - row
    rows = mask.sum(axis=1)
    return bool(
        5 <= row < len(rows) - 4
        and rows[row - 4 : row + 5].max() > 2
        and (rows[max(0, row - 13) : row - 3] < 2).any()
    )


def caption_offset(layout):
    return (
        0.128
        if layout == "analog"
        else -0.206
        if layout == "dream"
        else -0.137
        if layout == "kinetic"
        else -0.10
    )


def check(clean, title, window, p=None, review=False):
    a, b = window
    if clean.shape != title.shape or not 0 <= a < b <= len(clean):
        raise ValueError("Mismatched proof or hold")
    lines = {"headline": []}
    if review and p and p["detail"]:
        lines["detail"] = []
    gaps = []
    ratios = []
    margins = []
    coverage = []
    for orig, frame in zip(clean[a:b], title[a:b]):
        mask = np.abs(frame.astype(float) - orig).max(2) > 32
        if p and p["detail"]:
            offset = p.get("caption_offset", caption_offset(p["style"]))
            row = round(((p["box"][1] + p["box"][3]) / 2 - offset) * len(mask))
            gaps.append(separated(mask, row, offset > 0))
        y, x = np.where(mask)
        if not len(x):
            return {"pass": False, "reason": "missing title"}
        h, w = mask.shape
        margins.append(
            min(x.min() / w, (w - 1 - x.max()) / w, y.min() / h, (h - 1 - y.max()) / h)
        )

        def luminance(pixels):
            rgb = pixels.astype(float) / 255
            return np.where(
                rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4
            ) @ np.array([0.2126, 0.7152, 0.0722])

        base = luminance(orig[mask])
        rendered = luminance(frame[mask])
        contrast = (np.maximum(base, rendered) + 0.05) / (
            np.minimum(base, rendered) + 0.05
        )
        ratios.append(float(np.percentile(contrast, 75)))
        if review:
            # Isolate the expected caption band so headline pixels cannot hide weak copy.
            caption = np.zeros(len(y), dtype=bool)
            if "detail" in lines:
                size = p.get("detail_size", 0.064 if p["style"] == "analog" else 0.035)
                caption = abs(y - row) <= max(2, round(w * size * 0.42))
                lines["detail"].append(
                    float(np.percentile(contrast[caption], 75))
                    if caption.any()
                    else 0.0
                )
            lines["headline"].append(
                float(np.percentile(contrast[~caption], 75))
                if (~caption).any()
                else 0.0
            )
        coverage.append(mask.mean())
    result = {
        "contrast": round(min(ratios), 2),
        "margin": round(float(min(margins)), 3),
        "changed": round(float(np.mean(coverage)), 3),
        "frames": b - a,
        "spacing": all(gaps) if gaps else None,
        "pass": bool(
            all(gaps)
            and min(ratios) >= 4.5
            and min(margins) >= 0.05
            and min(coverage) > 0.002
        ),
    }

    if review:
        cuts = [
            i
            for i in range(max(1, a), b)
            if np.mean(np.abs(clean[i].astype(float) - clean[i - 1])) > 17
        ]
        result["review"] = {key: round(min(values), 2) for key, values in lines.items()}
        result["review"]["cut_candidates"] = cuts
        result["review"]["weakest_frames"] = {
            key: a + int(np.argmin(values)) for key, values in lines.items()
        }
        result["pass"] = result["pass"] and all(
            min(values) >= 4.5 for values in lines.values()
        )
    return result


def setting(p):
    """Generate a pasteable Fusion branch. Wire the plate into TypeReveal.Background."""
    nodes = []

    def node(name, kind, **inputs):
        fields = []
        for k, v in inputs.items():
            if isinstance(v, tuple):
                field = 'SourceOp = "' + v[0] + '", Source = "' + v[1] + '"'
            elif isinstance(v, list):
                field = "Value = { " + ",".join(map(str, v)) + " }"
            elif isinstance(v, dict):
                field = "Expression = " + json.dumps(v["expression"])
            else:
                field = "Value = " + json.dumps(v, ensure_ascii=False)
            fields.append(k + " = Input { " + field + " }")
        nodes.append(
            name
            + " = "
            + kind
            + " { Inputs = { "
            + ", ".join(fields)
            + " }, ViewInfo = OperatorInfo { Pos = { "
            + str(110 * (len(nodes) % 4))
            + ", "
            + str(60 * (len(nodes) // 4))
            + " } } }"
        )

    x, y, r, b = p["box"]
    cx, cy = (x + r) / 2, 1 - (y + b) / 2
    a, i, o, z = p["keys"]
    env = f"max(0,min(1,(time-{a})/{i - a},({z}-time)/{z - o}))"

    def rgb(hexcode):
        return [int(hexcode[j : j + 2], 16) / 255 for j in (0, 2, 4)]

    red, green, blue = rgb(p["ink"])

    def line(k, text, font, style, size, x, y, tracking):
        node(
            k,
            "TextPlus",
            UseFrameFormatSettings=1,
            StyledText=text,
            Font=font,
            Style=style,
            Size=size,
            Center=[x, y],
            CharacterSpacing=tracking,
            Red1=red,
            Green1=green,
            Blue1=blue,
        )

    layout = p["style"]
    words = p["title"].split(maxsplit=1)
    stepped = p.get("hero") == "counterpoint"
    split = stepped or (layout in ("kinetic", "dream") and len(words) == 2)
    for j, word in enumerate(words if split else [p["title"]]):
        dx, dy = 0, 0
        if split:
            if stepped:
                dx, dy = p["centers"][j]
            elif layout == "kinetic":
                dx = (-0.218, 0.218)[j]
            else:
                dy = (0.065, -0.054)[j]
        size = min(
            p["size"],
            (0.52 if split else 0.95) / max(1, len(word) * 0.59 * p["tracking"]),
        )
        if layout == "auto":
            size = p["size"]
        if j and layout == "dream":
            line(
                "SecondWord",
                word,
                p["secondary"],
                "Book Italic",
                size * 1.15,
                cx,
                cy + dy,
                1,
            )
        else:
            line(
                ("Headline", "SecondWord")[j],
                word,
                p["font"],
                "Italic" if stepped and j else p["face"],
                size,
                cx + dx,
                cy + dy,
                p["tracking"],
            )
    second, caption = p["stagger"] or [a + 2, i]
    if split:
        node(
            "Words",
            "Merge",
            Background=("Headline", "Output"),
            Foreground=("SecondWord", "Output"),
            Blend={"expression": f"max(0,min(1,(time-{second})/{i - a}))"},
        )
    detail_y = cy + p.get("caption_offset", caption_offset(layout))
    line(
        "Byline",
        p["detail"],
        "Poppins" if layout == "dream" else p["secondary"],
        p.get("detail_face", "Medium" if layout in ("dream", "kinetic") else "Regular"),
        p.get("detail_size", 0.064 if layout == "analog" else 0.035),
        cx,
        detail_y,
        p.get("detail_tracking", 1 if layout == "analog" else 1.17),
    )
    node(
        "TypeBoth",
        "Merge",
        Background=("Words" if split else "Headline", "Output"),
        Foreground=("Byline", "Output"),
        Blend={"expression": f"max(0,min(1,(time-{caption})/8))"},
    )
    extra = {}
    if p["motion"] == "rise":
        extra["Center"] = {"expression": f"Point(0.5,0.5-0.04*(1-({env})))"}
    if p["motion"] == "punch":
        extra["Size"] = {"expression": f"1+0.08*(1-({env}))"}
    node(
        "TypeReveal",
        "Merge",
        Foreground=("TypeBoth", "Output"),
        Blend={"expression": env},
        **extra,
    )
    return "{ Tools = ordered() { " + ",\n".join(nodes) + " } }"


def bright_onset(frames, box):
    h, w = frames.shape[1:3]
    x, y, r, b = box
    region = frames[:, int(y * h) : int(b * h), int(x * w) : int(r * w)]
    if not region.size:
        raise ValueError("Crop too small")
    counts = (region.mean(3) > 210).sum((1, 2))
    if counts.max() < 3:
        return None
    return int(np.argmax(counts >= counts.max() * 0.5))


def scramble(title, fps, peak_width):
    """Plan native TextScramble slots using a measured maximum ink envelope."""
    if not (title.isascii() and title.isalnum() and len(set(title)) >= 2):
        raise ValueError("Use one ASCII word with at least two distinct letters or digits")
    if not 0 < peak_width < 1 or not 12 <= fps <= 240:
        raise ValueError("Supply peak width as a frame fraction and fps from 12 to 240")
    pitch = peak_width + .008
    count = len(title)
    if (count - 1) * pitch + peak_width > .9:
        raise ValueError("Reduce type size and remeasure peak width to keep safe margins")
    pool = "".join(dict.fromkeys(title))
    slots = []
    for i, letter in enumerate(title):
        lock = round(fps * (.3 + .5 * i / (count - 1)))
        if slots and lock <= slots[-1]["lock"]:
            raise ValueError("Too many letters for distinct locks at this frame rate")
        slots.append(dict(letter=letter, pool=pool.replace(letter, ""), lock=lock,
                          x=round(.5 + (i - (count - 1) / 2) * pitch, 7)))
    return dict(effect="letter-lock", slots=slots, swap_frames=round(fps / 15),
                settle_frames=round(fps / 10), hold_frames=round(fps * 1.2))


def main():
    parser = argparse.ArgumentParser(prog="./cinegabai type")
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("fonts")
    letters = commands.add_parser("scramble", help="Plan native per-letter TextScramble")
    letters.add_argument("title")
    letters.add_argument("fps", type=float)
    letters.add_argument("peak_width", type=float, help="Widest centered glyph at peak size including outline, as fraction of frame width")
    design = commands.add_parser("plan")
    design.add_argument("video", type=Path)
    design.add_argument("style", choices=["auto", *STYLES])
    design.add_argument(
        "--lead", action="store_true", help="Place introductory copy above the title"
    )
    design.add_argument("--role", choices=ROLES)
    design.add_argument("--mood", choices=DIRECTIONS)
    design.add_argument("--follow", type=Path)
    design.add_argument("--hero", choices=HEROES)
    design.add_argument("--hyperframes", action="store_true")
    design.add_argument("title")
    design.add_argument("detail")
    design.add_argument("output", type=Path)
    design.add_argument("--avoid", nargs=4, type=float, action="append", default=[])
    design.add_argument("--box", nargs=4, type=float)
    design.add_argument("--cue", action="append", type=int)
    review = commands.add_parser("check")
    review.add_argument(
        "--review", action="store_true", help="Check each line and flag possible cuts"
    )
    review.add_argument("clean", type=Path)
    review.add_argument("video", type=Path)
    review.add_argument("plan", type=Path)
    study = commands.add_parser("study")
    study.add_argument("video", type=Path)
    study.add_argument("--sheet", type=Path)
    study.add_argument("--at", type=float, required=True)
    study.add_argument("--box", type=float, nargs=4, required=True)
    args = parser.parse_args()

    def installed(style, family, face, second):
        return (
            face in available.get(family, [])
            and ("Book Italic" if style == "dream" else "Regular")
            in available.get(second, [])
            and (
                style not in ("dream", "kinetic")
                or "Medium" in available.get("Poppins", [])
            )
        )

    if args.cmd == "scramble":
        return scramble(args.title, args.fps, args.peak_width)
    if args.cmd == "fonts":
        available = fonts()
        return {
            name: [family, face, second]
            if installed(name, family, face, second)
            else None
            for name, (family, face, second, *_) in STYLES.items()
        }
    frames, fps, first, dims = inspect_clip(args.video, with_size=True)
    h, w = frames.shape[1:3]
    if args.cmd == "plan":
        cues = args.cue if args.cue is not None else audio_cues(args.video, fps, first)
        if args.style == "auto":
            if not args.role:
                raise ValueError("Choose a title role with --role.")
            prior = json.loads(args.follow.read_text()) if args.follow else None
            p = direct(
                frames,
                fps,
                args.title,
                args.detail,
                cues,
                args.role,
                args.mood,
                prior,
                args.avoid,
                args.box,
                font_measure(),
                hero=args.hero,
            )
            if args.lead:
                p["caption_offset"] = abs(p["caption_offset"])
                p["why"].append(
                    "Keep the introductory phrase above the destination to preserve reading order."
                )
        else:
            if args.mood or args.follow or args.role or args.lead or args.hero:
                raise ValueError("Use auto for film direction.")
            if args.box and args.avoid:
                raise ValueError("Choose either manual placement or protected regions")
            p = plan(
                args.style,
                args.title,
                args.detail,
                cues,
                len(frames),
                fps,
                args.box or place(frames, args.avoid, args.style),
            )
            x, y, r, b = p["box"]
            if not 0 <= x < r <= 1 or not 0 <= y < b <= 1:
                raise ValueError("Invalid box")
            region = frames[:, int(y * h) : int(b * h), int(x * w) : int(r * w)]
            if not region.size:
                raise ValueError("Crop too small")
            if p["style"] == "journal" and region.mean() <= 142:
                p["ink"] = "FFF4DB"
            p["ink"] = (
                ("510F0A" if args.style == "kinetic" else "1F1717")
                if region.mean() > 142
                else p["ink"]
            )
            available = fonts()
            if not installed(args.style, p["font"], p["face"], p["secondary"]):
                raise ValueError("Missing face. Run type fonts.")
        page = hyperframes(p, len(frames), *dims) if args.hyperframes else None
        folder = args.output
        folder.mkdir(parents=True, exist_ok=False, mode=0o700)
        if page:
            (folder / "index.html").write_text(page, encoding="utf-8")
        (folder / "Title.setting").write_text(setting(p))
        (folder / "plan.json").write_text(json.dumps(p, ensure_ascii=False))
        return p
    if args.cmd == "check":
        clean, rate, _ = inspect_clip(args.clean)
        p = json.loads(args.plan.read_text())
        if abs(rate - fps) > 0.01 or abs(rate - p["fps"]) > 0.01:
            raise ValueError("Frame rates differ")
        return check(
            clean,
            frames,
            [(p["stagger"] or p["keys"][:2])[-1] + 8, p["keys"][2]],
            p,
            review=args.review,
        )
    x, y, r, b = args.box
    if not (0 <= x < r <= 1 and 0 <= y < b <= 1 and 0 <= args.at < len(frames) / fps):
        raise ValueError("Invalid crop or cue")
    start = max(0, round(args.at * fps) - round(fps))
    onset = bright_onset(
        frames[start : round(args.at * fps) + round(fps) + 1], args.box
    )
    selected = frames[
        round(args.at * fps) if round(args.at * fps) < len(frames) else -1,
        int(y * h) : int(b * h),
        int(x * w) : int(r * w),
    ]
    # Estimate the bright accent in a dark title region. Background lights can dominate.
    bright = selected[selected.max(2) >= np.percentile(selected.max(2), 97)]
    accent = "#" + "".join(f"{x:02x}" for x in np.median(bright, axis=0).astype(int))
    values = []
    for i in range(
        max(0, round(args.at * fps) - round(fps)),
        min(len(frames), round(args.at * fps) + round(fps) + 1),
        max(1, round(fps / 6)),
    ):
        region = frames[i, int(y * h) : int(b * h), int(x * w) : int(r * w)].mean(2)
        values.append(
            [i, round(float(region.mean()), 1), round(float(region.std()), 1)]
        )
    if args.sheet:
        from PIL import Image, ImageDraw

        sheet = Image.new("RGB", (3 * w, (h + 18) * ((len(values) + 2) // 3)))
        draw = ImageDraw.Draw(sheet)
        for j, (index, *_) in enumerate(values):
            left, top = j % 3 * w, j // 3 * (h + 18)
            sheet.paste(Image.fromarray(frames[index]), (left, top))
            draw.text((left + 4, top + h + 1), f"{index}    {index / fps:.3f} s")
        with args.sheet.open("xb") as handle:
            sheet.save(handle, format="JPEG", quality=94)
    return {
        "box": args.box,
        "fps": fps,
        "bright_onset_candidate": None if onset is None else start + onset,
        "highlight_candidate": accent,
        "frame_brightness_spread": values,
    }


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False, separators=(",", ":")))
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc

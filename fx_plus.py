"""Reference timing, local art direction and optional macOS rendering helpers."""

import json
import subprocess
from contextlib import contextmanager
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageFilter, ImageOps

SHADERS = ["tides", "ember"]
GRAPHICS = ["route", "album"]


def analyze(frames, fps):
    # Compare each cell to both endpoints. Require a persistent crossing.
    n, h, w = frames.shape[:3]
    times = []
    endpoint = []
    for y in range(3):
        for x in range(3):
            patch = frames[
                :, y * h // 3 : (y + 1) * h // 3, x * w // 3 : (x + 1) * w // 3
            ].astype("f")
            before = np.abs(patch - patch[0]).mean(axis=(1, 2, 3))
            after = np.abs(patch - patch[-1]).mean(axis=(1, 2, 3))
            endpoint.append(before[-1])
            if before[-1] < 8:
                return {"kind": "uncertain", "reason": "weak endpoint separation"}
            stable = before > after
            k = (
                int(np.flatnonzero(stable[:-1] & stable[1:])[0])
                if (stable[:-1] & stable[1:]).any()
                else n - 1
            )
            times.append(k)
    lo, hi = min(times), max(times)
    cells = [v - lo for v in times]
    kind = (
        "grid"
        if hi - lo >= 4 and len(set(times)) >= 5
        else "cut"
        if hi - lo <= 1
        else "mixed"
    )
    # A gradual pan can produce staggered endpoint crossings too.
    jumps = np.abs(np.diff(frames.astype("f"), axis=0))
    strengths = [
        float(
            jumps[
                k - 1, y * h // 3 : (y + 1) * h // 3, x * w // 3 : (x + 1) * w // 3
            ].mean()
        )
        for (y, x), k in zip(np.ndindex(3, 3), times)
    ]
    if np.median(np.array(strengths) / endpoint) < 0.18 or np.median(strengths) < 6:
        kind = "gradual"
    return {
        "kind": kind,
        "first": lo,
        "last": hi,
        "cells": cells,
        "fps": round(fps, 4),
        "seconds": round((hi - lo + 1) / fps, 3),
    }


def region_frame(pixels, region):
    x, y, w, h = region
    if (
        min(x, y) < 0
        or min(w, h) < 3
        or x + w > pixels.shape[1]
        or y + h > pixels.shape[0]
    ):
        raise ValueError(
            "Study region must fit the displayed frame and contain all nine cells"
        )
    return np.asarray(
        Image.fromarray(pixels[y : y + h, x : x + w]).resize(
            (216, 126), Image.Resampling.BOX
        )
    )


def study(video, at, span, region=None):
    if not (0 < span <= 4 and at >= span / 2):
        raise ValueError("Use a centered window up to four seconds")
    frames = []
    with (
        video.open("rb") as file,
        av.open(
            file,
            options={
                "protocol_whitelist": "file",
                "format_whitelist": "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm",
            },
        ) as src,
    ):
        v = src.streams.video[0]
        rate = float(v.average_rate)
        start = (v.start_time or 0) * v.time_base
        t = at - span / 2
        src.seek(int((t + start) / v.time_base), stream=v)
        for f in src.decode(video=0):
            seconds = float(f.pts * v.time_base - start)
            if seconds < t - 0.00001:
                continue
            if seconds >= t + span - 0.00001:
                break
            if not frames:
                origin = seconds
            if abs((seconds - origin) * rate - len(frames)) > 0.1 or len(frames) >= 480:
                raise ValueError("Use a short constant-rate reference")
            rotation = int(f.rotation / 90)
            if region is not None:
                pixels = np.rot90(f.to_ndarray(format="rgb24"), rotation)
                frames.append(region_frame(pixels, region))
            else:
                small = f.reformat(width=216, height=126, format="rgb24").to_ndarray()
                frames.append(np.rot90(small, rotation))
    if len(frames) < 4 or len(frames) < span * rate - 1:
        raise ValueError("Incomplete reference window")
    return dict(analyze(np.array(frames), rate), origin=round(origin, 5))


def history(path, variants):
    rows = json.loads(path.read_text())
    if not isinstance(rows, list) or any(
        not isinstance(row, dict)
        or row.get("effect") not in variants
        or type(row.get("start")) is not int
        or row["start"] < 0
        for row in rows
    ):
        raise ValueError("Supply a list of approved effects with record starts")
    return [row["effect"] for row in sorted(rows, key=lambda item: item["start"])]


def select(candidates, recent, home):
    from travel_agent import Run

    weights = dict.fromkeys(candidates, 0)
    for pref in Run(home, "fx").learned():
        if pref["feature"] != "transition":
            continue
        if pref["favor"] in weights:
            weights[pref["favor"]] += pref["margin"]
        if pref["over"] in weights:
            weights[pref["over"]] -= pref["margin"]
    families = [
        {"grid", "shutter", "split", "triptych", "mosaic", "inset"},
        {"burn", "leak", "flash", "ember"},
        {"tides", "ripple", "morph"},
        {"whip", "zoom", "smear"},
        {"silhouette", "carry", "prelap"},
        {"burst", "landing"},
    ]
    family = lambda key: next((f for f in families if key in f), {key})
    history = recent[-6:]
    repeated = {k for k in history if k != "clean" and history.count(k) >= 2}
    blocked = set(repeated)
    if history:
        blocked.update(family(history[-1]))
    usable = [k for k in weights if k not in blocked and weights[k] >= 0]
    pick = max(usable, key=weights.get, default="clean")
    return {
        "pick": pick,
        "repeats": sorted(repeated),
        "blocked": sorted(blocked.intersection(weights)),
        "scores": weights,
    }


def guard(original, treated, mask):
    matte = (
        Image.fromarray(mask)
        .filter(ImageFilter.MaxFilter(5))
        .filter(ImageFilter.GaussianBlur(2))
    )
    return np.asarray(
        Image.composite(Image.fromarray(original), Image.fromarray(treated), matte)
    )


def route(points, duration, frames, width, height):
    if (
        not points
        or not 2 <= len(points) <= 8
        or any(len(p) != 2 or not all(0.06 <= v <= 0.94 for v in p) for p in points)
    ):
        raise ValueError("Supply 2–8 normalized inset schematic waypoints")
    coords = [(round(x * width), round(y * height)) for x, y in points]
    if len(set(coords)) != len(coords):
        raise ValueError("Distinct route points required")
    path = "M" + " L".join(f"{x} {y}" for x, y in coords)
    size = max(2, round(width * 0.003))
    dots = "".join(
        f'<circle cx="{x}" cy="{y}" r="{size * 2}" fill="#ffe6b1" stroke="#142827" stroke-width="{size / 2}"/>'
        for x, y in coords
    )
    end = 100 * (frames - 1) / frames
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Journey</title><style>
body{{margin:0;background:transparent}} svg{{animation:fade {duration}s linear both}}
path{{stroke-dasharray:1;animation:line {duration}s ease-in-out both}}
@keyframes line{{0%,10%{{stroke-dashoffset:1}}76%,100%{{stroke-dashoffset:0}}}}
@keyframes fade{{0%,{end}%,100%{{opacity:0}}13%,80%{{opacity:1}}}}
</style></head><body><main data-composition-id="journey" data-no-timeline data-start="0" data-duration="{duration}" data-width="{width}" data-height="{height}">
<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<path d="{path}" pathLength="1" fill="none" stroke="#123030" stroke-width="{size + 3}"/>
<path d="{path}" pathLength="1" fill="none" stroke="#ffe6b1" stroke-width="{size}"/>{dots}</svg></main></body></html>"""


def album(plate, rgba, pics, bars):
    w, h = plate.shape[1], plate.shape[0] - bars * 2
    canvas = Image.fromarray(plate)
    ink = Image.new("RGB", (w, h), "#fff1d3")
    alpha = Image.fromarray(rgba[:, :, 3]).resize((w, h))
    border = max(2, round(0.005 * w))
    for i, pic in enumerate(pics):
        x, y = round(w * (0.055 + 0.306 * i)), round(h * (0.11 + 0.07 * (i % 2)))
        tw, th = round(w * 0.278), round(h * 0.70)
        image = ImageOps.fit(
            Image.fromarray(pic[bars : bars + h]), (tw - 2 * border, th - 3 * border)
        )
        ink.paste(image, (x + border, y + border))
    # Reduce competition from the background as the cards arrive.
    fade = alpha.getextrema()[1] / 255
    background = canvas.crop((0, bars, w, bars + h))
    canvas.paste(
        Image.blend(
            background, Image.new("RGB", background.size, "#0d1c21"), fade * 0.6
        ),
        (0, bars),
    )
    canvas.paste(ink, (0, bars), alpha)
    return np.asarray(canvas)


@contextmanager
def worker(mode, spec):
    if not mode:
        yield None
        return
    source = Path(__file__).parent / "skills/cinematic-hyperframes/field.swift"
    width, height = spec["width"], spec["height"]
    size = width * height
    with subprocess.Popen(
        ["swift", "-O", str(source), mode, str(width), str(height)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as process:

        def field(data):
            process.stdin.write(data)
            process.stdin.flush()
            result = process.stdout.read(size)
            if len(result) != size:
                raise RuntimeError(
                    "Missing native mask. Verify Swift, Metal and Vision availability."
                )
            return np.frombuffer(result, dtype=np.uint8).reshape(height, width)

        try:
            yield field
        finally:
            process.stdin.close()
            if process.wait() != 0:
                raise RuntimeError(
                    "Native mask failed. Keep clean and inspect the source."
                )


def shader(name, a, b, rgba, field):
    signal = int(rgba[0, 0, 3])
    matte = field(bytes([signal]))
    out = Image.composite(
        Image.fromarray(b), Image.fromarray(a), Image.fromarray(matte)
    )
    if name == "tides":
        return np.asarray(out)
    t = matte.astype("f") / 255
    glow = (4 * t * (1 - t))[..., None] * np.array([81, 37, 9], dtype="f")
    return np.clip(np.asarray(out) + glow, 0, 255).astype("uint8")


def protected_masks(masks):
    # Conservative one-frame padding in each direction. Never invent a long track.
    source = iter(masks)
    current = next(source, None)
    previous = current
    while current is not None:
        following = next(source, None)
        yield np.maximum(
            np.maximum(previous, current), current if following is None else following
        )
        previous, current = current, following


def map_base(plate, chart, index, n, bars):
    h, w = plate.shape[:2]
    background = Image.fromarray(plate)
    active = Image.fromarray(chart).resize((w, h - bars * 2))
    progress = min(index, n - 1 - index) / max(1, n - 1)
    strength = round(min(1, progress / 0.16) * 224)
    background.paste(active, (0, bars), Image.new("L", active.size, strength))
    return np.asarray(background)

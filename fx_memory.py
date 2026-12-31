"""HyperFrames timing and motion composites for the travel transition library."""

import itertools

import numpy as np
from PIL import Image, ImageFilter, ImageOps

# Nominal 30 fps duration, auxiliary plate count and person matte source.
MOSAIC_WAVE = (0, 3, 4, 0, 2, 6, 7, 2, 5, 9, 9, 5, 3, 8, 8, 3, 1, 4, 5, 1)
RECIPES = {
    "triptych": (63, 2, None),
    "mosaic": (54, 20, "a"),
    "silhouette": (12, 0, "b"),
    "smear": (12, 0, None),
    "burst": (52, 9, None),
    "carry": (14, 0, "a"),
    "inset": (18, 1, None),
    "prelap": (14, 0, "b"),
    "landing": (48, 5, None),
}


def duration(name, fps):
    return max(11, round(RECIPES[name][0] * fps / 30))


def inputs(name, memories, matte):
    _, n, side = RECIPES[name]
    if len(memories) != n:
        raise ValueError(f"{name} requires {n} aligned memory plates")
    if matte and not side:
        raise ValueError("No subject matte required for this recipe")
    return side


def page(name, n, fps, w, h):
    """Animate the reveal in the alpha channel, including the outgoing hold."""
    rows, cols = {"mosaic": (5, 4), "triptych": (1, 3)}.get(name, (1, 1))
    rules = []
    for i in range(cols * rows):
        row, col = divmod(i, cols)
        if name == "triptych":
            start = (col * 6) / 63
            keys = [(start, 0), (start + 2 / 63, 0.7), (0.86, 0.7), (1, 1)]
        elif name == "mosaic":
            # Fill the perimeter before crossing behind the subject.
            wave = MOSAIC_WAVE[i]
            start = wave * 0.075
            keys = [(start, 0), (start + 0.05, 0.7), (0.86, 0.7), (1, 1)]
        else:
            keys = {
                "silhouette": [(0.19, 0), (0.48, 0.5), (0.76, 1)],
                "smear": [(0.12, 0), (0.44, 0.35), (0.56, 0.65), (0.88, 1)],
                "burst": [(0, 0), (1, 1)],
                "carry": [(0.18, 0), (0.3, 0.34), (0.68, 0.66), (0.88, 1)],
                "inset": [(0.08, 0), (0.25, 0.32), (0.6, 0.5), (0.94, 1)],
                "prelap": [(0.12, 0), (0.29, 0.34), (0.73, 0.66), (0.86, 1)],
                "landing": [(0, 0), (0.58, 0.75), (0.7, 1)],
            }[name]
        stops = "".join(f"{t * (n - 1) / n * 100:.7f}%{{opacity:{v}}}" for t, v in keys)
        x0, x1 = col * w // cols, (col + 1) * w // cols
        y0, y1 = row * h // rows, (row + 1) * h // rows
        rules.append(
            f"@keyframes {name}{i}{{0%{{opacity:0}}{stops}100%{{opacity:1}}}}i:nth-child({i + 1}){{left:{x0}px;top:{y0}px;width:{x1 - x0}px;height:{y1 - y0}px;animation:{name}{i} {n / fps}s linear both}}"
        )
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>{name}</title><style>
body{{margin:0;background:transparent}}main{{position:relative;width:{w}px;height:{h}px;overflow:hidden}}i{{position:absolute;background:white}}
{"".join(rules)}</style></head><body><main data-composition-id="fx" data-no-timeline data-start="0" data-duration="{n / fps}" data-width="{w}" data-height="{h}">{"<i></i>" * (rows * cols)}</main></body></html>"""


def check_mask(mask):
    fraction = float((mask > 127).mean())
    if not 0.001 <= fraction <= 0.9:
        raise ValueError(
            "Unreliable subject matte. Supply a tracked white-on-black matte or keep clean."
        )
    return fraction


def fade(a, b, t):
    return Image.blend(a, b, max(0.0, min(1.0, float(t))))


def fit(pic, size):
    return ImageOps.fit(Image.fromarray(pic), size, method=Image.Resampling.BILINEAR)


def compose(name, a, b, alpha, pictures, mask, insert=None):
    """Use spatial alpha for tiles and eased phase for the other recipes."""
    if name in ("burst", "landing") and insert is not None:
        if insert == "A":
            return a
        if insert == "B":
            return b
    elif alpha.max() <= 1:
        return a
    elif alpha.min() >= 254:
        return b
    h, w = alpha.shape
    left, right = Image.fromarray(a), Image.fromarray(b)
    p = float(alpha.min()) / 255
    if name in ("triptych", "mosaic"):
        rows, cols = (1, 3) if name == "triptych" else (5, 4)
        sources = [pictures[0], b, pictures[1]] if rows == 1 else pictures
        wall = left.copy()
        for i, pic in enumerate(sources):
            y, x = divmod(i, cols)
            x0, x1 = x * w // cols, (x + 1) * w // cols
            y0, y1 = y * h // rows, (y + 1) * h // rows
            tile = fit(pic, (x1 - x0, y1 - y0))
            amount = float(alpha[(y0 + y1) // 2, (x0 + x1) // 2]) / 178
            if amount > 0:
                wall.paste(fade(left.crop((x0, y0, x1, y1)), tile, amount), (x0, y0))
        exit_phase = max(0, min(1, (p - 0.71) / 0.29))
        if name == "triptych":
            if exit_phase:
                margin = round((1 - exit_phase) * w / 3)
                wall.paste(right.crop((margin, 0, w - margin, h)), (margin, 0))
        else:
            subject = Image.fromarray(mask).filter(
                ImageFilter.GaussianBlur(max(1, w / 500))
            )
            offset = round(exit_phase * h)
            wall.paste(left, (0, -offset), subject)
            if offset:
                wall.paste(right, (0, h - offset))
        return np.asarray(wall)
    if name in ("silhouette", "carry", "prelap"):
        subject = Image.fromarray(mask).filter(
            ImageFilter.GaussianBlur(max(1, w / 500))
        )
        if name == "silhouette":
            shape = Image.composite(
                Image.new("RGB", (w, h), (255, 236, 197)), left, subject
            )
            out = fade(fade(left, shape, p * 1.6), right, (p - 0.46) / 0.36)
        else:
            fore, back = (left, right) if name == "carry" else (right, left)
            overlap = Image.composite(fore, back, subject)
            out = fade(fade(left, overlap, p / 0.32), right, (p - 0.68) / 0.32)
    elif name == "smear":
        power = 4 * p * (1 - p)
        base = fade(left, right, (p - 0.27) / 0.46)
        radius = max(1, round(w * 0.14 * power))
        # Extend edge pixels before a horizontal sliding average. No wrap at edges.
        src = np.pad(
            np.asarray(base), ((0, 0), (radius + 1, radius), (0, 0)), mode="edge"
        )
        sums = src.cumsum(axis=1, dtype=np.int32)
        span = 2 * radius + 1
        blurred = (sums[:, span:] - sums[:, :-span]) // span
        out = fade(
            Image.fromarray(blurred.astype("uint8")),
            Image.new("RGB", (w, h), (255, 171, 83)),
            0.38 * power**4,
        )
    elif name == "inset":
        out = left.copy()
        scale = 0.48 * min(1, p / 0.32) + 0.24 * max(0, (p - 0.32) / 0.68)
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        tile = fit(pictures[0], size)
        inset = ImageOps.expand(tile, max(1, w // 420), "ivory")
        out.paste(inset, ((w - inset.width) // 2, (h - inset.height) // 2))
        if p > 0.52:
            r = (p - 0.52) / 0.48
            dx, dy = round(w * (1 - r) / 2), round(h * (1 - r) / 2)
            out.paste(right.crop((dx, dy, w - dx, h - dy)), (dx, dy))
    elif name == "burst":
        index = insert - 1
        pad = max(1, round(h * 0.042 * min(1, p * 9, (1 - p) * 10)))
        out = Image.new("RGB", (w, h), (173, 43, 29))
        out.paste(fit(pictures[index], (w - 2 * pad, h - 2 * pad)), (pad, pad))
    elif name == "landing":
        out = Image.fromarray(pictures[insert - 1])
    else:
        raise ValueError("Unknown transition")
    return np.asarray(out)


def ranges(name, n, start):
    """Exclusive record ranges. Memory numbers follow the CLI input order."""
    if name == "burst":
        beats = (0, 6, 11, 16, 21, 27, 32, 38, 44, 50)
        end = n - 1
    elif name == "landing":
        beats = (0, 6, 11, 16, 22, 28)
        end = round(n * 29 / 48)
    else:
        raise ValueError("A native list needs a montage")
    if end < len(beats):
        raise ValueError("Montage too short")
    edges = [0] + [1 + round(t * (end - 1) / beats[-1]) for t in beats] + [n]
    return [
        [label, start + a, start + b]
        for label, (a, b) in zip(
            ["A", *range(1, len(beats)), "B"], itertools.pairwise(edges), strict=True
        )
    ]

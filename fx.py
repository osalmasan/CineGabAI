"""Short reusable HyperFrames mattes, transparent accents and local two-plate proofs."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageFilter

import fx_memory as kit
import fx_plus as plus

CUTS = [
    "grid",
    "burn",
    "leak",
    "zoom",
    "luma",
    "split",
    "flash",
    "whip",
    "morph",
    "ripple",
    "chroma",
    "shutter",
]
LAYERS = ["amber", "prism", "dust", "vignette", "mist", "streak", "bloom", "frame"]
TRANSITIONS = CUTS + plus.SHADERS + list(kit.RECIPES)
RATES = (24, 25, 30, 50, 60)


def page(effect, frames, fps, width, height, study=None, points=None):
    if (
        effect not in TRANSITIONS + LAYERS + plus.GRAPHICS
        or fps not in RATES
        or not 11 <= frames <= fps * 10
    ):
        raise ValueError("Choose a listed recipe and 11 frames to 10 seconds.")
    if any(n % 2 or not 64 <= n <= 4096 for n in (width, height)):
        raise ValueError("Use even dimensions from 64 to 4096.")
    if study is not None and effect != "grid":
        raise ValueError("Reference timing requires grid")
    if points is not None and effect != "route":
        raise ValueError("Waypoints require route")
    if effect in kit.RECIPES:
        return kit.page(effect, frames, fps, width, height)
    duration = frames / fps
    if effect == "route":
        return plus.route(points, duration, frames, width, height)
    rules = []
    elements = []

    def layer(css, start, end, first, last, mid=""):
        k = len(elements)
        pct = lambda t: round(t * (frames - 1) * 100 / frames, 6)
        middle = f"{pct(0.5)}%{{{mid}}}" if mid else ""
        if effect == "album":
            middle = f"{pct(0.32)}%,{pct(0.68)}%{{{mid}}}"
        rules.append(f"""@keyframes cue{k}{{
0%,{pct(start)}%{{{first}}}
{middle}
{pct(end)}%,100%{{{last}}}
}}
#s{k}{{{css};animation:cue{k} {duration}s cubic-bezier(.42,0,.58,1) both}}""")
        elements.append(f'<i id="s{k}"></i>')

    if effect == "grid":
        pattern = (0, 3, 6, 2, 5, 7, 1, 4, 8)
        if study is not None:
            cells = study.get("cells", [])
            if (
                study.get("kind") != "grid"
                or len(cells) != 9
                or any(type(v) != int or not 0 <= v < 480 for v in cells)
                or max(cells) == 0
            ):
                raise ValueError("A confirmed grid study is required")
            pattern = [8 * v / max(cells) for v in cells]
        for k, order in enumerate(pattern):
            row, col = divmod(k, 3)
            start = 0.05 + 0.092 * order
            layer(
                f"top:{row * 100 / 3}%;left:{col * 100 / 3}%;width:calc(100% / 3 + 1px);height:calc(100% / 3 + 1px)",
                start,
                start + 0.14,
                "clip-path:inset(0 100% 0 0)",
                "clip-path:inset(0)",
            )
    elif effect == "album":
        for i in range(3):
            layer(
                f"left:{5.5 + 30.6 * i}%;top:{11 + 7 * (i % 2)}%;width:27.8%;height:70%",
                0.09 * i,
                0.82 + 0.09 * i,
                "opacity:0;clip-path:inset(100% 0 0 0)",
                "opacity:0;clip-path:inset(0 0 100% 0)",
                "opacity:1;clip-path:inset(0)",
            )
    elif effect in plus.SHADERS:
        layer("", 0, 1, "opacity:0", "opacity:1")
    elif effect == "shutter":
        for k in range(8):
            edge = "0 100% 0 0" if k % 2 else "0 0 0 100%"
            layer(
                f"top:{12.5 * k}%;height:calc(12.5% + 1px)",
                0.045 * k,
                0.65 + 0.045 * k,
                f"clip-path:inset({edge})",
                "clip-path:inset(0)",
            )
    elif effect == "split":
        layer("", 0, 1, "clip-path:inset(0 50%)", "clip-path:inset(0 0%)")
    elif effect == "whip":
        layer(
            "filter:blur(10px);inset:-15%",
            0,
            1,
            "transform:translateX(-115%)",
            "transform:translateX(0%)",
            "transform:translateX(-50%)",
        )
    elif effect in CUTS:
        begin, end = {
            "burn": (0.03, 0.92),
            "leak": (0.10, 0.86),
            "zoom": (0.24, 0.76),
            "luma": (0.0, 1),
            "flash": (0.36, 0.64),
            "morph": (0.05, 0.95),
            "ripple": (0.12, 0.88),
            "chroma": (0.2, 0.8),
        }[effect]
        layer("", begin, end, "opacity:0", "opacity:1")
    elif effect == "dust":
        for k in range(36):
            layer(
                f"background:#ffe4b0;left:{(k * 37) % 100}%;top:{(k * k * 19 + k) % 100}%;width:{1 + k % 4}px;height:{1 + k % 4}px;border-radius:50%",
                0,
                1,
                "opacity:0;transform:translateY(18px)",
                "opacity:0;transform:translateY(-24px)",
                f"opacity:{0.14 + 0.06 * (k % 6)};transform:translateY(0)",
            )
    else:
        css, peak, dx = {
            "amber": (
                "background:radial-gradient(ellipse at 0% 70%,#ff9235 0%,#f8491844 31%,transparent 65%)",
                0.78,
                22,
            ),
            "prism": (
                "background:linear-gradient(115deg,transparent 35%,#ffe6be88 43%,#f2775980 46%,#7aaff780 52%,transparent 59%)",
                0.54,
                50,
            ),
            "vignette": (
                "background:radial-gradient(ellipse,#1110 36%,#100b1c 90%)",
                0.62,
                0,
            ),
            "mist": (
                "background:radial-gradient(ellipse at 60% 94%,#e2fcff,transparent 47%)",
                0.32,
                10,
            ),
            "streak": (
                "background:linear-gradient(transparent 46%,#5faaff55 49%,#fff 50%,#7fc3ff44 51%,transparent 54%);mask-image:radial-gradient(ellipse,#000,transparent 66%)",
                0.85,
                40,
            ),
            "bloom": (
                "background:radial-gradient(circle at 65% 32%,#fffbe7,#ffc58355 16%,transparent 41%)",
                0.77,
                6,
            ),
            "frame": (
                "background:transparent;box-shadow:inset 0 0 0 1.2vmin #fff4d5",
                0.87,
                0,
            ),
        }[effect]
        layer(
            css,
            0,
            1,
            f"opacity:0;transform:translateX(-{dx}%)",
            "opacity:0;transform:translateX(0)",
            f"opacity:{peak};transform:translateX(0)",
        )
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Matte</title><style>
body{{margin:0;background:transparent}}main{{width:{width}px;height:{height}px;position:relative;overflow:hidden}}
i{{position:absolute;inset:0;background:white}}
{"".join(rules)}</style></head><body>
<main data-composition-id="fx" data-no-timeline data-start="0" data-duration="{duration}" data-width="{width}" data-height="{height}">{"".join(elements)}</main>
</body></html>"""


def validate(path, spec):
    with av.open(str(path)) as c:
        v = c.streams.video[0]
        if (v.cctx.width, v.cctx.height, v.average_rate) != (
            spec["width"],
            spec["height"],
            spec["fps"],
        ) or not v.cctx.format.name.startswith(("yuva", "rgba", "gbrap")):
            raise ValueError("Unexpected mask format or rate")
        alpha = []
        for f in c.decode(video=0):
            m = f.to_ndarray(format="rgba")[:, :, 3]
            alpha.append((int(m.min()), int(m.max())))
    last = 255 if spec["effect"] in TRANSITIONS else 0
    if (
        len(alpha) != spec["frames"]
        or alpha[0][1] > 1
        or abs(alpha[-1][0] - last) > 1
        or abs(alpha[-1][1] - last) > 1
        or max(x[1] for x in alpha) < 2
    ):
        raise ValueError(
            f"Check alpha endpoints and count {len(alpha)} {alpha[:1]} {alpha[-1:]}"
        )
    return len(alpha)


@contextmanager
def staging(target):
    # Publish only completed media and preserve existing user files.
    if target.exists():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        temp = Path(work) / target.name
        yield temp
        with temp.open("rb") as source, target.open("xb") as dest:
            shutil.copyfileobj(source, dest)


def render_env():
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1"}
    home = Path(env.get("HF_HOME", Path.home() / ".local/share/cinegabai-hf"))
    local = home / "node_modules/.bin"
    if local.is_dir():
        env["PATH"] = os.pathsep.join([str(local), env.get("PATH", os.defpath)])
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if chrome.is_file():
        env.setdefault("HYPERFRAMES_BROWSER_PATH", str(chrome))
    return env


def build(
    root,
    effect,
    frames=None,
    fps=30,
    width=1280,
    height=720,
    render=False,
    study=None,
    points=None,
):
    if frames is None:
        frames = kit.duration(effect, fps) if effect in kit.RECIPES else 21
    html = page(effect, frames, fps, width, height, study, points)
    key = hashlib.sha256(html.encode()).hexdigest()[:16]
    folder = root / (effect + "-" + key)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    spec = {
        "effect": effect,
        "frames": frames,
        "fps": fps,
        "width": width,
        "height": height,
    }
    for name, data in [("index.html", html), ("cue.json", json.dumps(spec))]:
        path = folder / name
        if not path.exists():
            with path.open("x") as f:
                f.write(data)
        if path.read_text() != data:
            raise ValueError("Changed composition. Use a fresh cache.")
    movie = folder / "alpha.mov"
    cached = movie.exists()
    start = time.monotonic()
    if render:
        if not cached:
            with staging(movie) as pending, (folder / "render.log").open("a") as log:
                subprocess.run(
                    [
                        "hyperframes",
                        "render",
                        str(folder.resolve()),
                        "--strict",
                        "--format",
                        "mov",
                        "--fps",
                        str(fps),
                        "--workers",
                        "2",
                        "-o",
                        str(pending.resolve()),
                    ],
                    env=render_env(),
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                )
                validate(pending, spec)
        else:
            validate(movie, spec)
    details = {}
    if effect in kit.RECIPES:
        _, count, side = kit.RECIPES[effect]
        details = {"frames": frames, "memories": count, "matte_source": side}
        if effect in ("burst", "landing"):
            details["cuts"] = kit.ranges(effect, frames, 0)
    return {
        **details,
        "folder": str(folder),
        "cached": cached,
        "seconds": round(time.monotonic() - start, 3),
    }


def window(frames, cue, total):
    start = cue - frames // 2
    if start < 0 or start + frames > total:
        raise ValueError("Insufficient handles at this cue")
    return start, start + frames


def blend(effect, a, b, mask):
    """Use the rendered alpha as a spatial matte or an eased progress signal."""
    if effect in ("grid", "shutter", "split", "whip"):
        im = Image.composite(
            Image.fromarray(b), Image.fromarray(a), Image.fromarray(mask)
        )
        if effect == "whip":
            power = 4 * (mask.mean() / 255) * (1 - mask.mean() / 255)
            if power > 0.05:
                im = im.resize(
                    (max(2, int(im.width / (1 + power * 20))), im.height),
                    Image.Resampling.BOX,
                ).resize(im.size, Image.Resampling.BILINEAR)
        return np.asarray(im)
    p = float(mask.mean() / 255)
    if p <= 0 or p >= 1:
        return b if p >= 1 else a
    h, w = mask.shape
    y, x = np.ogrid[-1 : 1 : complex(h), -1 : 1 : complex(w)]
    power = 4 * p * (1 - p)
    mix = p
    light = 0
    if effect in ("zoom", "morph", "ripple", "chroma"):
        if effect == "zoom":

            def push(src):
                img = Image.fromarray(src)
                pad = int(w * 0.085 * power)
                dy = int(h * 0.085 * power)
                return np.asarray(
                    img.crop((pad, dy, w - pad, h - dy))
                    .resize((w, h))
                    .filter(ImageFilter.GaussianBlur(2 * power))
                )

            a, b = push(a), push(b)
        else:
            if effect == "ripple":
                radius = np.hypot(x, y)
                shift = power * np.sin(21 * radius - 10 * p) * 0.014
                dx, dy = x * shift, y * shift
            else:
                dx, dy = power * np.sin(y * 3) * 0.045, power * np.sin(x * 3) * 0.03

            def warp(src, sign):
                if effect == "chroma":
                    steps = int(power * w * 0.009)
                    cols = np.arange(w)
                    return np.stack(
                        [
                            src[:, np.clip(cols + sign * k * steps, 0, w - 1), c]
                            for c, k in enumerate((-1, 0, 1))
                        ],
                        axis=2,
                    )
                return src[
                    np.clip(
                        np.rint(np.arange(h)[:, None] + sign * dy * h).astype(int),
                        0,
                        h - 1,
                    ),
                    np.clip(
                        np.rint(np.arange(w) + sign * dx * w).astype(int), 0, w - 1
                    ),
                ]

            a, b = warp(a, 1), warp(b, -1)
    elif effect == "luma":
        luma = np.dot(a, [0.2126, 0.7152, 0.0722]) / 255
        mix = np.clip((p * 1.35 + luma - 1) / 0.35, 0, 1)[..., None]
    elif effect in ("burn", "leak"):
        edge = (x + 1) / 2 + (
            0.055 * np.sin(12 * y + np.sin(x * 18)) + 0.026 * np.sin(27 * y)
            if effect == "burn"
            else 0.15 * y
        )
        d = (1.5 * p - 0.25) - edge
        mix = np.clip(0.5 + d * (12 if effect == "burn" else 3), 0, 1)[..., None]
        light = (
            power
            * np.exp(-((d / (0.085 if effect == "burn" else 0.38)) ** 2))[..., None]
            * [216, 102, 37]
        )
    elif effect == "flash":
        light = power**3 * 190
    else:
        raise ValueError("Unknown transition")
    return np.clip(a * (1 - mix) + b * mix + light, 0, 255).astype("uint8")


def critique(clean, treated, cue, frames):
    if clean.shape != treated.shape:
        raise ValueError("Mismatched plates")
    start, end = window(frames, cue, len(clean))

    def spike(x):
        return round(
            float(np.abs(np.diff(x.astype("f"), axis=0)).mean(axis=(1, 2, 3)).max()), 2
        )

    delta = np.abs(clean.astype("f") - treated).mean(axis=(1, 2, 3))
    outside = float(np.max(delta[:start].tolist() + delta[end:].tolist(), initial=0))
    c, t = clean[start:end], treated[start:end]
    peak = round(float(np.max(np.abs(np.diff(t.mean(axis=(1, 2, 3)))))), 2)
    original, edited = spike(c), spike(t)
    decision = "review"
    if outside > 3 or peak > 45:
        decision = "hold"
    elif delta.max() < 1 or edited >= original:
        decision = "clean"
    return {
        "clean_peak": original,
        "effect_peak": edited,
        "brightness_step": peak,
        "outside": round(outside, 2),
        "decision": decision,
    }


def read_plate(path, spec, *, tiled=False):
    with av.open(str(path)) as src:
        v = src.streams.video[0]
        if (v.cctx.width, v.cctx.height, v.average_rate) != (
            spec["width"],
            spec["height"],
            spec["fps"],
        ):
            raise ValueError("Match both source sizes and rates to the composition")
        if tiled:
            # Twenty simultaneous tiles should not each allocate a decoder thread pool.
            v.cctx.thread_count = 1
        for i, f in enumerate(src.decode(video=0)):
            if i == 0:
                first = f.pts
            if abs((f.pts - first) * f.time_base * spec["fps"] - i) > 0.1:
                raise ValueError("Use constant frame rate plates")
            if tiled and spec["width"] >= 1280:
                f = f.reformat(
                    width=(spec["width"] + 3) // 4,
                    height=(spec["height"] + 3) // 4,
                    format="rgb24",
                )
            yield f.to_ndarray(format="rgb24")


def overlay(plate, rgba, bars=0):
    base = Image.fromarray(plate)
    layer = Image.fromarray(rgba)
    if bars:
        layer = layer.resize((base.width, base.height - 2 * bars))
    base.paste(layer, (0, bars), layer.getchannel("A"))
    return np.asarray(base)


def mix(
    folder, a, b, out, cue, bars=0, protect=False, memories=None, chart=None, matte=None
):
    spec = json.loads((folder / "cue.json").read_text())
    name = spec["effect"]
    if (b is None and name not in LAYERS + plus.GRAPHICS) or (
        b is not None and name not in TRANSITIONS
    ):
        raise ValueError(
            "Use mix with two plates for transitions or overlay with one plate"
        )
    subject = None
    if name in kit.RECIPES:
        subject = kit.inputs(name, memories or [], matte)
    elif matte or len(memories or []) != (3 if name == "album" else 0):
        raise ValueError(
            "Use three memory plates for album. Subject mattes require a subject transition."
        )
    if protect and b is not None:
        raise ValueError("Protect people on overlays only")
    if chart is not None:
        if name != "route":
            raise ValueError("Only route supports a map image")
        with Image.open(chart) as image:
            chart = np.asarray(image.convert("RGB"))
    sources = [
        read_plate(path, spec, tiled=name == "mosaic") for path in (memories or [])
    ]
    mode = (
        "people"
        if protect or (subject and not matte)
        else name
        if name in plus.SHADERS
        else None
    )
    supplied = read_plate(matte, spec) if matte else None
    coverage = []
    validate(folder / "alpha.mov", spec)
    n = spec["frames"]
    start, end = window(n, cue, 10**8)
    cuts = kit.ranges(name, n, start) if name in ("burst", "landing") else []
    if bars < 0 or 2 * bars >= spec["height"]:
        raise ValueError("Invalid letterbox")
    if out.suffix.lower() != ".mov":
        raise ValueError("Use a new MOV path")
    va = read_plate(a, spec)
    pairs = zip(va, read_plate(b, spec)) if b is not None else ((f, None) for f in va)
    with (
        av.open(str(folder / "alpha.mov")) as masks,
        staging(out) as temp,
        plus.worker(mode, spec) as field,
        temp.open("xb") as handle,
        av.open(handle, "w", format="mov") as dest,
    ):
        v = dest.add_stream("prores_ks", rate=spec["fps"])
        v.cctx.width, v.cctx.height = spec["width"], spec["height"]
        v.cctx.pix_fmt = "yuv422p10le"
        v.cctx.options = {"profile": "2"}
        stream = masks.decode(video=0)
        if protect:
            from itertools import islice

            track = plus.protected_masks(
                field(pic.tobytes()) for pic in islice(read_plate(a, spec), start, end)
            )
        for i, (left, right) in enumerate(pairs):
            pictures = [next(source, None) for source in sources]
            if any(pic is None for pic in pictures):
                raise ValueError("Insufficient memory clip handles")
            custom = next(supplied, None) if supplied is not None else None
            if supplied is not None and custom is None:
                raise ValueError("Insufficient matte handles")
            if i < start:
                continue
            rgba = next(stream).to_ndarray(format="rgba")
            if name in kit.RECIPES:
                mask = None
                if subject and rgba[:, :, 3].max() > 1 and rgba[:, :, 3].min() < 254:
                    mask = (
                        custom[:, :, 0]
                        if custom is not None
                        else field((left if subject == "a" else right).tobytes())
                    )
                    coverage.append(kit.check_mask(mask))
                insert = next((label for label, lo, hi in cuts if lo <= i < hi), None)
                rgb = kit.compose(
                    name, left, right, rgba[:, :, 3], pictures, mask, insert
                )
            elif name in plus.SHADERS:
                rgb = plus.shader(name, left, right, rgba, field)
            elif pictures:
                rgb = plus.album(left, rgba, pictures, bars)
            elif right is None:
                base = (
                    plus.map_base(left, chart, i - start, n, bars)
                    if chart is not None
                    else left
                )
                rgb = overlay(base, rgba, bars)
            else:
                rgb = blend(name, left, right, rgba[:, :, 3])
            if protect:
                mask = next(track)
                coverage.append(float((mask > 127).mean()))
                if not 0.001 <= coverage[-1] <= 0.90:
                    raise ValueError(
                        "Unreliable person mask. Review the shot or keep it clean."
                    )
                rgb = plus.guard(left, rgb, mask)
            if bars and right is not None:
                rgb = rgb.copy()
                rgb[:bars] = left[:bars]
                rgb[-bars:] = left[-bars:]
            f = av.VideoFrame.from_ndarray(rgb, format="rgb24")
            f.pts = i - start
            f.time_base = Fraction(1, spec["fps"])
            dest.mux(v.encode(f))
            if i + 1 == end:
                break
        else:
            raise ValueError("Insufficient source handles")
        dest.mux(v.encode())
    report = {"effect": name, "start": start, "end": end, "cue": cue, "silent": True}
    if cuts:
        report["cuts"] = cuts
    if coverage:
        report["person_fraction"] = [round(min(coverage), 4), round(max(coverage), 4)]
    return report


def main():
    parser = argparse.ArgumentParser(prog="./cinegabai fx")
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("list")
    study = commands.add_parser("study")
    study.add_argument("video", type=Path)
    study.add_argument("--at", type=float, required=True)
    study.add_argument(
        "--region",
        nargs=4,
        type=int,
        metavar=("X", "Y", "W", "H"),
        help="Study an inset using displayed pixel coordinates",
    )
    study.add_argument("--span", type=float, default=1)
    select = commands.add_parser("select")
    variants = TRANSITIONS + LAYERS + plus.GRAPHICS
    select.add_argument("candidates", nargs="+", choices=variants)
    select.add_argument("--history", type=Path)
    select.add_argument("--recent", nargs="*", choices=variants + ["clean"], default=[])
    select.add_argument(
        "--home", type=Path, default=Path.home() / "Movies" / "TravelAgent"
    )
    d = commands.add_parser("build")
    d.add_argument("effect", choices=variants)
    d.add_argument("root", type=Path)
    d.add_argument("--study", type=Path)
    d.add_argument("--point", dest="points", type=float, nargs=2, action="append")
    for key, value in {"width": 1280, "height": 720, "fps": 30, "frames": None}.items():
        d.add_argument("--" + key, type=int, default=value)
    d.add_argument("--render", action="store_true")
    m = commands.add_parser("mix")
    for key in ("folder", "a", "b", "out"):
        m.add_argument(key, type=Path)
    m.add_argument(
        "--matte",
        type=Path,
        help="Aligned white-on-black person mask instead of local Vision",
    )
    m.add_argument(
        "--memories", type=Path, nargs="+", help="Ordered, aligned insert clips"
    )
    layer = commands.add_parser("overlay")
    for key in ("folder", "a", "out"):
        layer.add_argument(key, type=Path)
    layer.set_defaults(b=None)
    layer.add_argument("--map", dest="chart", type=Path)
    layer.add_argument("--protect", action="store_true")
    layer.add_argument("--memories", type=Path, nargs=3)
    for tool in (m, layer):
        tool.add_argument("--bars", type=int, default=0)
        tool.add_argument("--music", type=Path)
        tool.add_argument("--radius", type=int, default=4)
    q = commands.add_parser("check")
    q.add_argument("clean", type=Path)
    q.add_argument("treated", type=Path)
    q.add_argument("--frames", type=int, default=21)
    for tool in (q, m, layer):
        tool.add_argument("--cue", type=int, required=True)
    args = vars(parser.parse_args())
    cmd = args.pop("cmd")
    if cmd == "list":
        return {"transitions": TRANSITIONS, "overlays": LAYERS + plus.GRAPHICS}
    if cmd == "study":
        return plus.study(**args)
    if cmd == "select":
        record = args.pop("history")
        if record:
            args["recent"] = plus.history(record, variants + ["clean"]) + args["recent"]
        return plus.select(**args)
    if cmd == "build":
        if args["study"]:
            args["study"] = json.loads(args["study"].read_text())
        return build(**args)
    from typography import audio_cues, inspect_clip

    if cmd in ("mix", "overlay"):
        music = args.pop("music")
        radius = args.pop("radius")
        if music:
            _, rate, first = inspect_clip(music)
            if rate != json.loads((args["folder"] / "cue.json").read_text())["fps"]:
                raise ValueError("Match music video rate")
            cue = args["cue"]
            hits = [x for x in audio_cues(music, rate, first) if abs(x - cue) <= radius]
            if not hits:
                raise ValueError("No nearby attack. Supply an explicit cue.")
            args["cue"] = min(hits, key=lambda x: abs(x - cue))
        return mix(**args)
    a, rate, _ = inspect_clip(args.pop("clean"))
    b, rate2, _ = inspect_clip(args.pop("treated"))
    if rate != rate2:
        raise ValueError("Mismatched rates")
    return critique(a, b, **args)


if __name__ == "__main__":
    print(json.dumps(main(), separators=(",", ":")))

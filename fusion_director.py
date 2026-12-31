"""Build editable Resolve Fusion settings for aligned PNG sequences."""

import argparse
import json
from pathlib import Path

from fx_memory import MOSAIC_WAVE, RECIPES, duration, inputs, ranges


class Graph:
    def __init__(self, width, height, n, start):
        self.size = dict(Width=width, Height=height)
        self.n, self.start = n, start
        self.nodes = []

    def loader(self, name, path):
        filename = json.dumps(str(path), ensure_ascii=False)
        self.nodes.append(
            f'{name} = Loader {{ Clips = {{ Clip {{ ID = "Clip1", Filename = {filename}, '
            f'FormatID = "PNGFormat", StartFrame = 0, Length = {self.n}, '
            f"LengthSetManually = true, TrimIn = 0, TrimOut = {self.n - 1}, "
            f"GlobalStart = {self.start}, GlobalEnd = {self.start + self.n - 1}, Loop = 0 }} }}, "
            f"ViewInfo = OperatorInfo {{ Pos = {{ {len(self.nodes) * 125}, -150 }} }} }}"
        )
        return name

    def node(self, name, kind, **params):
        body = []
        for key, v in params.items():
            if v is None:
                continue
            if isinstance(v, dict):
                # Curves are specified in the common 30 fps reference timebase.
                last = v.pop("last")
                points = {
                    self.start + round(k * (self.n - 1) / last): a for k, a in v.items()
                }
                curve = name + key
                keys = ", ".join(
                    f"[{k}] = {{ {a}, Flags = {{ Linear = true }} }}"
                    for k, a in sorted(points.items())
                )
                self.nodes.append(
                    f"{curve} = BezierSpline {{ KeyFrames = {{ {keys} }} }}"
                )
                data = f'SourceOp = "{curve}", Source = "Value"'
            elif isinstance(v, tuple):
                data = f"Value = {{ {v[0]}, {v[1]} }}"
            elif isinstance(v, str):
                port = {"EffectMask": "Mask", "Center": "Value"}.get(key, "Output")
                data = f'SourceOp = "{v}", Source = "{port}"'
            else:
                data = f"Value = {v}"
            body.append(f"{key} = Input {{ {data} }}")
        i = len(self.nodes)
        self.nodes.append(
            f"{name} = {kind} {{ Inputs = {{ {', '.join(body)} }}, "
            f"ViewInfo = OperatorInfo {{ Pos = {{ {i // 3 * 140}, {i % 3 * 85} }} }} }}"
        )
        return name

    def merge(self, name, bg, fg, blend=1, mask=None, **params):
        return self.node(
            name,
            "Merge",
            Background=bg,
            Foreground=fg,
            Blend=blend,
            EffectMask=mask,
            **params,
        )

    def color(self, name, r, g, b, a=1):
        return self.node(
            name,
            "Background",
            **self.size,
            UseFrameFormatSettings=0,
            TopLeftRed=r / 255,
            TopLeftGreen=g / 255,
            TopLeftBlue=b / 255,
            TopLeftAlpha=a,
        )


def build(name, plates, matte=None, width=1920, height=1080, fps=30, start=0):
    """Return a pasteable graph. Connect TravelResult to a fresh MediaOut."""
    if len(plates) < 2 or min(width, height) < 1 or not 24 <= fps <= 60:
        raise ValueError("Supply A and B, positive dimensions and 24–60 fps")
    side = inputs(name, plates[2:], matte)
    if side and not matte:
        raise ValueError(f"Provide an aligned alpha sequence for {side.upper()}")
    n = duration(name, fps)
    g = Graph(width, height, n, start)
    last = RECIPES[name][0] - 1

    def curve(*pairs):
        return dict(zip(pairs[::2], pairs[1::2], strict=True), last=last)

    a = g.loader("Outgoing", plates[0])
    b = g.loader("Incoming", plates[1])
    memories = [g.loader(f"Memory{i}", path) for i, path in enumerate(plates[2:], 1)]
    if side:
        mask = g.node(
            "Subject",
            "BitmapMask",
            Image=g.loader("AlphaPlate", matte),
            SoftEdge=0.002,
            MaskWidth=width,
            MaskHeight=height,
        )

    def rect(label, w, h, center=(0.5, 0.5)):
        return g.node(
            label,
            "RectangleMask",
            Width=w,
            Height=h,
            Center=center,
            MaskWidth=width,
            MaskHeight=height,
        )

    bg, mix = a, 1
    if name in ("mosaic", "triptych"):
        wall = name == "mosaic"
        cols, rows = (4, 5) if wall else (3, 1)
        pics = memories if wall else [memories[0], b, memories[1]]
        for i, pic in enumerate(pics):
            row, col = divmod(i, cols)
            center = ((col + 0.5) / cols, 1 - (row + 0.5) / rows)
            t = MOSAIC_WAVE[i] * 4 if wall else col * 6
            cell = rect(f"Cell{i}", 1 / cols, 1 / rows, center)
            bg = g.merge(
                f"Panel{i}",
                bg,
                pic,
                curve(t, 0, t + 2, 1),
                cell,
                Center=center,
                Size=max(1 / cols, 1 / rows),
            )
        if wall:
            clear = g.color("Clear", 0, 0, 0, 0)
            person = g.merge("Portrait", clear, a, mask=mask)
            for label, pic, y in [("Lift", person, 0.5), ("Arrival", b, -0.5)]:
                path = g.node(
                    label + "Path", "XYPath", X=0.5, Y=curve(46, y, 53, y + 1)
                )
                bg = g.merge(label, bg, pic, Center=path)
            mix = curve(52, 0, 53, 1)
        else:
            bg = g.merge(
                "OpenCentre",
                bg,
                b,
                curve(52, 0, 53, 1),
                mask=rect("Reveal", curve(53, 1 / 3, 62, 1), 1),
            )
            mix = curve(61, 0, 62, 1)
    elif name in ("carry", "prelap"):
        fore, back = (a, b) if side == "a" else (b, a)
        mid = g.merge("Overlap", back, fore, mask=mask)
        bg = g.merge("Enter", a, mid, curve(2, 0, 4, 1))
        mix = curve(9, 0, 12, 1)
    elif name == "silhouette":
        bg = g.merge(
            "Print", a, g.color("Ivory", 255, 236, 197), curve(2, 0, 6, 1), mask
        )
        mix = curve(5, 0, 8, 1)
    elif name == "smear":
        mid = g.merge("Cross", a, b, curve(4, 0, 7, 1))
        blur = g.node(
            "Sweep",
            "DirectionalBlur",
            Input=mid,
            Angle=0,
            Length=curve(1, 0, 5, 0.14, 6, 0.14, 10, 0),
        )
        bg = g.merge(
            "Flash",
            blur,
            g.color("Amber", 255, 171, 83),
            curve(2, 0, 5, 0.33, 6, 0.33, 9, 0),
        )
        mix = curve(10, 0, 11, 1)
    elif name == "inset":
        frame = rect(
            "Border", curve(1, 0, 4, 0.486, 16, 0.726), curve(1, 0, 4, 0.49, 16, 0.73)
        )
        bg = g.merge("Mount", a, g.color("Paper", 255, 255, 240), mask=frame)
        bg = g.merge(
            "Photo",
            bg,
            memories[0],
            curve(1, 0, 2, 1),
            Size=curve(1, 0.001, 4, 0.48, 16, 0.72),
        )
        bg = g.merge(
            "Window", bg, b, mask=rect("Open", curve(10, 0, 16, 1), curve(10, 0, 16, 1))
        )
        mix = curve(16, 0, 17, 1)
    else:
        # Preserve exact frame boundaries even at fractional frame rates.
        beats = ranges(name, n, 0)[1:]

        def switch(frame):
            return curve((frame - 1) * last / (n - 1), 0, frame * last / (n - 1), 1)

        for i, (_, begin, _) in enumerate(beats[:-1]):
            bg = g.merge(f"Cut{i}", bg, memories[i], switch(begin))
        if name == "burst":
            # Even edge thickness in pixels, with a center crop inside the frame.
            pad = 0.042 * min(width, height)
            zoom = 1 - 2 * pad / max(width, height)

            def opening(extent):
                return curve(0, 1, 6, extent, 46, extent, 51, 1)

            framed = g.merge(
                "Frame",
                g.color("Red", 173, 43, 29),
                bg,
                mask=rect(
                    "Gate", opening(1 - 2 * pad / width), opening(1 - 2 * pad / height)
                ),
                Size=opening(zoom),
            )
            bg = g.merge("First", a, framed, switch(1))
        mix = switch(beats[-1][1])
    g.merge("TravelResult", bg, b, mix)
    return "{ Tools = ordered() {\n" + ",\n".join(g.nodes) + "\n} }\n"


def sequence(folder, n, size, alpha=False):
    from PIL import Image

    folder = Path(folder).resolve()
    for i in range(n):
        with Image.open(folder / f"p{i:04}.png") as im:
            if (
                im.format != "PNG"
                or im.size != size
                or (alpha and "A" not in im.getbands())
            ):
                raise ValueError(
                    f"Check dimensions, PNG format and matte alpha in {im.filename}"
                )
            im.verify()
    return folder / "p0000.png"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("effect", choices=RECIPES)
    cli.add_argument("output", type=Path)
    cli.add_argument("plates", nargs="+", help="folders for A, B, then memory plates")
    cli.add_argument("--matte")
    cli.add_argument("--size", type=int, nargs=2, default=[1920, 1080])
    cli.add_argument("--fps", type=float, default=30)
    cli.add_argument("--start", type=int, default=0)
    args = cli.parse_args()
    n = duration(args.effect, args.fps)
    size = tuple(args.size)
    paths = [sequence(p, n, size) for p in args.plates]
    alpha = sequence(args.matte, n, size, True) if args.matte else None
    graph = build(args.effect, paths, alpha, *size, args.fps, args.start)
    with args.output.open("x", encoding="utf8") as f:
        f.write(graph)
    print(f"{n} frames from {args.start} · connect TravelResult to MediaOut")

"""Render a single cleared SDR shot locally, preserving the input and any previous preview."""

from contextlib import ExitStack
import json
import math
from pathlib import Path
import tempfile

import av
import numpy as np
from PIL import Image

import tropical_v3
import tropical_depth as depth

ENGINES = {"tropical-v3": tropical_v3}


def pictures(path, matte=False):
    if not path.is_file():
        raise ValueError("Expected a local file")
    if path.suffix.lower() == ".png":
        with Image.open(path) as im:
            if im.format != "PNG" or im.is_animated or im.mode not in ("L", "RGB"):
                raise ValueError("Use an opaque 8-bit RGB or grayscale PNG")
            if "transparency" in im.info:
                raise ValueError("Use an opaque PNG")
            rgb = np.asarray(im.convert("RGB"))
            if matte and np.ptp(rgb, axis=2).max() > 3:
                raise ValueError("Use a grayscale matte")
            yield None, rgb[:, :, 0] if matte else rgb
        return
    with (
        path.open("rb") as source,
        av.open(source, options={"protocol_whitelist": "pipe"}) as media,
    ):
        if not media.streams.video:
            raise ValueError("Missing video")
        s = media.streams.video[0]
        rate = s.average_rate
        if not rate or rate <= 0:
            raise ValueError("Unknown frame rate")
        start = None
        for i, f in enumerate(media.decode(s)):
            if f.pts is None:
                raise ValueError("Missing frame time")
            if start is None:
                start = f.pts
            if abs((f.pts - start) * s.time_base - i / rate) > s.time_base / 2:
                raise ValueError("Use a constant frame rate plate")
            if not matte and (
                f.color_trc not in (1, 2)
                or f.color_primaries not in (1, 2)
                or f.colorspace not in (1, 2)
            ):
                raise ValueError(
                    "Convert HDR, log or incompatible color to Rec.709 first"
                )
            rgb = f.reformat(format="rgb24", src_colorspace="ITU709").to_ndarray()
            if f.rotation:
                rgb = np.ascontiguousarray(np.rot90(rgb, f.rotation // 90))
            if matte:
                if np.ptp(rgb, axis=2).max() > 3:
                    raise ValueError("Use a grayscale matte")
                rgb = rgb[:, :, 0]
            yield rate, rgb


def automatic_masks(args, folder):
    import sys
    import shutil
    import vision_matte

    if not args.mix or args.no_isolation:
        return 'disabled'
    if sys.platform != 'darwin' or not shutil.which('swift'):
        return 'unavailable'
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    try:
        from tropical_isolation import assess, tropical_route
    finally:
        sys.path.pop(0)
    masks = folder/'masks'
    try:
        meta = vision_matte.generate(args.source, masks, depth.SCENES[args.finish_scene][3])
    except (RuntimeError, BrokenPipeError, FileNotFoundError):
        return 'unavailable'
    def samples():
        for i in range(meta['frames']):
            with Image.open(masks/f'm_{i:04d}.png') as image:
                yield np.array(image.getchannel('A').resize((48, 27)))
    subject = assess(samples())
    if tropical_route(subject, vision=True) == 'Apple Vision':
        args.alpha = folder/'result'/'masks'
        masks.rename(args.alpha)
    return subject


def aligned(args):
    masks = pictures(args.matte, True) if args.matte else None
    dims = None
    for index, (rate, rgb) in enumerate(pictures(args.source)):
        h, w = rgb.shape[:2]
        if min(h, w) < 2 or h % 2 or w % 2 or (dims and dims != (h, w)):
            raise ValueError("Use constant even picture dimensions")
        dims = (h, w)
        mask = None
        if args.alpha:
            with Image.open(args.alpha/f'm_{index:04d}.png') as image:
                mask = np.array(image.getchannel('A'))
            if mask.shape != dims:
                raise ValueError('Vision mask size changed')
        if masks is not None:
            item = next(masks, None)
            if item is None or item[0] != rate or item[1].shape != dims:
                raise ValueError("Match matte size, frame rate and count to the shot")
            mask = item[1]
        yield rate, rgb, mask
    if not dims or (masks is not None and next(masks, None) is not None):
        raise ValueError("Empty source or excess matte frames")


def plate(rgb, stage, engine):
    if stage == "balanced":
        # Bound working memory independently of video duration and frame height.
        mapped = np.empty_like(rgb)
        for i in range(0, len(rgb), 64):
            part = rgb[i : i + 64]
            mapped[i : i + 64] = np.rint(255 * engine.palette(part.astype("f") / 255))
        rgb = mapped
    h, w = rgb.shape[:2]
    frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
    a = frame.reformat(format="yuv420p", dst_colorspace="ITU709").to_ndarray()
    return a[:h], a[h:].reshape(2, h // 2, w // 2)


def exposure(args, engine):
    # Smooth shot-local subject levels only. No tracking guesses or previous-clip history.
    rows = []
    for rate, rgb, mask in aligned(args):
        luma, _ = plate(rgb, args.input_stage, engine)
        vals = luma[mask >= 128]
        rows.append(
            [
                np.percentile(vals, 67) - 16 if vals.size else np.nan,
                np.median(luma[::4, ::4]) - 16,
            ]
        )
    light = np.asarray(rows)
    valid = np.flatnonzero(np.isfinite(light[:, 0]))
    if not valid.size:
        raise ValueError("Subject matte needs visible coverage above half strength")
    light[:, 0] = np.interp(np.arange(len(rows)), valid, light[valid, 0])
    radius = round(float(rate or 30) * 0.4)
    window = np.hanning(2 * radius + 1)
    for col in light.T:
        col[:] = np.convolve(
            np.pad(col, radius, mode="edge"), window / window.sum(), "valid"
        )
    return light


def candidate(rgb, mask, levels, engine, recipe, args):
    if not args.mix:
        return rgb
    y, uv = plate(rgb, args.input_stage, engine)
    h, w = y.shape
    alpha = mask
    if args.finish_scene:
        mask = None
    if mask is not None:
        mask = mask.reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3), dtype="f") / 255
    result, colors = engine.trim(y, uv, recipe, args.scene, mask, levels)
    a = np.vstack((result, colors.reshape(-1, w)))
    f = av.VideoFrame.from_ndarray(a, format="yuv420p")
    graded = f.reformat(format="rgb24", src_colorspace="ITU709").to_ndarray()
    if args.finish_scene:
        family, environment, subject, _ = depth.SCENES[args.finish_scene]
        refined = np.empty_like(graded)
        for row in range(0, h, 64):
            block = slice(row, row+64)
            color = depth.warm(graded[block].astype('f')/255, args.finish_scene)
            if alpha is not None:
                weight = alpha[block, :, None].astype('f')/255
                color = (1-weight)*color**(1/environment) + weight*color**(1/subject)
            refined[block] = np.rint(255*depth.finish(color, family))
        graded = refined
    if args.mix == 1:
        return graded
    return np.rint((1 - args.mix) * rgb.astype("f") + args.mix * graded).astype("uint8")


def encoder(stack, path, rate, shape):
    out = stack.enter_context(
        av.open(str(path), "w", options={"movflags": "+faststart"})
    )
    stream = out.add_stream("libx264", rate=rate)
    codec = stream.cctx
    codec.height, codec.width = shape[:2]
    codec.pix_fmt = "yuv420p"
    codec.colorspace = codec.color_trc = codec.color_primaries = codec.color_range = 1
    codec.thread_count = 4
    codec.options = {"preset": "veryfast", "crf": "15"}
    return out, stream


def preview(args, folder, engine, recipe):
    if not math.isfinite(args.mix) or not 0 <= args.mix <= 1:
        raise ValueError("Mix must be between zero and one")
    assessment = 'external' if args.matte else 'off'
    if args.finish_scene and not args.matte:
        assessment = automatic_masks(args, folder.parent)
    levels = exposure(args, engine) if args.matte and not args.finish_scene else None
    covered = False
    streams = {}
    with ExitStack() as stack:
        for i, (rate, rgb, mask) in enumerate(aligned(args)):
            if mask is not None and np.any(mask >= 128):
                covered = True
            graded = candidate(
                rgb,
                mask,
                levels[i] if levels is not None else None,
                engine,
                recipe,
                args,
            )
            for name, data in [
                ("graded", graded),
                ("comparison", np.hstack((rgb, graded))),
            ]:
                if rate is None:
                    Image.fromarray(data).save(folder / (name + ".png"))
                    continue
                if name not in streams:
                    streams[name] = encoder(
                        stack, folder / (name + ".mp4"), rate, data.shape
                    )
                out, s = streams[name]
                f = av.VideoFrame.from_ndarray(data, format="rgb24").reformat(
                    format="yuv420p", dst_colorspace="ITU709"
                )
                f.pts = i
                out.mux(s.encode(f))
        if args.matte and not covered:
            raise ValueError("Subject matte needs visible coverage above half strength")
        for out, s in streams.values():
            out.mux(s.encode())
    return dict(
        frames=i + 1,
        rate=str(rate) if rate else None,
        mix=args.mix,
        stage=args.input_stage,
        subject="external matte" if args.matte else ("Apple Vision" if args.alpha else "off"),
        assessment=assessment, review_required=assessment in ('simple', 'complex', 'unavailable'),
        comparison="input left, candidate right",
        audio=False,
    )


def run(args, info):
    engine = ENGINES[info["engine"]]
    recipe = info["recipe"]
    requested = args.scene
    args.alpha = None
    args.finish_scene = None
    if info.get('finish') == 'depth' and not args.previous:
        args.finish_scene = depth.LIGHT.get(requested, requested)
        args.scene = depth.BASE.get(requested, requested)
    if args.finish_scene and args.finish_scene not in depth.SCENES:
        raise ValueError("Choose a Tropical scene from " + ", ".join([*depth.LIGHT, *depth.SCENES]))
    if args.scene not in recipe["scenes"]:
        raise ValueError("Choose a scene from " + ", ".join(recipe["scenes"]))
    dest = args.new_folder.absolute()
    if dest.exists() or dest.is_symlink():
        raise ValueError("Use a new output folder")
    # Publish only complete exports. A failed decode leaves existing work alone.
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir()
        if args.mode == "build":
            engine.build(folder, recipe, args.scene)
            details = dict(nodes=["01-base.cube", "02-trim.dctl"], subject="off")
            if args.finish_scene:
                depth.export(folder, args.finish_scene)
                details['nodes'].extend(['03-warm.cube','04-depth.dctl'])
        else:
            details = preview(args, folder, engine, recipe)
        report = dict(
            key=args.key,
            version=info["version"],
            scene=requested,
            finish="depth" if args.finish_scene else "previous",
            setting=args.finish_scene,
            space=recipe["space"],
            files=sorted(p.name for p in folder.iterdir()),
            **details,
        )
        (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        folder.rename(dest)
    return dict(report, folder=str(dest))

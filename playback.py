"""Fail closed on mistimed CFR deliveries. Compare against an aligned approved edit."""
import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from av_critic import check_time, RATE


def reference_frames(container, fps, start):
    """Seek intra-frame controls directly. Always validate the actual decoded clock."""
    stream = container.streams.video[0]
    if stream.average_rate != fps:
        raise ValueError('Wrong reference frame rate')
    index = 0
    if start and stream.codec_context.name == 'prores' and stream.start_time == 0:
        container.seek(int(Fraction(start, 1) / fps / stream.time_base), stream=stream)
        index = start
    for frame in container.decode(stream):
        check_time(frame.time, index, fps)
        if index >= start:
            yield frame
        index += 1


def effect_reference(path, reference, fps, start, reference_start, count, *, tolerance=0):
    """Compare a transferred effect to an independent aligned RGB control."""
    if (any(type(x) is not int for x in (count, start, reference_start))
            or Path(path).samefile(reference) or count < 1 or min(start, reference_start) < 0
            or not np.isfinite(tolerance) or tolerance < 0):
        raise ValueError('Need a distinct effect control and valid range')
    maximum = 0.
    with av.open(str(path)) as a, av.open(str(reference)) as b:
        left = reference_frames(a, fps, start)
        right = reference_frames(b, fps, reference_start)
        for i in range(count):
            x, y = next(left, None), next(right, None)
            if x is None or y is None or (x.width, x.height) != (y.width, y.height):
                raise ValueError('Missing or misaligned effect frames')
            u, v = (frame.to_ndarray(format='rgb24') for frame in (x,y))
            if not np.array_equal(u,v):
                delta = float(np.abs(u.astype(np.int16)-v).mean())
                if delta > tolerance:
                    raise ValueError(f'Effect differs at frame {start+i} by {delta:.4f}')
                maximum = max(maximum, delta)
    return dict(frames=count, max_mean_error=maximum)


def video(container, fps, start=0, *, color=False):
    for i, frame in enumerate(reference_frames(container, fps, start), start):
        if frame.duration and abs(frame.duration * frame.time_base * fps - 1) > .1:
            raise ValueError(f"Unexpected video frame duration at {i}")
        gray = frame.reformat(width=96, height=54, format="gray").to_ndarray()
        if color:
            rgb = frame.reformat(width=96, height=54, format="rgb24").to_ndarray().astype("f")
            yield gray, rgb - rgb.mean(axis=2, keepdims=True)
        else:
            yield gray


def audio(container, skip, count, *, excerpt=False):
    """Yield bounded one-second windows on the decoded sample clock."""
    stream = container.streams.audio[0]
    if stream.cctx.sample_rate != RATE or stream.cctx.channels != 2:
        raise ValueError("Expected 48 kHz stereo")
    convert = av.AudioResampler(format="fltp", layout="stereo", rate=RATE)
    fifo = av.AudioFifo()
    cursor = 0
    for frame in container.decode(stream):
        check_time(frame.time, cursor, RATE)
        if not count:
            raise ValueError("Extra decoded audio after expected end")
        cursor += frame.samples
        for block in convert.resample(frame):
            fifo.write(block)
        if skip:
            discard = min(skip, fifo.samples)
            fifo.read(discard)
            skip -= discard
        while count and fifo.samples >= min(count, RATE):
            n = min(count, RATE)
            yield fifo.read(n).to_ndarray()
            count -= n
        if not count and excerpt:
            return
    if count:
        raise ValueError("Incomplete audio decode")
    # Only the final compressed packet can extend past the presentation end.
    if fifo.samples >= max(1, stream.cctx.frame_size):
        raise ValueError("Unexpected trailing audio samples")


def verify(path, fps, frames, reference, start=0, picture_only=False, tracked=False, target=None, *, sdr=False):
    fps = Fraction(fps)
    if not 1 <= fps <= 120 or frames < 1 or start < 0:
        raise ValueError("Invalid playback range")
    path, reference = Path(path).resolve(), Path(reference).resolve()
    stamps = [p.stat() for p in (path, reference)]
    seconds = frames / fps
    samples = round(seconds * RATE)
    result = dict(file=str(path), fps=str(fps), frames=frames, seconds=float(seconds),
                  reference=str(reference), start=start)
    with av.open(str(path)) as out, av.open(str(reference)) as ref:
        for c in (out, ref):
            if len(c.streams.video) != 1 or len(c.streams.audio) != int(not picture_only):
                raise ValueError("Unexpected video or audio stream count")
        v = out.streams.video[0]
        from production import TAGS, validate_targets
        audio_stream = None if picture_only else out.streams.audio[0].cctx
        actual = dict(width=v.cctx.width, height=v.cctx.height, codec=v.cctx.name,
                      aspect=str(Fraction(v.cctx.width, v.cctx.height) * (v.sample_aspect_ratio or 1)),
                      fps=str(Fraction(v.average_rate)) if v.average_rate else None, frames=frames,
                      layout=audio_stream.layout.name if audio_stream else 'silent',
                      sample_rate=audio_stream.sample_rate if audio_stream else 0,
                      **{k: int(getattr(v.cctx, k)) for k in TAGS})
        result['actual'] = actual
        if sdr:
            from grade_acceptance import check_tags
            check_tags([actual[k] for k in TAGS])
        if target is not None:
            validate_targets([target])
            result['role'] = target['role']
            for field, value in actual.items():
                wanted = target[field]
                if field in ('aspect', 'fps'):
                    wanted = str(Fraction(wanted))
                if wanted != value:
                    raise ValueError(f"{target['role']} {field} expected {wanted}, measured {value}")
        if v.duration is None or abs(v.duration * v.time_base - seconds) * fps > .1:
            raise ValueError("Wrong video playback duration")
        fields = ("colorspace", "color_trc", "color_primaries", "color_range")
        if any(getattr(v.codec_context,k) != getattr(ref.streams.video[0].codec_context,k) for k in fields):
            raise ValueError("Color metadata differs from reference")
        expected = video(ref, fps, start, color=True)
        peak = 0.0
        count = 0
        for i, (image, chroma) in enumerate(video(out, fps, color=True)):
            other = next(expected, None)
            if other is None or np.abs(image.astype(float) - other[0]).mean() > 10:
                raise ValueError(f"Picture differs from reference at frame {i}")
            error = np.abs(chroma - other[1])
            peak = max(peak, float(error.mean()))
            if error.mean() > 4 or (error.max(axis=2) > 24).mean() > .03:
                raise ValueError(f"Chroma differs from reference at frame {i}")
            count += 1
        result["peak_mean_chroma_error"] = peak
        if count != frames:
            raise ValueError("Wrong decoded video frame count")
    if not picture_only:
        with av.open(str(path)) as out, av.open(str(reference)) as ref:
            a = out.streams.audio[0]
            if a.duration is None or abs(a.duration * a.time_base * RATE - samples) > 1:
                raise ValueError("Wrong audio playback duration")
            baseline = audio(ref, round(start * RATE / fps), samples, excerpt=True)
            scores = []
            for i, block in enumerate(audio(out, 0, samples)):
                original = next(baseline)
                for x, y in zip(block, original):
                    if not np.isfinite(x).all() or not np.isfinite(y).all():
                        raise ValueError("Invalid audio")
                    energy = np.sqrt(np.mean(x*x) * np.mean(y*y))
                    if max(np.mean(x*x), np.mean(y*y)) < 1e-8:
                        continue
                    score = float(np.mean(x*y) / energy) if energy else 0.
                    if score < .9:
                        raise ValueError(f"Audio differs at zero lag in second {i}")
                    scores.append(score)
            if not scores:
                raise ValueError("No audible reference for sync verification")
            result.update(samples=samples, minimum_similarity=min(scores))
    manifest = Path(str(path) + ".tracking.json")
    if tracked or manifest.exists():
        from tracking_qc import verify_tracking
        if not manifest.is_file():
            raise ValueError(f"Missing {manifest.name}")
        result["tracking"] = verify_tracking(path, fps, frames, manifest)
    with path.open("rb") as f:
        result["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
    for p, old in zip((path, reference), stamps):
        now = p.stat()
        if any(getattr(old, key) != getattr(now, key)
               for key in ("st_dev", "st_ino", "st_size", "st_mtime_ns")):
            raise ValueError("File changed during playback verification")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("fps")
    parser.add_argument("frames", type=int)
    parser.add_argument("reference")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--tracked", action="store_true")
    parser.add_argument("--sdr", action="store_true", help="Require limited BT.709 tags")
    parser.add_argument("--picture-only", action="store_true")
    try:
        print(json.dumps(verify(**vars(parser.parse_args()))))
    except (ValueError, OSError) as error:
        parser.error(str(error))

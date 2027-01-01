"""Fail closed on mistimed CFR deliveries. Compare against an aligned approved edit."""
import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from av_critic import check_time, RATE


def video(container, fps):
    stream = container.streams.video[0]
    if stream.average_rate != fps:
        raise ValueError(f"Expected video {fps} fps, got {stream.average_rate}")
    for i, frame in enumerate(container.decode(stream)):
        check_time(frame.time, i, fps)
        if frame.duration and abs(frame.duration * frame.time_base * fps - 1) > .1:
            raise ValueError(f"Unexpected video frame duration at {i}")
        yield frame.reformat(width=96, height=54, format="gray").to_ndarray()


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


def verify(path, fps, frames, reference, start=0, picture_only=False):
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
        if v.duration is None or abs(v.duration * v.time_base - seconds) * fps > .1:
            raise ValueError("Wrong video playback duration")
        expected = video(ref, fps)
        for _ in range(start):
            if next(expected, None) is None:
                raise ValueError("Reference too short")
        count = 0
        for i, image in enumerate(video(out, fps)):
            other = next(expected, None)
            if other is None or np.abs(image.astype(float) - other).mean() > 10:
                raise ValueError(f"Picture differs from reference at frame {i}")
            count += 1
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
    parser.add_argument("--picture-only", action="store_true")
    try:
        print(json.dumps(verify(**vars(parser.parse_args()))))
    except (ValueError, OSError) as error:
        parser.error(str(error))

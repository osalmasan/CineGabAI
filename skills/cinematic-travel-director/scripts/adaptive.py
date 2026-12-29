"""Bounded local evidence for playback triage. Frame indices start at zero."""
import heapq
from pathlib import Path

import av
import numpy as np

MAX_SAMPLES = 12
MAX_PEAKS = 24


def _preview(frame):
    scale = min(1, 640 / max(frame.width, frame.height))
    image = frame.to_image(width=max(1, round(frame.width * scale)),
                           height=max(1, round(frame.height * scale)))
    return image.rotate(frame.rotation, expand=True) if frame.rotation else image


def _peak(frame):
    """Peak across channels, normalized for integer and float PCM."""
    pcm = frame.to_ndarray()
    levels = pcm.astype(np.float32)
    if pcm.dtype == np.uint8:
        levels -= 128
    if pcm.dtype.kind in "iu":
        levels /= 2 ** (8 * pcm.dtype.itemsize - 1)
    return float(np.abs(levels).max())


def analyze(path: Path, dest: Path) -> dict:
    """Decode sequentially. Keep boundary frames and a bounded heap of changes."""
    try:
        return _decode(path, dest)
    except av.error.FFmpegError as error:
        raise ValueError(f'Cannot decode {path.name}: {error}') from error


def _decode(path, dest):
    if any(dest.iterdir()):
        raise FileExistsError("Sample directory must be empty")
    warnings = set()
    events, peaks = [], []
    previous = first = last = None
    count = candidates = peak_count = 0
    last_change = -1
    previous_delta = previous_local = 0
    with av.open(str(path.resolve(strict=True)), options={"protocol_whitelist": "file"}) as media:
        if not media.streams.video:
            raise ValueError("No video stream")
        video = media.streams.video[0]
        tracks = list(media.streams.audio)
        if len(media.streams.video) > 1:
            warnings.add("Only first video stream scanned")
        fps = float(video.average_rate or video.guessed_rate or 0)
        if not fps:
            raise ValueError("Missing video cadence")
        origin = None
        audio_levels = {}
        for packet in media.demux(video, *tracks):
            for frame in packet.decode():
                if isinstance(frame, av.AudioFrame):
                    level = _peak(frame)
                    prior = audio_levels.get(packet.stream.index, 0)
                    audio_levels[packet.stream.index] = level
                    if frame.time is None:
                        warnings.add("Missing audio timestamps")
                    elif level >= 0.15 and level > 2 * prior:
                        peak_count += 1
                        heapq.heappush(peaks, (level, frame.time))
                        if len(peaks) > MAX_PEAKS:
                            heapq.heappop(peaks)
                    continue

                if origin is None:
                    origin = frame.time or 0
                if frame.time is None:
                    warnings.add("Estimated video timestamps")
                    seconds = count / fps
                else:
                    seconds = frame.time - origin
                if last and abs(seconds - last[0]["seconds"] - 1 / fps) > 0.002:
                    warnings.add("Uneven video cadence, verify conform")
                # Local block changes preserve small gestures lost in global averages.
                rgb = frame.to_ndarray(width=128, height=72, format="rgb24").astype(np.int16)
                luma = rgb.mean(axis=2)
                local = delta = 0.
                if previous is not None:
                    diff = np.abs(rgb - previous).mean(axis=2)
                    delta = float(diff.mean())
                    local = float(diff.reshape(18, 4, 32, 4).mean(axis=(1, 3)).max())
                previous = rgb
                info = dict(frame=count, seconds=round(seconds, 6),
                            change=round(delta, 2), local_change=round(local, 2),
                            brightness=round(float(luma.mean()), 1),
                            detail=round(float(np.abs(np.diff(luma)).mean()), 2))
                if count == 0:
                    first = info, _preview(frame)
                elif delta >= 25 or ((local >= 22 or delta >= 2) and
                                     (seconds - last_change >= 1 or delta > 2 * previous_delta
                                      or local > 2 * previous_local)):
                    info["reason"] = "possible cut" if delta >= 25 else "change"
                    candidates += 1
                    last_change = seconds
                    score = local + 2 * delta
                    if len(events) < MAX_SAMPLES - 2 or score > events[0][0]:
                        heapq.heappush(events, (score, count, info, _preview(frame)))
                        if len(events) > MAX_SAMPLES - 2:
                            heapq.heappop(events)
                previous_delta, previous_local = delta, local
                last = info, frame
                count += 1

        if not count:
            raise ValueError("No video frames decoded")
        if video.frames and video.frames != count:
            warnings.add("Decoded frame count differs from metadata")
        last_info, final = last
        tail = float(final.duration * final.time_base) if final.duration else 1 / fps
        duration = round(last_info["seconds"] + tail, 6)
        if len(audio_levels) < len(tracks):
            warnings.add("Incomplete audio scan")
        if candidates > len(events):
            warnings.add("Visual sample overflow, review skipped changes")
        if peak_count > len(peaks):
            warnings.add("Audio peak overflow, review full track")
        selected = {0: first, count - 1: (last_info, _preview(final))}
        for _, index, info, image in events:
            selected[index] = info, image

    samples = []
    for index in sorted(selected):
        info, image = selected[index]
        info["file"] = f"{index:08d}.jpg"
        with (dest / info["file"]).open("xb") as output:
            image.save(output, "JPEG", quality=90)
        samples.append(info)
    return dict(duration=duration, fps=fps, frames=count, audio_tracks=len(tracks),
                samples=samples, audio_peaks=sorted(round(t - origin, 6) for _, t in peaks),
                warnings=sorted(warnings),
                limitations="Heuristic samples can miss gestures and sound. Verify timing, color and action in playback.")

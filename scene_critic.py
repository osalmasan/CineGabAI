"""Picture-only review of decoded cuts. Inputs contain no planner scores."""

from pathlib import Path

import numpy as np

import reference as ref

WEIGHT = {
    "repeated view": 19,
    "lighting bounce": 20,
    "brightness jump": 7,
    "motion break": 7,
    "unstable hold": 10,
    "clipped view": 12,
    "stray cut": 20,
    "possible obstruction": 22,
    "detail loss": 18,
}


def visibility(frames):
    """Look for a sustained collapse of local edges relative to this shot."""
    gray = frames.astype("f")
    edge = abs(np.diff(gray, axis=1))[:, :, :-1] + abs(np.diff(gray, axis=2))[:, :-1, :]
    _, h, w = edge.shape
    center = edge[:, h // 4 : 3 * h // 4, w // 4 : 3 * w // 4].mean((1, 2))
    field = edge.mean((1, 2))
    count = min(5, max(2, len(gray) // 6))

    def sustained(mask):
        return (
            len(mask) >= count
            and np.convolve(mask, np.ones(count), "valid").max() >= count
        )

    def lost(series):
        ref = np.percentile(series, 75)
        return (ref > 5) & (series < 0.32 * ref)

    if sustained(lost(field)):
        return ["detail loss"]
    # A slip can shorten a blockage or move it inside the shot. Check every
    # frame against the same shot, including low-texture surrounds.
    middle = gray[:, h // 4 : 3 * h // 4, w // 4 : 3 * w // 4]
    contrast = middle.std((1, 2))
    blank = contrast.min() < min(2, 0.15 * np.median(contrast))
    if blank or sustained(lost(center) & (field > 5)):
        return ["possible obstruction"]
    return []


def inspect(gray, lengths):
    if sum(lengths) != len(gray) or min(lengths) < 2:
        raise ValueError("Unverified scene length")
    parts = np.split(gray.astype("f"), np.cumsum(lengths)[:-1])
    issues = []
    means = []
    for i, part in enumerate(parts):
        issues.extend((i, label) for label in visibility(part))
        means.append(float(part.mean()))
        delta = abs(np.diff(part, axis=0)).mean((1, 2))
        if np.median(delta) > 19:
            issues.append((i, "unstable hold"))
        if delta.max() > max(38, np.median(delta) * 6):
            issues.append((i, "stray cut"))
        if ((part < 5) | (part > 250)).mean() > 0.42:
            issues.append((i, "clipped view"))
        if not i:
            continue
        prev = parts[i - 1]
        if abs(prev[-4:].mean(0) - part[:4].mean(0)).mean() < 10:
            issues.append((i, "repeated view"))
        if abs(means[-2] - means[-1]) > 68:
            issues.append((i, "brightness jump"))
        if i >= 2:
            a, b, c = means[-3:]
            if min(abs(b - a), abs(b - c)) > 42 and (b - a) * (b - c) > 0:
                issues.append((i - 1, "lighting bounce"))
        speeds = [abs(np.diff(x, axis=0)).mean() for x in (prev[-6:], part[:6])]
        if max(speeds) > 14 and min(speeds) < 2:
            issues.append((i, "motion break"))
    return issues


def decode(path):
    with Path(path).open("rb") as f, ref.video(f) as c:
        if c.streams.audio:
            raise ValueError("Expected a silent preview")
        frames = []
        for i, frame in enumerate(c.decode(video=0)):
            if frame.pts is None or abs(frame.time - i / 30) > 0.001:
                raise ValueError("Unexpected preview timing")
            frames.append(
                frame.reformat(width=96, height=54, format="gray").to_ndarray()
            )
    return np.stack(frames)


def review(path, lengths):
    return inspect(decode(path), lengths)

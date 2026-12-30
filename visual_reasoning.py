"""Local visual context. Relative distances describe this pool only."""

import json
import subprocess
import sys
import tempfile
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image

import story_first


def distances(images):
    if sys.platform != "darwin" or not images:
        return None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i, image in enumerate(images):
                path = Path(tmp) / f"{i}.jpg"
                Image.fromarray(image).save(path, quality=92)
                paths.append(path)
            proc = subprocess.run(
                ["swift", Path(__file__).with_name("visual_context.swift"), *paths],
                capture_output=True,
                check=True,
                timeout=90,
            )
            matrix = np.asarray(json.loads(proc.stdout), dtype=float)
            if (
                matrix.shape == (len(images), len(images))
                and np.isfinite(matrix).all()
                and np.all(matrix >= 0)
            ):
                return matrix
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        pass
    return None


def attach(rows, samples):
    matrix = distances([frames[j] for frames in samples for j in (0, 2, 4)])
    if matrix is None:
        return
    n = len(rows)
    # Median across all nine time combinations limits one-frame coincidences.
    m = matrix.reshape(n, 3, n, 3)
    connect(rows, np.median(m, axis=(1, 3)))
    for i, row in enumerate(rows):
        row["visual_change"] = float(m[i, 0, i, 2])


def connect(rows, matrix):
    # Use a single median per pair of source files, not repeated moments.
    groups = {}
    for i, r in enumerate(rows):
        groups.setdefault(r["id"], []).append(i)
    sets = list(groups.values())
    values = [
        np.median(matrix[np.ix_(a, b)]) for j, a in enumerate(sets) for b in sets[:j]
    ]
    if len(values) < 3:
        return
    low, mid, high = np.percentile(values, [25, 50, 75])
    if mid <= 0 or high - low < 0.01 * mid:
        return
    for i, row in enumerate(rows):
        row["context"] = {
            r["index"]: float(
                np.clip((mid - matrix[i, j]) / max(high - low, 0.08 * mid), -1.5, 1.5)
            )
            for j, r in enumerate(rows)
        }


def affinity(a, b):
    return a.get("context", {}).get(b["index"], 0.0)


def evaluate(seq):
    if len(seq) < 3 or not all("context" in r for r in seq):
        return 0, {"status": "unavailable", "gaps": []}
    links = []
    score = 0.0
    gaps = []
    for a, b in pairwise(seq):
        similarity = affinity(a, b)
        evidence, strength = story_first.link(a, b)
        shared = story_first.subjects(a) & story_first.subjects(b)
        if strength >= 7 and not shared:
            label = evidence
            score += 8
        elif similarity > 0.25 and shared:
            label = "shared " + min(shared)
            score += 6 if a["groups"] != b["groups"] else 1
        elif similarity < -0.45 and strength < 2:
            label = "unexplained change"
            gaps.append(b["name"])
            score -= 6
        elif similarity > 0.25:
            label = "visual echo"
            score += 3
        else:
            label = evidence or "contrast"
        links.append(label)
    for a, b, c in zip(seq, seq[1:], seq[2:]):
        # An insert between two related pictures needs its own visible connection.
        if (
            affinity(a, c) > 0.25
            and max(affinity(a, b), affinity(b, c)) < -0.3
            and max(story_first.link(a, b)[1], story_first.link(b, c)[1]) < 4
            and not b.get("cue")
        ):
            score -= 9
            if b["name"] not in gaps:
                gaps.append(b["name"])
    first, last = seq[0], seq[-1]
    if first["groups"] != last["groups"] and affinity(first, last) > 0.25:
        score += 5
    if seq[-1]["name"] in gaps:
        score -= 4
    if last.get("cue") == "unfinished gesture":
        score -= 8
    # A change within a shot is a reveal candidate only if it settles.
    changes = [s.get("visual_change", 0) for s in seq]
    reveal = None
    if (
        changes[-1] > max(0.01, 1.3 * float(np.median(changes)))
        and last.get("settle", 0) > 2
    ):
        reveal = last["name"]
        score += 4
    return score * 3 / len(seq), {
        "status": "vision",
        "links": links,
        "gaps": gaps,
        "possible_reveal": reveal,
    }

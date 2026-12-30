"""Supplement rectangle detection with sparse, overlapping full-frame tile changes."""

import numpy as np


def layered_grids(frames, times, events):
    n, h, w = frames.shape[:3]
    # Measure each tile independently so overlapping fades can have different peaks.
    energy = np.zeros((n, 9))
    for i in range(1, n):
        delta = abs(frames[i].astype("f") - frames[i - 1])
        energy[i] = delta.reshape(3, h // 3, 3, w // 3, 3).mean((1, 3, 4)).ravel()
    blocked = {
        i for e in events if e["kind"] == "grid" for i in range(e["start"], e["end"])
    }
    groups = []
    arrivals = {}
    last = 0
    for i, row in enumerate(energy):
        floor = max(9, 3 * np.median(row))
        active = np.flatnonzero(row >= floor)
        if (
            i in blocked
            or (row > 12).sum() >= 6
            or times[i] - times[last] > 0.22
            or (arrivals and times[i] - times[min(arrivals.values())] > 1.5)
        ):
            if arrivals:
                groups.append(arrivals)
            arrivals = {}
        if i in blocked or not 1 <= len(active) <= 3:
            continue
        for cell in active:
            arrivals.setdefault(int(cell), i)
        last = i
    if arrivals:
        groups.append(arrivals)
    for group in groups:
        stamps = set(group.values())
        if len(group) < 5 or len(stamps) < 3:
            continue
        if len({k % 3 for k in group}) != 3 or len({k // 3 for k in group}) != 3:
            continue
        start = min(stamps)
        end = max(stamps) + 1
        # Reject passing motion and panels that return to their starting picture.
        change = abs(frames[min(n - 1, end + 1)].astype("f") - frames[start - 1])
        support = (
            (change.mean(2) > 12).reshape(3, h // 3, 3, w // 3).mean((1, 3)).ravel()
        )
        if any(support[k] < 0.48 for k in group):
            continue
        cells = [group[k] - start if k in group else None for k in range(9)]
        if len(group) == 9:
            timing = np.array(cells).reshape(3, 3)
            if any(np.ptp(timing, axis=axis).max() <= 1 for axis in (0, 1)):
                continue  # coherent wipe, not separately timed cells
        e = {
            "kind": "partial-grid",
            "start": start,
            "end": end,
            "box": [0, 0, w, h],
            "cells": cells,
        }
        if len(group) == 9:
            e.update(
                kind="grid",
                delays=[
                    round(float(times[start + j] - times[start]), 5) for j in cells
                ],
            )
        yield e

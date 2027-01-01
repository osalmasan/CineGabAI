"""Editorial SDR color handoff and source-relative continuity measurements."""


def protect(base, styled):
    """Taper a creative look near neutrals and warm skin-like hues in normalized RGB."""
    import numpy as np

    y = base @ np.array([0.2126, 0.7152, 0.0722])
    u = (base[..., 2] - y) / 1.8556
    v = (base[..., 0] - y) / 1.5748
    angle = np.degrees(np.arctan2(v, u))
    chroma = np.hypot(u, v)
    warm = np.clip((42 - abs(angle - 119)) / 18, 0, 1) * np.clip(
        (0.26 - chroma) / 0.08, 0, 1
    )
    weight = 0.18 + 0.82 * np.clip((chroma - 0.014) / 0.055, 0, 1) * (1 - warm)
    return np.clip(base + (styled - base) * weight[..., None], 0, 1)


def encoding(path):
    import av

    with av.open(str(path)) as c:
        if len(c.streams.video) != 1:
            raise ValueError("Expected one SDR picture")
        stream = c.streams.video[0]
        codec = stream.codec_context
        if any(
            getattr(codec, k) != 1
            for k in ("colorspace", "color_range", "color_primaries", "color_trc")
        ):
            raise ValueError(
                "Review range, primaries, transfer and matrix. Expected limited BT.709"
            )
        return str(stream.average_rate)


def reviewed(state, reports):
    if not state.get("sequence") or [r["sha256"] for r in reports] != [
        state["sequence"]["sha256"]
    ]:
        raise ValueError("Scan exactly the approved graded proof for this edit")


def transform(rgb, zoom, pan):
    import numpy as np
    from PIL import Image

    h, w = rgb.shape[:2]
    a = 1 / zoom
    return np.asarray(
        Image.fromarray(rgb).transform(
            (w, h),
            Image.Transform.AFFINE,
            (a, 0, w * ((1 - a) / 2 - pan * a), 0, a, h * (1 - a) / 2),
            Image.Resampling.BICUBIC,
        )
    )


def frame_metrics(a, b):
    delta = b.astype("f") - a
    return (float(b[::4, ::4].mean((0, 1)) @ [0.2126, 0.7152, 0.0722]),
            float(delta.mean(2).std()), delta.mean((0, 1)).tolist())


def compare(pairs, rows, *, intent=None, plan=None, metrics=None):
    """Both inputs display RGB8. Intent offsets are approved RGB differences in code values."""
    import numpy as np

    pairs = iter(pairs)
    intent = intent or {}
    keys = {}
    unsupported = set()
    for e in (plan or {}).get("joins", []):
        if e["selected"] == "cut":
            continue
        if e["keys"]:
            keys.update({t: (z, x) for t, z, x in e["keys"]})
        else:
            unsupported.update(range(e["start"], e["end"]))
    occluded = []
    cuts = []
    levels = []
    faults = []
    gaps = []
    measured = {}
    t = 0
    compared = 0

    def flag(row, stage, kind, start, end):
        faults.append(
            dict(
                clip=row["id"],
                anchor=row["anchor"],
                stage=stage,
                kind=kind,
                start=start,
                end=end,
            )
        )

    lighting = {}
    for index, row in enumerate(rows):
        initial_occluded = len(occluded)
        first = t
        samples = []
        skin = []
        missing = []
        info = intent.get(row["id"], {})
        if "lighting_bias" in info:
            if info["lighting_bias"] not in ("magenta", "green") or not str(info.get("reason") or "").strip():
                raise ValueError("Describe the intended green or magenta lighting")
            lighting[str(index)] = info["lighting_bias"]
        offset = np.asarray(info.get("offset", [0, 0, 0]), float)
        if (
            offset.shape != (3,)
            or not np.isfinite(offset).all()
            or (offset.any() and not str(info.get("reason", "")).strip())
        ):
            raise ValueError("Describe the approved RGB offset")
        for i in range(row["frames"]):
            pair = next(pairs, None)
            if pair is None:
                raise ValueError("Incomplete color proof")
            a, b = pair
            if (
                a.shape != b.shape
                or a.ndim != 3
                or a.shape[-1] != 3
                or a.dtype != np.uint8
                or b.dtype != np.uint8
            ):
                raise ValueError("Need aligned RGB8 frames")
            if t in keys:
                a = transform(a, *keys[t])
            level, deviation, rgb = (metrics(row["id"], i, a, b) if metrics else frame_metrics(a, b))
            levels.append(level)
            if t in unsupported or deviation > 12:
                if gaps and gaps[-1][1] == t:
                    gaps[-1][1] += 1
                else:
                    gaps.append([t, t + 1])
                flag(row, "post", "alignment", t, t + 1)
            else:
                compared += 1
                samples.append((t, np.asarray(rgb) - offset))
                if row["skin"]:
                    box = info.get("skin", {}).get(str(i))
                    reason = info.get("occluded", {}).get(str(i))
                    if box is None and isinstance(reason, str) and reason.strip():
                        occluded.append(t)
                    elif box is None or info.get("validated") is not True:
                        missing.append(t)
                    else:
                        x, y, r, h = box
                        if not (0 <= x < r <= a.shape[1] and 0 <= y < h <= a.shape[0]):
                            raise ValueError("Invalid skin patch")
                        src, dst = [v[y:h, x:r].mean((0, 1)) for v in (a, b)]
                        if np.ptp(src) < 10 or src.mean() < 20 or src.max() > 248:
                            missing.append(t)
                        elif (
                            np.ptp(dst - src) > 8
                            or abs((dst - src - offset).mean()) > 9
                        ):
                            skin.append(t)
            t += 1
        if len(occluded) - initial_occluded == row["frames"]:
            flag(row, "skin", "no visible sample", first, t)
        if first:
            change = float(
                np.median(levels[first : min(t, first + 5)])
                - np.median(levels[max(0, first - 5) : first])
            )
            cuts.append(
                dict(frame=first, delta=round(change, 2), review=abs(change) > 32)
            )
        for indices, kind in [(missing, "unverified skin"), (skin, "protected skin")]:
            for k in indices:
                flag(row, "skin", kind, k, k + 1)
        if samples:
            values = np.array([v for _, v in samples])
            center = np.median(values, axis=0)
            measured[row["id"]] = dict(rgb=center.tolist(), start=first, end=t)
            for j, (k, v) in enumerate(samples):
                if j >= 3 and k - samples[j - 3][0] == 3:
                    delta = np.median(values[j - 3 : j + 1], axis=0) - center
                    if abs(delta.mean()) > 5 or np.ptp(delta) > 9:
                        flag(row, "post", "within-shot change", k - 3, k + 1)
    if next(pairs, None) is not None:
        raise ValueError("Extra color frames")
    for r in rows:
        m = measured.get(r["id"])
        anchor = measured.get(r["anchor"])
        if not m or not anchor:
            continue
        diff = np.subtract(m["rgb"], anchor["rgb"])
        if np.ptp(diff) > 8:
            flag(r, "balance", "balance relative to anchor", m["start"], m["end"])
        if abs(diff.mean()) > 5:
            flag(r, "exposure", "exposure relative to anchor", m["start"], m["end"])
    merged = []
    for issue in sorted(faults, key=lambda e: (e["clip"], e["kind"], e["start"])):
        if (
            merged
            and all(merged[-1][k] == issue[k] for k in ("clip", "kind"))
            and merged[-1]["end"] >= issue["start"]
        ):
            merged[-1]["end"] = max(merged[-1]["end"], issue["end"])
        else:
            merged.append(issue)
    affected = {e["anchor"] for e in merged}
    recheck = [r["id"] for r in rows if r["anchor"] in affected]
    return dict(
        passed=not merged,
        frames=t,
        compared=compared,
        gaps=gaps,
        occluded=occluded,
        issues=merged,
        measurements=measured,
        cuts=cuts,
        recheck=recheck,
        lighting_bias=lighting,
    )


def audit(reference, proof, rows, *, fps, look, intent=None, plan=None, aligned=False, metrics=None):
    """Compare display renders at 320x180 with verified frame cadence."""
    from fractions import Fraction
    from itertools import zip_longest

    import av

    from color_pipeline import file_hash
    from playback import reference_frames

    if not isinstance(look, str) or not look.strip():
        raise ValueError("Name the look revision")
    rate = Fraction(str(fps))
    files = [reference, proof]
    before = [file_hash(f) for f in files]
    if not all(before) or any(Fraction(encoding(f)) != rate for f in files):
        raise ValueError("Invalid color proof clock")

    def frames(c):
        for f in reference_frames(c, rate, 0):
            yield f.reformat(width=320, height=180, format="rgb24").to_ndarray()

    def pairs(a, b):
        for x, y in zip_longest(frames(a), frames(b)):
            if x is None or y is None:
                raise ValueError("Mismatched reference length")
            yield x, y

    with av.open(str(reference)) as a, av.open(str(proof)) as b:
        result = compare(
            pairs(a, b), rows, intent=intent, plan=None if aligned else plan, metrics=metrics
        )
    if before != [file_hash(f) for f in files]:
        raise ValueError("Changed color reference or proof")
    return dict(
        result, look=look, source_hash=before[0], proof_hash=before[1], aligned=aligned
    )

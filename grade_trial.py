"""Create a separate limited BT.709 trial from an aligned source and measured proof."""

import argparse
import json
import subprocess
from bisect import bisect_right
from pathlib import Path

import av
import numpy as np

import av_critic
import color_consistency
import critic_evidence
from grade_acceptance import boundaries, compare_marks, compare_skin, correct
from production import digest, read


def schedule(evidence):
    n = evidence["frames"]
    if evidence["boundary_source"] != "locked" or evidence["compared"] != n:
        raise ValueError("Require locked cuts and complete alignment")
    ends = [*evidence["boundaries"], n]
    intervals = set()
    for event in evidence["changes"] + evidence["candidates"]:
        start, kind = event["start"], event["kind"]
        if kind in ("balance_drift", "reduced_chroma", "color_loss", "exposure_step"):
            end = (
                ends[bisect_right(ends, start)]
                if kind == "exposure_step"
                else event["end"]
            )
            intervals.add((start, end, kind))
    # Require repeated localized detections in the same shot. Unconfirmed regions
    # and perceptual bias prompts are never correction instructions.
    for lo, hi in zip([0, *ends], ends):
        hits = {
            r["frame"]
            for r in evidence["cheeks"]
            if lo <= r["frame"] < hi and r["kind"] == "local_chroma_loss"
        }
        if len(hits) >= 2:
            intervals.add((min(hits), max(hits) + 1, "local_chroma_loss"))
    return sorted(intervals)


def smooth(samples, intervals, cuts):
    """Filter measured residuals independently on each side of an abrupt edge."""
    shifts = np.zeros_like(samples, dtype=float)
    luma = np.array([0.2126, 0.7152, 0.0722])
    steps = sorted(start for start, _, kind in intervals if kind == "exposure_step")
    baseline_by_shot = {}
    for start, end, kind in sorted(intervals):
        if kind not in ("exposure_step", "balance_drift"):
            continue
        if not 0 <= start < end <= len(samples) or any(start < c < end for c in cuts):
            raise ValueError("Correction crosses an edit")
        if kind == "exposure_step":
            shot = max([0] + [c for c in cuts if c <= start])
            lo = max(shot, start - 8)
            if lo == start:
                raise ValueError("Missing exposure baseline")
            end = min([end] + [t for t in steps if start < t < end])
            baseline = baseline_by_shot.setdefault(
                shot, np.median(samples[lo:start] @ luma)
            )
            values = (baseline - samples[start:end] @ luma)[:, None]
        else:
            segment = samples[start:end]
            values = segment.mean(1, keepdims=True) - segment
        # Edge replication keeps ramp endpoints and never leaks across cuts.
        padded = np.pad(values, ((2, 2), (0, 0)), mode="edge")
        filtered = np.median(
            np.lib.stride_tricks.sliding_window_view(padded, 5, axis=0), axis=-1
        )
        shifts[start:end] += filtered
    return np.clip(shifts, -24, 24)


def offsets(source, proof, intervals, cuts):
    with av.open(str(source)) as a, av.open(str(proof)) as b:

        def mean(frame):
            return (
                frame.reformat(width=160, height=96, format="rgb24")
                .to_ndarray()
                .mean((0, 1))
            )

        samples = [
            mean(r) - mean(l)
            for l, r in zip(a.decode(video=0), b.decode(video=0), strict=True)
        ]
    return smooth(np.array(samples), intervals, cuts)


def render(source, proof, out, scan, intervals, ffmpeg, cuts):
    shifts = (
        offsets(source, proof, intervals, cuts)
        if any(k in ("exposure_step", "balance_drift") for _, _, k in intervals)
        else np.zeros((scan["frames"], 3))
    )
    with av.open(str(source)) as a, av.open(str(proof)) as b:
        v = b.streams.video[0].cctx
        if (v.width, v.height) != (
            a.streams.video[0].cctx.width,
            a.streams.video[0].cctx.height,
        ):
            raise ValueError("Trial needs matching raster")
        cmd = [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{v.width}x{v.height}",
            "-r",
            scan["fps"],
            "-i",
            "-",
            "-i",
            str(proof.resolve()),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:a",
            "copy",
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
            "-c:v",
            "libx264",
            "-crf",
            "11",
            "-preset",
            "veryfast",
            "-bsf:v",
            "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            "-movflags",
            "+write_colr",
            str(out.resolve()),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for i, (left, right) in enumerate(
                zip(a.decode(video=0), b.decode(video=0), strict=True)
            ):
                rgb = right.to_ndarray(format="rgb24")
                for start, end, kind in intervals:
                    if start <= i < end and kind not in (
                        "balance_drift",
                        "exposure_step",
                    ):
                        rgb = correct(left.to_ndarray(format="rgb24"), rgb, kind)
                if shifts[i].any():
                    rgb = np.clip(
                        rgb.astype(np.float32) + shifts[i].astype(np.float32), 0, 255
                    )
                proc.stdin.write(np.rint(rgb).astype("uint8").tobytes())
            proc.stdin.close()
            if proc.wait():
                raise ValueError("Trial encode failed")


def trial(source, proof, out, lock, metrics, ffmpeg="ffmpeg"):
    if out.exists() or out.suffix.lower() != ".mov":
        raise ValueError("Use a new MOV path")
    scan = av_critic.inspect(proof)
    cuts = boundaries(scan, lock)
    for path in (source, proof):
        color_consistency.encoding(path)
    before = metrics["source_color"]
    if (
        before["sha256"] != digest(source)
        or before["boundaries"] != cuts
        or before["frames"] != scan["frames"]
        or before["proof_hash"] != scan["sha256"]
    ):
        raise ValueError("Stale grading evidence")
    intervals = schedule(before)
    if not intervals:
        raise ValueError("No supported confirmed events")
    render(source, proof, out, scan, intervals, ffmpeg, cuts)
    color_consistency.encoding(out)
    result = av_critic.inspect(out)
    if result["fps"] != scan["fps"] or result["frames"] != scan["frames"]:
        raise ValueError("Trial timing changed")
    updated = dict(lock, proof_hash=result["sha256"])
    after = critic_evidence.compare_source(
        result, source, metrics["faces"], lock=updated
    )
    if digest(proof) != scan["sha256"] or after["sha256"] != before["sha256"]:
        raise ValueError("Inputs changed during trial")
    clear = (
        after["compared"] == result["frames"]
        and not after["changes"]
        and not after["candidates"]
        and not after["unverified_regions"]
        and not any(r["kind"] != "measured" for r in after["cheeks"])
    )
    return {
        "actions": intervals,
        "recheck": after,
        "status": "review" if clear else "hold",
        "limits": "Reused face geometry. Independently inspect skin, color and playback.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    match = sub.add_parser("match")
    for name in ("anchor", "sample", "marks"):
        match.add_argument(name, type=Path)
    skin = sub.add_parser("skin")
    for name in ("source", "proof", "marks"):
        skin.add_argument(name, type=Path)
    attempt = sub.add_parser("trial")
    for name in ("source", "proof", "output", "lock", "metrics"):
        attempt.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.command == "skin":
        report = compare_skin(args.source, args.proof, read(args.marks))
    elif args.command == "match":
        report = compare_marks([args.anchor, args.sample], read(args.marks))
    else:
        from sound_layer import setup

        setup()
        report = trial(
            args.source, args.proof, args.output, read(args.lock), read(args.metrics)
        )
    print(json.dumps(report, indent=2))

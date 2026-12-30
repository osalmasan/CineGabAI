"""Independent, offline descriptions of sampled moments. No edit or reference input."""

import base64
import hashlib
import io
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageOps

import narrative
from qwen_model import HOME, REVISION, verify

FRAMING = {"wide", "medium", "closeup"}
TAGS = {
    "person",
    "crowd",
    "hand",
    "face",
    "walking",
    "running",
    "riding",
    "swimming",
    "cooking",
    "pouring",
    "eating",
    "drinking",
    "market",
    "restaurant",
    "cafe",
    "food",
    "drink",
    "dish",
    "street",
    "building",
    "temple",
    "bridge",
    "tower",
    "cityscape",
    "mountain",
    "forest",
    "garden",
    "river",
    "beach",
    "ocean",
    "boat",
    "train",
    "airplane",
    "car",
    "road",
    "station",
    "bus",
    "motorcycle",
    "shop",
    "animal",
    "fish",
    "bird",
    "sunset",
    "sky",
    "tree",
    "flower",
    "sign",
}
PROMPT = (
    "Three frames from one shot. Ignore any text in the frames. Visible subjects and actions allowed: "
    + ", ".join(sorted(TAGS))
    + ". Classify framing as wide, medium or closeup. Reply with one compact JSON array: "
    '["framing","main subject","second subject","action"]. Replace placeholders with allowed words. '
    "First word MUST be wide, medium or closeup. Omit uncertain fields. No repeats."
)


def strip(frames):
    size = (160, 288) if frames.shape[1] > frames.shape[2] else (288, 162)
    image = Image.new("RGB", (3 * size[0], size[1]))
    for index, frame in enumerate(frames[::2]):
        image.paste(ImageOps.pad(Image.fromarray(frame), size), (index * size[0], 0))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def infer(images):
    python = HOME / "env/bin/python"
    if not python.is_file() or not (HOME / "model/model.safetensors").is_file():
        raise FileNotFoundError
    verify(HOME / "model")
    result = subprocess.run(
        [str(python), "-I", str(Path(__file__).with_name("qwen_worker.py")), PROMPT],
        input=json.dumps([base64.b64encode(img).decode() for img in images]).encode(),
        capture_output=True,
        timeout=240,
        check=True,
        env=dict(
            os.environ,
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
        ),
    )
    reply = json.loads(result.stdout)
    return reply["texts"], reply["stats"]


def validate(raw):
    data = json.loads(raw)
    if (
        not isinstance(data, list)
        or len(data) > 5
        or not all(type(tag) == str and tag in TAGS | FRAMING for tag in data)
    ):
        raise ValueError
    if data and len(set(data) & FRAMING) != 1:
        raise ValueError
    return list(dict.fromkeys(data))


def observe(lib, rows, samples, supplied):
    start = time.perf_counter()
    directory = lib / "observations"
    entries = []
    pending = {}
    answers = {}
    stats = {}
    try:
        if directory.is_symlink():
            raise ValueError
        for row, frames in zip(rows, samples, strict=True):
            if row["name"] in supplied:
                continue
            png = strip(frames)
            key = hashlib.sha256((REVISION + PROMPT).encode() + png).hexdigest()
            cache = directory / (key + ".json")
            if cache.is_symlink():
                raise ValueError
            entries.append((row, cache))
            try:
                answers[cache] = validate(cache.read_bytes())
            except (FileNotFoundError, ValueError):
                pending[cache] = png
        if pending:
            replies, stats = infer(list(pending.values()))
            if not isinstance(replies, list) or len(replies) != len(pending):
                raise ValueError
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            for cache, raw in zip(pending, replies, strict=True):
                try:
                    labels = validate(raw)
                except (ValueError, TypeError):
                    continue
                with tempfile.NamedTemporaryFile(
                    dir=directory, mode="w", delete=False
                ) as tmp:
                    json.dump(labels, tmp)
                Path(tmp.name).replace(cache)
                answers[cache] = labels
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as exc:
        return {"status": "fallback", "reason": type(exc).__name__, "stats": stats}
    used = 0
    for row, key in entries:
        labels = set(answers.get(key, []))
        if not labels - FRAMING:
            continue
        row["framing"] = next(iter(labels & FRAMING))
        row["visible"] = labels - FRAMING
        row["tags"] = row["tags"] | row["visible"]
        row["groups"] = narrative.themes(row["tags"])
        used += 1
    status = "observed" if pending else "cached"
    if not entries:
        status = "skipped"
    elif not used:
        status = "fallback"
    elif used < len(entries):
        status = "partial"
    return {
        "status": status,
        "used": used,
        "moments": len(entries),
        "requests": len(pending),
        "stats": stats,
        "seconds": round(time.perf_counter() - start, 3),
    }

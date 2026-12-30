"""Short, silent reference excerpts for authorized public videos."""

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import av

ERROR = (
    "No usable video-only sample. Use permitted playback or an authorized local copy."
)


def validate(path, local_time):
    if (
        not path.is_file()
        or path.is_symlink()
        or not 0 < path.stat().st_size <= 64 * 1024**2
    ):
        raise ValueError(ERROR)
    with av.open(str(path)) as clip:
        if len(clip.streams) != 1 or len(clip.streams.video) != 1:
            raise ValueError(ERROR)
        stream = clip.streams.video[0]
        short, long = sorted((stream.codec_context.width, stream.codec_context.height))
        if not stream.duration or not (0 < short < 720 and long < 1280):
            raise ValueError(ERROR)
        if not local_time < float(stream.duration * stream.time_base) <= 8.5:
            raise ValueError(ERROR)


def acquire(folder, source, start):
    bundled = Path.home() / ".local/share/cinegabai-scout/bin/yt-dlp"
    tool = str(bundled) if bundled.is_file() else shutil.which("yt-dlp")
    search = (
        os.environ.get("PATH", "")
        + os.pathsep
        + str(Path.home() / ".local/share/cinegabai-hf/node_modules/.bin")
    )
    ffmpeg = shutil.which("ffmpeg", path=search)
    if not tool or not ffmpeg:
        raise ValueError("Install yt-dlp and FFmpeg using docs/scout.md")
    cmd = [
        tool,
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-remote-components",
        "--no-playlist",
        "--playlist-items",
        "1",
        "--no-cache-dir",
        "--no-progress",
        "--socket-timeout",
        "12",
        "--retries",
        "1",
        "--fragment-retries",
        "1",
        "--match-filter",
        "!is_live & !was_live",
        "--ffmpeg-location",
        ffmpeg,
        "-f",
        "bv[acodec=none][height<720][width<1280][ext=mp4]/bv[acodec=none][width<720][height<1280][ext=mp4]",
        "--download-sections",
        f"*{start:.6f}-{start + 8:.6f}",
        "--force-keyframes-at-cuts",
        "--no-overwrites",
        "-o",
        "sample.%(ext)s",
    ]
    if shutil.which("node"):
        cmd += ["--js-runtimes", "node"]
    try:
        result = subprocess.run(
            [*cmd, "--", source],
            cwd=folder,
            timeout=100,
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        raise ValueError(ERROR) from None
    if result.returncode:
        raise ValueError(ERROR)


def capture(lib, source, cue):
    start = max(0.0, cue - 4)
    key = hashlib.sha256(f"sub720-v2:{source}:{start:.6f}".encode()).hexdigest()[:24]
    root = lib / "samples"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink():
        raise ValueError("Use a private samples folder")
    path = root / (key + ".mp4")
    cached = path.exists()
    if not cached:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            acquire(Path(tmp), source, start)
            output = Path(tmp) / "sample.mp4"
            validate(output, cue - start)
            os.link(output, path)
    validate(path, cue - start)
    return path, start, cached

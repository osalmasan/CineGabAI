"""Opt-in macOS tooling and isolated verification for CineGabAI."""

from dataclasses import dataclass
import os
from pathlib import Path
import platform
import sqlite3
from contextlib import closing
import shlex
import shutil
import subprocess
import tempfile

from orchestrator import assignment
from task_queue import Queue, OFFLINE_LIMIT
from travel_agent import ROOT, Run

PROFILES = ("essential", "full", "custom")
NEXT = {
    "codex": "Restart Codex, open this checkout and ask CineGabAI to plan a film. Use ./cinegabai doctor --client codex to check links.",
    "claude": "Restart Claude Desktop. Attach agent.md, the director skill and approved notes. Verify any optional server in the client.",
    "claude-code": "Open this checkout in Claude Code. Ask it to read agent.md and the director skill before planning.",
    "cursor": "Open this checkout in Cursor. Reference agent.md and the director skill. Review optional MCP settings after restart.",
    "vscode": "Open the folder in VS Code. Give your assistant agent.md and the director skill. See docs/setup.md for manual stdio setup.",
    "manual": "Share only approved notes and skills/cinematic-travel-director/SKILL.md. Request three possible openings.",
    "local": "Use ./cinegabai first to plan without an AI account. Leave the folder blank for sample shots.",
}
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


@dataclass(frozen=True)
class Machine:
    arch: str
    ram: float
    free: float

    @property
    def recommended(self):
        return self.arch == "arm64" and self.ram >= 16 and self.free >= 5

    def show(self):
        print(
            f"{self.arch} · {self.ram:.1f} GiB RAM · {self.free:.1f} GiB free on home volume"
        )
        print(
            "Suggested vision mode:",
            "optional Qwen3-VL 4B MLX"
            if self.recommended
            else "standard frame analysis without a model",
        )
        print(
            "MLX recommendation needs Apple silicon, 16 GiB RAM and 5 GiB free. Leave extra room for footage."
        )


def machine():
    try:
        memory = (
            int(
                subprocess.check_output(
                    ["/usr/sbin/sysctl", "-n", "hw.memsize"], timeout=5
                )
            )
            / 2**30
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        memory = 0
    return Machine(
        platform.machine(), memory, shutil.disk_usage(Path.home()).free / 2**30
    )


def paths():
    data = Path.home() / ".local/share"
    return dict(
        scout=data / "cinegabai-scout",
        hf=Path(os.environ.get("HF_HOME", data / "cinegabai-hf")),
        mlx=data / "cinegabai-mlx",
        browser=Path(os.environ.get("HYPERFRAMES_BROWSER_PATH", CHROME)),
    )


def executable(path):
    return path.is_file() and os.access(path, os.X_OK)


def run(cmd):
    subprocess.run(cmd, cwd=ROOT, check=True)


def packages(env, dependencies):
    py = env / "bin/python"
    if not executable(py):
        if env.exists():
            raise ValueError(
                f"Incomplete environment at {env}. Inspect before retrying."
            )
        env.parent.mkdir(parents=True, exist_ok=True)
        run(["uv", "venv", "--python", "3.12", str(env)])
    if not (env / "pyvenv.cfg").is_file():
        raise ValueError(f"Expected dedicated environment at {env}")
    run(["uv", "pip", "install", "--python", str(py), *dependencies])
    return py


def provision(profile, host, yes, prepare):
    if profile == "essential":
        return
    p = paths()

    offered = set()

    def brew(formula, cask=False):
        if formula in offered:
            return
        offered.add(formula)
        if not shutil.which("brew"):
            print(f"Homebrew unavailable. Install {formula} manually and rerun setup.")
            return
        cmd = ["brew", "install", *(["--cask"] if cask else []), formula]
        if yes(f"Run {shlex.join(cmd)}?"):
            run(cmd)

    def analysis():
        if not shutil.which("uv"):
            brew("uv")
        if shutil.which("uv") and yes(
            "Download analysis packages and tokenizer vocabulary with uv?"
        ):
            prepare()

    def video():
        if not all(shutil.which(k) for k in ("ffmpeg", "ffprobe")):
            brew("ffmpeg")

    def node():
        if not all(shutil.which(k) for k in ("node", "npm")):
            brew("node")

    def frames():
        if p["browser"] == CHROME and not executable(CHROME):
            brew("google-chrome", cask=True)
        if not executable(p["browser"]):
            print(
                "Chrome missing. Install manually or set HYPERFRAMES_BROWSER_PATH. See docs/hyperframes.md."
            )
        if not shutil.which("npm"):
            print("Install Node.js and npm before HyperFrames.")
            return
        if not executable(
            p["hf"] / "node_modules/.bin/hyperframes"
        ) and not shutil.which("hyperframes"):
            cmd = [
                "npm",
                "install",
                "--prefix",
                str(p["hf"]),
                "--ignore-scripts",
                "--no-audit",
                "--no-fund",
                "hyperframes@0.10.82",
            ]
            if yes(f"Run {shlex.join(cmd)}?"):
                run(cmd)

    def scout():
        if executable(p["scout"] / "bin/yt-dlp") or shutil.which("yt-dlp"):
            return
        if not shutil.which("uv"):
            brew("uv")
        if shutil.which("uv") and yes(
            f"Install yt-dlp[default] via uv into {p['scout']} for authorized samples?"
        ):
            packages(p["scout"], ["yt-dlp[default]"])

    def vision():
        if host.arch != "arm64" or host.free < 5:
            print(
                "Skipping MLX. Apple silicon and 5 GiB free required by this installer."
            )
            return
        if not host.recommended and profile == "full":
            print("Use Custom for MLX with less memory.")
            return
        if not shutil.which("uv"):
            brew("uv")
        if shutil.which("uv") and yes(
            f"Download MLX dependencies and Qwen3-VL 4B 4-bit into {p['mlx']} (allow 5 GiB)?"
        ):
            if shutil.disk_usage(Path.home()).free < 5 * 2**30:
                raise ValueError("Insufficient free space for MLX")
            py = packages(
                p["mlx"] / "env",
                ["mlx-vlm==0.8.6", "mlx==0.33.0", "transformers==5.27.1"],
            )
            run([str(py), str(ROOT / "qwen_model.py"), "--install"])

    groups = [
        ("Media analysis", analysis),
        ("FFmpeg and FFprobe", video),
        ("Node.js and npm", node),
        ("HyperFrames", frames),
        ("Reference sampling", scout),
        ("Local vision", vision),
    ]
    print(
        "Optional tools use network and disk space. Standard media analysis supports effects, sampling and vision workflows."
    )
    for name, action in groups:
        if profile == "custom" and not yes(f"Check and offer setup for {name}?"):
            continue
        try:
            action()
        except (ValueError, OSError, subprocess.SubprocessError) as err:
            print(f"{name} incomplete. {err}. Rerun ./install.sh to retry.")


def queue_health():
    db = Path.home() / ".local/state/cinegabai/queue.sqlite3"
    if not db.exists():
        print("Queue · new installation, no shared database yet")
        return
    try:
        with closing(
            sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=3)
        ) as conn:
            if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError(
                    "Shared queue integrity failed. Preserve the database for recovery."
                )
            conn.execute("SELECT id,state,resources FROM tasks LIMIT 0")
            paused = conn.execute(
                "SELECT value FROM policy WHERE key='pause'"
            ).fetchone()
            print(
                "Queue · shared queue healthy · Resolve",
                "paused" if paused and paused[0] else "authorization required",
            )
    except sqlite3.Error as error:
        raise ValueError(
            f"Shared queue unavailable. Preserve {db} and check access. {error}"
        ) from error


def diagnostics():
    queue_health()
    machine().show()
    p = paths()
    for label, path in [
        ("Chrome", p["browser"]),
        ("HyperFrames", p["hf"] / "node_modules/.bin/hyperframes"),
        ("yt-dlp", p["scout"] / "bin/yt-dlp"),
        ("MLX Python", p["mlx"] / "env/bin/python"),
    ]:
        print(
            label,
            path
            if executable(path)
            else shutil.which(label.lower()) or "optional · missing",
        )
    print(
        "Qwen checkpoint",
        "present · verify with doctor --verify-model"
        if (p["mlx"] / "model/model.safetensors").is_file()
        else "optional · absent",
    )
    audio = Path(
        os.environ.get(
            "CINEGABAI_AUDIO_HOME", Path.home() / ".local/share/cinegabai-audio/current"
        )
    )
    print(
        "Optional sound environment",
        "present"
        if executable(audio / ".venv/bin/python")
        else "absent · docs/library-sfx.md",
    )
    print("Use ./install.sh --profile custom for missing components.")


def smoke(sample):
    with tempfile.TemporaryDirectory(prefix="cinegabai-check-") as tmp:
        film = Run(Path(tmp), "sample")
        film.start(
            "15 seconds. Plan a title and sound for this journey. " + sample, "plan"
        )
        packet = film.next()
        if (
            packet["scope"] != "plan"
            or packet["phase"] != "brief"
            or not packet["skills"]
        ):
            raise ValueError("Sample journal failed")
        queue = Queue(Path(tmp) / "state")
        queue.pause(True)
        for label in ["title", "sound", "exposure", "pacing"]:
            queue.add("sample", "Review " + label, auto=True)
        workers = []
        for _ in range(OFFLINE_LIMIT):
            job = queue.claim("smoke", project="sample", auto=True)
            if not job:
                raise ValueError("Missing specialist slot")
            workers.append(assignment(job))
        if (
            queue.claim("overflow", project="sample", auto=True)
            or workers[0]["packet"]["skill"] != "resolve-colorist"
        ):
            raise ValueError("Queue capacity or priority failed")
        for worker in workers:
            if (
                worker["spawn"]["fork_turns"] != "none"
                or worker["packet"]["mode"] != "offline"
            ):
                raise ValueError("Unsafe handoff")
            queue.finish(worker["packet"]["id"], worker["token"], "Sample review")
        print(
            f"Smoke passed · sample journal and Queue · {len(workers)} isolated offline specialist packets"
        )
        print(
            "Native subagent spawning requires a supported active client and is unverified here."
        )

"""Repeatable, private offline diagnostics. Cache entries never approve a delivery."""

import hashlib
import time
from pathlib import Path

from color_pipeline import fingerprint
from production import digest, read, validate_targets
from travel_agent import save


class Diagnostics:
    def __init__(self, folder, fresh):
        self.folder = folder / "diagnostics"
        self.folder.mkdir(exist_ok=True)
        self.fresh = fresh
        self.jobs = []
        self.frames = {}
        self.dirty = {}
        self.reused = 0
        self.version = fingerprint(
            {p.name: digest(p) for p in Path(__file__).parent.glob("*.py")}
        )

    def job(self, skill, inputs, compute):
        start = time.monotonic()
        key = fingerprint([self.version, skill, inputs])
        path = self.folder / (key + ".json")
        cached = None
        if not self.fresh and path.exists():
            try:
                row = read(path)
                if row["hash"] == fingerprint([key, row["data"]]):
                    cached = row["data"]
            except (KeyError, TypeError, ValueError):
                pass
        result = cached if cached is not None else compute()
        if cached is None:
            save(path, dict(data=result, hash=fingerprint([key, result])))
        self.jobs.append(
            dict(
                skill=skill,
                key=key,
                artifact=path.name,
                hit=cached is not None,
                seconds=round(time.monotonic() - start, 4),
            )
        )
        return result

    def metrics(self, shot, i, a, b):
        from color_consistency import frame_metrics

        key = hashlib.sha256(a.tobytes() + b.tobytes()).hexdigest()
        if key in self.frames:
            self.reused += 1
        else:
            self.frames[key] = frame_metrics(a, b)
            self.dirty[shot] = self.dirty.get(shot, 0) + 1
        return self.frames[key]

    def compare(self, *args, **kwargs):
        from color_consistency import audit

        path = self.folder / "frames.json"
        if path.exists() and not self.fresh:
            try:
                row = read(path)
                if row["hash"] == fingerprint([self.version, row["frames"]]):
                    self.frames = row["frames"]
            except (KeyError, TypeError, ValueError):
                pass
        result = audit(*args, metrics=self.metrics, **kwargs)
        save(
            path,
            dict(frames=self.frames, hash=fingerprint([self.version, self.frames])),
        )
        return result


def check(run, s, spec, heartbeat, fresh):
    import av_critic
    import playback
    import story_cut
    import transitions
    from independent_critic import ledger, relocate

    cache = Diagnostics(run.dir, fresh)
    proof = Path(spec["proof"]).resolve()
    story = s.get("story")
    contract = s.get("contract", {})
    targets = spec.get("targets", contract.get("targets"))
    validate_targets(targets)
    files = {}

    def add(path):
        path = str(Path(path).resolve())
        if path not in files:
            files[path] = digest(path)
        return files[path]

    sha = add(proof)
    plan = s.get("transition_plan")
    sound = spec.get("sound", s.get("sound_manifest"))
    controls = spec.get("controls", s.get("transition_controls"))
    options = {}
    if s.get("editorial"):
        if not story or story["spec"]["revision"] != s["revision"]:
            raise ValueError("Lock current picture first")
        story_cut.verify(story, spec["picture"])
        for shot in story["shots"]:
            add(shot["path"])
        if s.get("music"):
            sheet = story["spec"]["music"]
            if spec.get("cues") != sheet:
                raise ValueError("Stale music sheet")
            add(sheet["source"]["path"])
            options["music_story"] = story
        if s.get("sound_design") and not sound and not s.get("clean_sound"):
            raise ValueError("Missing sound evidence")
        if sound:
            add(sound)
            manifest = read(Path(sound))
            for role in manifest["hashes"]:
                add(Path(sound).parent / (role + ".wav"))
            for e in manifest["plan"]["events"]:
                if isinstance(e.get("source"), dict) and "path" in e["source"]:
                    add(e["source"]["path"])
            options.update(sound_story=story, sound_manifest=sound)
        if plan or controls:
            if not controls or controls["plan"] != plan:
                raise ValueError("Stale transition plan")
            transitions.validate(story, controls, sound=sound)
            add(controls["archive"])
            options.update(transition_story=story, transition_manifest=controls)
    elif sound or controls:
        raise ValueError("Use the editorial workflow for sound and transition checks")
    silent = targets[0]["layout"] == "silent"
    heartbeat()

    def inspect():
        report = av_critic.inspect(proof, picture_only=silent, **options)
        return dict(
            frames=report["frames"],
            fps=report["fps"],
            av={
                k: report[k]["passed"]
                for k in ("music", "design", "transitions")
                if k in report
            },
        )

    scan = cache.job("cinematic-critic", [dict(files), options, silent], inspect)
    outputs = spec.get("outputs", [str(proof)])
    if len(outputs) != len(targets):
        raise ValueError("Supply one file per target")
    reports = []
    for path, target in zip(outputs, targets, strict=True):
        heartbeat()
        identity = [
            str(proof),
            sha,
            str(path),
            add(path),
            target,
            scan,
            s.get("tracked"),
            bool(spec.get("reference")),
        ]
        sidecar = Path(str(Path(path).resolve()) + ".tracking.json")
        if sidecar.exists() or s.get("tracked"):
            result = playback.verify(
                path,
                scan["fps"],
                scan["frames"],
                proof,
                picture_only=silent,
                tracked=True,
                target=target,
                sdr=bool(spec.get("reference")),
            )
        else:
            result = cache.job(
                "delivery-supervisor",
                identity,
                lambda: playback.verify(
                    path,
                    scan["fps"],
                    scan["frames"],
                    proof,
                    picture_only=silent,
                    target=target,
                    sdr=bool(spec.get("reference")),
                ),
            )
        reports.append(result)
    color = {}
    if spec.get("reference"):
        ref = spec["reference"]
        rows = spec["rows"]
        if story and [(r["id"], r["frames"]) for r in rows] != [
            (r["id"], r["out"] - r["in"]) for r in story["shots"]
        ]:
            raise ValueError("Match color rows to locked picture")
        args = dict(
            fps=scan["fps"], look=spec["look"], aligned=True, intent=spec.get("intent")
        )
        heartbeat()
        color = cache.job(
            "resolve-colorist",
            [add(ref), sha, rows, args],
            lambda: cache.compare(ref, proof, rows, **args),
        )
    if any(digest(path) != value for path, value in files.items()):
        raise ValueError("Input changed during diagnostics")
    if contract and targets != contract["targets"]:
        raise ValueError("Study targets differ from intake")
    issues = {k: relocate(v, story) for k, v in ledger(run)["open"].items()}
    hits = sum(j["hit"] for j in cache.jobs)
    failed = issues or not all(scan["av"].values()) or color.get("issues")
    return dict(
        **scan,
        files=files,
        outputs=reports,
        open=issues,
        jobs=cache.jobs,
        hits=hits,
        computed=len(cache.jobs) - hits,
        issues=color.get("issues", []),
        changed_frames=cache.dirty,
        reused_frames=cache.reused,
        status="blocked" if failed else "partial",
        limits="Diagnostics only. Requires color approval, independent review and monitored playback.",
    )

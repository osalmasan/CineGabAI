"""Run trusted local workers. A queued message is data, never a shell command."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import re
from task_dashboard import dashboard
from task_queue import Queue
from task_intake import CAPACITY, ROLES, pause_request
from resource_manager import keep_alive

SKILLS = {
    "technical": "footage-intelligence",
    "creative": "cinematic-story-editor",
    "research": "cinematic-reference-scout",
    "resolve": "resolve-timeline-editor",
    "release": "delivery-supervisor",
}


def packet(job):
    if job is None:
        return None
    skill = SKILLS[job["role"]]
    text = job["text"].lower()
    if job["role"] != "research":
        if any(
            k in text
            for k in (
                "exposure",
                "highlights",
                "skin tone",
                "waveform",
                "color",
                "grade",
            )
        ):
            skill = "resolve-colorist"
        elif "transition" in text or "fusion" in text:
            skill = "cinematic-fusion-director"
        elif "sound" in text:
            skill = "cinematic-sound-designer"
    return dict(
        job, skill=skill, mode="guarded" if "resolve" in job["resources"] else "offline"
    )


def dispatch(queue, command, *, jobs=2, role=None, project=None):
    if not command or not 1 <= jobs <= 8 or role == "resolve":
        raise ValueError("Specify a trusted offline worker and 1–8 slots")

    def run(slot):
        completed = []
        while True:
            job = queue.claim(f"local-{os.getpid()}-{slot}", role=role, project=project)
            if not job:
                return completed
            token = job.pop("token")
            try:
                with keep_alive(queue, dict(job, token=token)):
                    result = subprocess.run(
                        command,
                        input=json.dumps(packet(job)),
                        text=True,
                        env={
                            **{
                                k: v
                                for k, v in os.environ.items()
                                if k != "CINEGABAI_CLAIM"
                            },
                            "CINEGABAI_OFFLINE_WORKER": "1",
                        },
                        capture_output=True,
                        errors="replace",
                        check=False,
                    )
                failed = result.returncode != 0
                evidence = (result.stderr if failed else result.stdout).strip()
                if not evidence:
                    failed = True
                    evidence = f"Exit {result.returncode}, no evidence"
            except OSError as error:
                failed = True
                evidence = str(error)
            queue.finish(job["id"], token, evidence, failed=failed)
            completed.append(dict(id=job["id"], failed=failed))

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return [entry for batch in pool.map(run, range(jobs)) for entry in batch]


def main(argv):
    p = argparse.ArgumentParser(prog="./cinegabai queue", description=__doc__)
    sub = p.add_subparsers(dest="action")
    sub.add_parser("pause")
    sub.add_parser("resume").add_argument(
        "--confirmed", action="store_true", required=True
    )
    show = sub.add_parser("status")
    show.add_argument("--project")
    show.add_argument("--json", action="store_true")
    add = sub.add_parser("add")
    add.add_argument("project")
    add.add_argument("messages", nargs="+")
    add.add_argument("--priority", type=int, choices=range(5))
    add.add_argument("--role", choices=ROLES)
    add.add_argument("--resource", action="append", choices=CAPACITY, default=[])
    add.add_argument("--after", action="append", type=int, default=[])
    claim = sub.add_parser("claim")
    claim.add_argument("--worker", required=True)
    claim.add_argument("--id", type=int)
    claim.add_argument("--authorize-resolve", action="store_true")
    run = sub.add_parser("dispatch")
    run.add_argument("--jobs", type=int, default=2)
    run.add_argument("command", nargs=argparse.REMAINDER)
    for action in [run, claim]:
        action.add_argument("--role", choices=ROLES)
        action.add_argument("--project", required=action is run)
    for name in (
        "recover",
        "priority",
        "retry",
        "cancel",
        "heartbeat",
        "finish",
        "fail",
        "hold",
    ):
        cmd = sub.add_parser(name)
        cmd.add_argument("id", type=int)
        if name == "recover":
            cmd.add_argument("--verified", action="store_true", required=True)
        if name == "priority":
            cmd.add_argument("value", type=int, choices=range(5))
        if name in ("finish", "fail", "hold"):
            cmd.add_argument("evidence")
            cmd.add_argument("--restored", action="store_true")
    a = p.parse_args(argv)
    q = Queue()
    op = a.action
    if op in ("status", None):
        data = q.dashboard(getattr(a, "project", None))
        if not getattr(a, "json", False):
            return dashboard(data)
    elif op in ("pause", "resume"):
        data = q.pause(op == "pause")
    elif op == "add":
        lines = [
            line
            for message in a.messages
            for line in message.splitlines()
            if line.strip()
        ]
        if not lines:
            raise ValueError("Supply a short task")
        if any(map(pause_request, lines)):
            q.pause(True)
            lines = [
                part
                for line in lines
                for part in (
                    re.split(r"(?<=[.!?;,])\s+", line)
                    if pause_request(line)
                    else [line]
                )
            ]
        data = [
            q.add(
                a.project,
                line,
                priority=a.priority,
                role=a.role,
                resources=a.resource,
                after=a.after,
            )
            for line in lines
            if line.strip()
        ]
    elif op == "claim":
        data = packet(
            q.claim(
                a.worker,
                project=a.project,
                role=a.role,
                task=a.id,
                authorize=a.authorize_resolve,
            )
        )
    elif op == "dispatch":
        data = dispatch(
            q,
            a.command[1:] if a.command[:1] == ["--"] else a.command,
            jobs=a.jobs,
            role=a.role,
            project=a.project,
        )
    elif op == "recover":
        q.recover(a.id, a.verified)
        data = {"recovered": a.id}
    elif op in ("priority", "cancel", "retry"):
        q.update(a.id, op, getattr(a, "value", None))
        data = {op: a.id}
    else:
        token = os.environ.get("CINEGABAI_CLAIM", "")
        if op == "heartbeat":
            q.heartbeat(a.id, token)
        else:
            q.finish(
                a.id,
                token,
                a.evidence,
                failed=op == "fail",
                restored=a.restored,
                recovery=op == "hold",
            )
        data = {op: a.id}
    print(json.dumps(data))
    if op == "dispatch" and any(entry["failed"] for entry in data):
        raise SystemExit(1)

"""Local, cross-checkout task reservations. A missing heartbeat is never consent."""

from contextlib import contextmanager, closing, nullcontext
from resource_manager import host_lock
import memory_watchdog
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from task_intake import (
    review_only,
    CAPACITY,
    ROLES,
    classify,
    pause_request,
    resource_key,
)

OFFLINE_LIMIT = 3
STALE = 120


class Queue:
    def __init__(self, root=None):
        self.root = Path(root) if root else Path.home() / ".local/state/cinegabai"
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.root / "queue.sqlite3"
        self.path.touch(mode=0o600, exist_ok=True)
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY)")
            db.execute("""CREATE TABLE IF NOT EXISTS tasks(
              id INTEGER PRIMARY KEY, project TEXT, text TEXT, norm TEXT, role TEXT,
              priority INTEGER, resources TEXT, deps TEXT, state TEXT DEFAULT 'queued',
              worker TEXT, token TEXT, heartbeat REAL, result TEXT, created REAL)""")
            db.execute(
                "CREATE TABLE IF NOT EXISTS policy(key TEXT PRIMARY KEY,value INTEGER)"
            )

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def paused(db):
        return bool(
            db.execute("SELECT 1 FROM policy WHERE key='pause' AND value=1").fetchone()
        )

    def pause(self, value):
        if not value and os.getenv("CINEGABAI_OFFLINE_WORKER"):
            raise ValueError("Offline worker cannot resume Resolve")
        with self.transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO policy VALUES ('pause',?)", (int(value),)
            )
        return {"paused": value}

    def add(
        self,
        project,
        text,
        *,
        priority=None,
        role=None,
        resources=(),
        after=(),
        auto=False,
    ):
        text = " ".join(text.split())
        if not text or len(text) > 2000 or not re.fullmatch(r"[\w-]{1,80}", project):
            raise ValueError("Supply a project slug and short task")
        if pause_request(text):
            self.pause(True)
            return None
        with self.transaction() as db:
            return self._insert(
                db, project, text, priority, role, resources, after, auto
            )

    def _insert(self, db, project, text, priority, role, resources, after, auto=False):
        default, p, required = classify(text)
        if priority is not None and priority not in range(5):
            raise ValueError("Use P0 through P4")
        role = role or default
        if role not in ROLES:
            raise ValueError("Unknown role")
        required.update(resources)
        if role == "resolve":
            required.add("resolve")
        if role == "release":
            required.add("git")
        if "resolve" in required:
            role = "resolve"
        keys = json.dumps(sorted(resource_key(r) for r in required))
        deps = sorted(set(after))
        for dep in deps:
            if not db.execute(
                "SELECT 1 FROM tasks WHERE id=? AND project=?", (dep, project)
            ).fetchone():
                raise ValueError("Dependency must already exist in the same project")
        norm = text.casefold()
        existing = db.execute(
            """SELECT id,role,resources,deps FROM tasks WHERE project=? AND norm=?
            AND state IN ('queued','running','recovery')""",
            (project, norm),
        ).fetchone()
        if existing:
            if (existing["resources"], existing["role"], existing["deps"]) != (
                keys,
                role,
                json.dumps(deps),
            ):
                raise ValueError("Conflicting duplicate. Review existing task first")
            if priority is not None:
                db.execute(
                    "UPDATE tasks SET priority=? WHERE id=?", (priority, existing["id"])
                )
            return existing["id"]
        task = db.execute(
            """INSERT INTO tasks(project,text,norm,role,priority,resources,deps,created)
            VALUES(?,?,?,?,?,?,?,?)""",
            (
                project,
                text,
                norm,
                role,
                p if priority is None else priority,
                keys,
                json.dumps(deps),
                time.time(),
            ),
        ).lastrowid
        if auto and review_only(text) and not required.intersection({"resolve", "git"}):
            db.execute("INSERT INTO reviews VALUES (?)", (task,))
        return task

    def _view(self, db):
        paused = self.paused(db)
        rows = [dict(r) for r in db.execute("SELECT * FROM tasks ORDER BY priority,id")]
        reviews = {r[0] for r in db.execute("SELECT id FROM reviews")}
        states = {r["id"]: r["state"] for r in rows}
        used = {}
        for row in rows:
            row["auto"] = row["id"] in reviews
            del row["norm"], row["token"]
            for key in ("resources", "deps"):
                row[key] = json.loads(row[key])
            if row["state"] in ("running", "recovery"):
                if time.time() - row["heartbeat"] > STALE:
                    row["state"] = "recovery"
                if "resolve" not in row["resources"]:
                    used.setdefault("offline", []).append(row["id"])
                for key in row["resources"]:
                    used.setdefault(key, []).append(row["id"])
        for row in rows:
            reasons = row["blocked_by"] = []
            if (
                paused
                and row["state"] in ("queued", "running", "recovery")
                and "resolve" in row["resources"]
            ):
                reasons.append("Resolve paused")
            if row["state"] != "queued":
                continue
            if (
                "resolve" not in row["resources"]
                and len(used.get("offline", [])) >= OFFLINE_LIMIT
            ):
                reasons.append("All offline slots occupied")
            for dep in row["deps"]:
                if states[dep] != "done":
                    reasons.append(f"#{dep} {states[dep]}")
            for key in row["resources"]:
                if key.startswith("git:") and key != resource_key("git"):
                    reasons.append("Different checkout")
                if len(used.get(key, [])) >= CAPACITY[key.split(":")[0]]:
                    reasons.append(f"{key} busy {used[key]}")
        return dict(paused=paused, tasks=rows, owners=used)

    def dashboard(self, project=None):
        with self.transaction() as db:
            view = self._view(db)
        if project:
            view["tasks"] = [r for r in view["tasks"] if r["project"] == project]
        return view

    def claim(
        self,
        worker,
        *,
        project=None,
        role=None,
        task=None,
        authorize=False,
        direct=None,
        auto=False,
    ):
        if auto and (
            not project or authorize or direct or os.getenv("CINEGABAI_OFFLINE_WORKER")
        ):
            raise ValueError("Automatic claims require an offline project coordinator")
        if authorize and os.getenv("CINEGABAI_OFFLINE_WORKER"):
            raise ValueError("Offline worker cannot authorize Resolve")
        if not worker.strip() or (authorize and not (task or direct)):
            raise ValueError("Require a worker and a specific ID for live access")
        with self.transaction() as db:
            if direct:
                task = self._insert(db, "host", direct, 2, "resolve", (), ())
            tasks = self._view(db)["tasks"]
            for row in tasks:
                if (
                    row["state"] != "queued"
                    or row["blocked_by"]
                    or auto != row["auto"]
                    or (project and row["project"] != project)
                    or (role and row["role"] != role)
                    or (task is not None and row["id"] != task)
                    or ("resolve" in row["resources"] and not authorize)
                ):
                    continue
                if "resolve" in row["resources"] and not direct:
                    memory_watchdog.check()
                token = secrets.token_hex(20)
                now = time.time()
                db.execute(
                    "UPDATE tasks SET state='running',worker=?,token=?,heartbeat=? WHERE id=?",
                    (worker, token, now, row["id"]),
                )
                return dict(
                    row,
                    state="running",
                    worker=worker,
                    token=token,
                    heartbeat=now,
                    inputs={
                        t["id"]: t["result"] for t in tasks if t["id"] in row["deps"]
                    },
                )
            if direct:
                raise ValueError("Resolve busy or paused")
            return None

    def _owned(self, db, task, token):
        row = db.execute(
            "SELECT * FROM tasks WHERE id=? AND token=? AND state='running'",
            (task, token),
        ).fetchone()
        if not row or time.time() - row["heartbeat"] > STALE:
            raise ValueError("Not the current owner or recovery required")
        return row

    def heartbeat(self, task, token, *, monitor=True):
        with self.transaction() as db:
            row = self._owned(db, task, token)
            if "resolve" in json.loads(row["resources"]) and self.paused(db):
                raise ValueError("Resolve paused. Stop at a safe checkpoint")
            db.execute("UPDATE tasks SET heartbeat=? WHERE id=?", (time.time(), task))
        if monitor and "resolve" in json.loads(row["resources"]):
            memory_watchdog.check()

    def finish(
        self, task, token, result, *, failed=False, restored=False, recovery=False
    ):
        if not result.strip():
            raise ValueError("Provide evidence or failure reason")
        with self.transaction() as db:
            row = self._owned(db, task, token)
            if "resolve" in json.loads(row["resources"]) and not (restored or recovery):
                raise ValueError(
                    "Verify restoration and no active render, or hold for recovery"
                )
            state = "recovery" if recovery else "failed" if failed else "done"
            db.execute(
                "UPDATE tasks SET state=?,result=?,token=NULL WHERE id=?",
                (state, result[:2000], task),
            )

    def recover(self, task, verified):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM tasks WHERE id=?", (task,)).fetchone()
            if (
                not verified
                or not row
                or not (
                    row["state"] == "recovery"
                    or row["state"] == "running"
                    and time.time() - row["heartbeat"] > STALE
                )
            ):
                raise ValueError(
                    "Verify abandoned worker, stopped render and safe view before recovery"
                )
            lock = (
                host_lock(self.root)
                if "resolve" in json.loads(row["resources"])
                else nullcontext()
            )
            with lock:
                db.execute(
                    "UPDATE tasks SET token=NULL,state='failed',result='Recovered after verification' WHERE id=?",
                    (task,),
                )

    def update(self, task, action, value=None):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM tasks WHERE id=?", (task,)).fetchone()
            if not row or row["state"] not in ("queued", "failed", "cancelled"):
                raise ValueError("Unknown or active task")
            if action == "priority" and value in range(5):
                db.execute("UPDATE tasks SET priority=? WHERE id=?", (value, task))
            elif action in ("retry", "cancel"):
                state = "queued" if action == "retry" else "cancelled"
                if (
                    state == "queued"
                    and db.execute(
                        """SELECT 1 FROM tasks WHERE project=? AND norm=?
                    AND id!=? AND state IN ('queued','running','recovery')""",
                        (row["project"], row["norm"], task),
                    ).fetchone()
                ):
                    raise ValueError("Duplicate active task")
                db.execute(
                    "UPDATE tasks SET state=?,worker=NULL,heartbeat=NULL,result=NULL WHERE id=?",
                    (state, task),
                )
            else:
                raise ValueError("Invalid action or priority")

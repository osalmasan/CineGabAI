"""Offline input locks, blind preference records and a conservative release check."""

import argparse
import hashlib
import json
import secrets
import shutil
import tempfile
from pathlib import Path
from statistics import fmean


def snapshot(root, names):
    root = root.resolve()
    locked = {}
    for name in names:
        file = (root / name).resolve()
        if not file.is_relative_to(root) or not file.is_file() or name in locked:
            raise ValueError("Expected unique files inside the dataset")
        with file.open("rb") as f:
            locked[name] = hashlib.file_digest(f, "sha256").hexdigest()
    if not locked:
        raise ValueError("No inputs")
    return locked


def verify(root, lock):
    if not isinstance(lock, dict) or snapshot(root, lock) != lock:
        raise ValueError("Input lock mismatch")


def prepare(pairs, dest):
    """Keep the randomized key separate from the previews shown to the viewer."""
    dest.mkdir(mode=0o700)
    screen = dest / "screen"
    screen.mkdir()
    key = []
    for i, (first, a, second, b) in enumerate(pairs, 1):
        options = [(first, a), (second, b)]
        if secrets.randbelow(2):
            options.reverse()
        row = {}
        for side, (scene, report) in zip("AB", options, strict=True):
            row[side.lower()] = json.loads(report.read_text())["temporal"]["signature"]
            shutil.copyfile(scene, screen / f"{i:02}{side}.mp4")
        key.append(row)
    (dest / "key.json").write_text(json.dumps(key))


def record(pairs, votes, out):
    from temporal_direction import learn

    if not isinstance(pairs, list) or not pairs or len(pairs) != len(votes):
        raise ValueError("Provide one A, B or tie per pair")
    result = []
    for pair, v in zip(pairs, votes, strict=True):
        if not isinstance(pair, dict) or set(pair) != {"a", "b"}:
            raise ValueError("Expected a and b signatures")
        result.append({**pair, "winner": v.strip().lower()})
    text = json.dumps(result)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder) / "check.json"
        tmp.write_text(text)
        weights = learn(tmp)
    with out.open("x") as f:
        f.write(text)
    return weights


def evaluate(data, approved=False):
    if not isinstance(data, dict) or set(data) != {"fixed", "unseen"}:
        raise ValueError("Two complete sets required")
    result = {}
    seen = set()
    dimensions = None
    eligible = approved is True
    for split, rows in data.items():
        if not isinstance(rows, list) or not rows:
            raise ValueError("Empty review set")
        sources = set()
        means = {"control": [], "candidate": []}
        for row in rows:
            if not isinstance(row, dict) or set(row) != {
                "sources",
                "control",
                "candidate",
            }:
                raise ValueError("Invalid case")
            ids = row["sources"]
            if (
                not isinstance(ids, list)
                or not ids
                or not all(isinstance(i, str) and i.strip() for i in ids)
            ):
                raise ValueError("Missing source identifiers")
            sources.update(ids)
            for arm, values in means.items():
                panel = row[arm]
                if (
                    not isinstance(panel, list)
                    or not panel
                    or not all(
                        isinstance(v, list)
                        and len(v) in (3, 7)
                        and all(type(x) is int and 1 <= x <= 5 for x in v)
                        for v in panel
                    )
                ):
                    raise ValueError("Expected complete 1–5 triples or seven scores")
                dimensions = dimensions or len(panel[0])
                if any(len(v) != dimensions for v in panel):
                    raise ValueError("Mixed scoring rubrics")
                values.append([fmean(col) for col in zip(*panel, strict=True)])
            if len(row["control"]) != len(row["candidate"]):
                raise ValueError("Unpaired reviewers")
        if seen & sources:
            raise ValueError("Source overlap between evaluation sets")
        seen.update(sources)
        summary = {
            k: [fmean(col) for col in zip(*v, strict=True)] for k, v in means.items()
        }
        a, b = summary["control"], summary["candidate"]
        passed = (
            fmean(b) >= 3.3
            and sum(b) > sum(a)
            and all(y >= x for x, y in zip(a, b, strict=True))
        )
        result[split] = {**summary, "passed": passed}
        eligible = eligible and passed
    return {**result, "eligible": eligible}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for action in ("freeze", "verify", "gate", "record", "prepare"):
        cmd = sub.add_parser(action)
        cmd.add_argument("file", type=Path)
        if action == "prepare":
            cmd.add_argument(
                "--pair",
                type=Path,
                nargs=4,
                action="append",
                required=True,
                metavar=("VIDEO1", "REPORT1", "VIDEO2", "REPORT2"),
            )
        if action == "freeze":
            cmd.add_argument("inputs", nargs="+")
        if action == "gate":
            cmd.add_argument("--human-approved", action="store_true")
        if action == "record":
            cmd.add_argument("output", type=Path)
            cmd.add_argument("votes", nargs="+")
    args = p.parse_args()
    if args.command == "prepare":
        prepare(args.pair, args.file)
        return
    if args.command == "freeze":
        lock = snapshot(Path.cwd(), args.inputs)
        with args.file.open("x") as f:
            json.dump(lock, f, sort_keys=True, indent=2)
        return
    data = json.loads(args.file.read_text())
    if args.command == "verify":
        verify(Path.cwd(), data)
        return
    if args.command == "record":
        print(json.dumps(record(data, args.votes, args.output)))
        return
    result = evaluate(data, args.human_approved)
    print(json.dumps(result))
    if not result["eligible"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

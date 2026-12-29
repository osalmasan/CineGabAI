"""Compare structural Resolve snapshots locally. No dependencies.

Check the connected run_script schema and API first. Paste resolve_snapshot.py
into run_script on a stationary, confirmed project/timeline. Save its complete
result object as fresh UTF-8 JSON in local session scratch outside source media.
Repeat after editing. Run python3 timeline.py BEFORE.json AFTER.json.

Safe fallback for a sandbox without persistent storage: both full captures cross
MCP. Only the local comparison is compact. Never use unsafe scripting for caching.
On timeout, truncation, unsupported getters or uncertain writes, stop, check
live identity and state, and recapture before deciding whether to retry an edit.
Capture isn't atomic. Verify playback and unsupported properties separately.
"""
import json
import math
import sys

TRACK = {"name", "enabled", "locked"}
ITEM = {"name", "enabled", "track", "start", "end", "source_id", "source_start", "source_end"}


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def identifier(value):
    return isinstance(value, str) and bool(value.strip())


def validate(data):
    if (not isinstance(data, dict) or
            set(data) != {"project_id", "timeline_id", "start", "fps", "tracks", "items"} or
            not identifier(data["project_id"]) or not identifier(data["timeline_id"]) or
            not number(data["start"]) or not (identifier(data["fps"]) or number(data["fps"]))):
        raise ValueError("Incomplete timeline metadata")
    for key, fields in (("tracks", TRACK), ("items", ITEM)):
        if not isinstance(data[key], dict):
            raise ValueError("Missing " + key)
        for uid, row in data[key].items():
            if (not identifier(uid) or not isinstance(row, dict) or set(row) != fields or
                    not isinstance(row["name"], str) or not isinstance(row["enabled"], bool)):
                raise ValueError("Invalid row in " + key)
            if key == "tracks":
                if not isinstance(row["locked"], bool):
                    raise ValueError("Missing track lock state")
                continue
            if (not identifier(row["track"]) or row["track"] not in data["tracks"] or
                    not number(row["start"]) or not number(row["end"]) or row["end"] < row["start"]):
                raise ValueError("Invalid placement " + uid)
            source = row["source_id"], row["source_start"], row["source_end"]
            if source != (None, None, None) and not (
                    identifier(source[0]) and number(source[1]) and number(source[2])):
                raise ValueError("Partial source metadata " + uid)


def changes(old, new):
    return {key: [old.get(key), new.get(key)] for key in sorted(old.keys() | new.keys())
            if old.get(key) != new.get(key)}


def diff(before, after):
    validate(before)
    validate(after)
    for key in ("project_id", "timeline_id"):
        if before[key] != after[key]:
            raise ValueError("Mismatched " + key)
    old, new = before["items"], after["items"]
    metadata = {k: [before[k], after[k]] for k in ("fps", "start") if before[k] != after[k]}
    tracks = changes(before["tracks"], after["tracks"])
    if tracks:
        metadata["tracks"] = tracks
    return {
        "added": {k: new[k] for k in sorted(new.keys() - old.keys())},
        "removed": {k: old[k] for k in sorted(old.keys() - new.keys())},
        "changed": {k: changes(old[k], new[k]) for k in sorted(old.keys() & new.keys())
                    if old[k] != new[k]},
        "metadata": metadata,
        "unverified": ["grade", "audio mix", "effects", "transitions", "retimes",
                       "markers", "links", "media content", "sources with null IDs"]
    }


if __name__ == "__main__":
    compact = sys.argv[3:] == ['--compact']
    if len(sys.argv) != 3 and not compact:
        sys.exit(__doc__)
    try:
        with open(sys.argv[1], encoding="utf-8") as first, open(sys.argv[2], encoding="utf-8") as second:
            delta = diff(json.load(first), json.load(second))
            if compact and len(json.dumps(delta)) > 2400:
                delta = {"summary_only": True, "inspect_full_snapshots": True,
                         "counts": {key: len(delta[key]) for key in
                                    ("added", "removed", "changed", "metadata")},
                         "unverified": delta["unverified"]}
            print(json.dumps(delta, separators=(",", ":")))
    except (ValueError, OSError) as error:
        sys.exit(f"Comparison stopped ({error}). Recheck live state and capture again.")

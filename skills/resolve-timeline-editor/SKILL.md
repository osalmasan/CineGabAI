---
name: resolve-timeline-editor
description: Use when creating or revising Resolve timelines, validating source ranges, or recovering after an uncertain MCP edit.
---

# Assemble a reversible draft

Discover davinci_resolve schemas, get_resolve_status and get_whats_new. Confirm project, timeline, bin, source IDs, rate, start, locks and offline state. Use [compact structural reads](../cinematic-travel-director/scripts/mcp.md) for revisions and current API docs. If unavailable, give a checked paper edit and blocker. Never open an arbitrary project.

For contiguous, same-rate, normal-speed picture only, save CSV and run `python3 scripts/check.py edit.csv 240` from this skill with the intended total frames. The output gives relative record starts and exclusive ends.

```csv
id,frames,in,out
A,72,0,48
B,144,24,120
C,96,0,96
```

Verify source lengths independently. Handle variable/mixed rates, retimes, transitions and audio separately. Resolve source offsets, timeline start offsets and inclusive API endpoint semantics must be checked on this build. Test a known cut and read its length back before batching.

For authorized edits record original project and timeline IDs and a recovery route. Create a uniquely named empty draft for a new assembly or duplicate the requested cut for revision. Confirm the new ID before writing. Use supported run_script operations with the connected API for CreateEmptyTimeline, DuplicateTimeline and AppendToTimeline as applicable. Preserve originals, linked audio and settings. Verify first and last frames, clip count, source offsets, sync and duration by reading back and playing.

After timeout freeze writes. Compare actual IDs, tracks, source ranges and record positions with the pre-write snapshot and intended delta. Resume only from an established state. Never blindly reappend. Return the recovery record including how to reselect the original without deleting either version.

Keep work local and free. Use installed tools and cleared material only. Exclude subscriptions, trials, paid add-ons and uploads. State what remains unverified.

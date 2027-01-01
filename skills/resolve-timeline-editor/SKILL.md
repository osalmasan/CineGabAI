---
name: resolve-timeline-editor
description: Use when creating or revising Resolve timelines, validating source ranges, or recovering after an uncertain MCP edit.
---

Use the actual Resolve handle in Run.workflow for live capability checks. Hold external writes on unsupported hosts and give manual edit steps. Follow [Resolve editions](../../docs/resolve-editions.md).

# Assemble a reversible draft

For repeated edits use the [adaptive workflow](../../docs/adaptive-workflow.md) with the current journal and working-copy IDs. For static Fusion adjustments on a working copy, follow [incremental verification](../../docs/resolve-iteration.md). Always verify the full delivery.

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

For an [editorial journal](../../docs/editorial-intelligence.md#handoff-and-revision), read the actual picture rows independently and record them with `--picture`. Match source intervals and record frames even when a file returns later. Distinguish interchange validation from live readback.

Use music_handoff for selected picture rows, timeline markers and the separate music track. Check sample origin and read back the assembly before --picture. See [music workflow](../../docs/music.md).

Map active role stems once and preserve the clean alternative. Verify track identity, placement, routing and mute state after authorized import. Disclose baked automation. See [sound design](../../docs/sound-design.md).

For [editable transitions](../../docs/transitions.md) follow the shared plan. Attach --transition-plan at edit. Preserve source trims and role audio. Check actual imported keys against the plan.

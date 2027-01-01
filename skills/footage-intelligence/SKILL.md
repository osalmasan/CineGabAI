---
name: footage-intelligence
description: Use when finding B-roll, recommending cutaways, logging travel rushes, identifying selects, or locating useful moments and original audio in unorganized footage.
---

# Build a shot ledger

For camera identification or mixed-camera grading, run the [camera inventory](../../docs/camera-intelligence.md). Preserve occurrence IDs and mark derivatives explicitly. Send original evidence and holds to resolve-colorist.

Default to [shot nomination](../../docs/broll.md#nominate-shots) for sequence work. Refresh the scoped timeline snapshot and review the proposed ranges and missing roles. Do not change the working cut or cast votes during tests.

For B-roll requests use the [local finder](../../docs/broll.md) from the CineGabAI checkout. Reuse the private index, query the requested action, place and shot size, and check actual sample evidence. For an existing edit use a scoped context snapshot at the requested frame. Show ranked source ranges and review original frames. Hand authorized auditions to resolve-timeline-editor. Record only explicit keep, reject or retained choices in the local library, never infer votes from a test.

For a [library survey](../../docs/broll.md#survey-a-large-library), reuse the approved timed preview inventory. Search with find --survey for broad leads, then check the proposed range on the original. Report clip coverage and range checks separately.

For actions and emotional beats use [local action search](../../docs/broll.md#find-actions-and-visible-reactions). Start with cached evidence. If needed, shortlist by subject and run proof --ai on a small batch with the installed offline model. Keep the same range length when searching. Report observed expression cues, separate interpretation and verify the action against the moving original before selecting. Never infer feelings from a face or create preference votes from predictions.

For Resolve, [filter bins locally](../cinematic-travel-director/scripts/discovery.md) before reading clips. For filesystem rushes, inventory authorized roots recursively. Use relative path plus media ID to disambiguate repeated camera names. Track total, inspected, duplicate, offline and unsupported counts. Check duration, timecode, orientation, nominal and actual cadence, audio channels and camera metadata. Use Resolve IntelliSearch to shortlist, then inspect candidates and overlooked bins.

Use [adaptive local indexing](../cinematic-travel-director/scripts/workflow.md) for batches. For extra coverage run `swift scripts/sample.swift "/path/clip.mov" "/new/scratch/clip01" 6` from this skill outside media. Require index.json and verify JPEG timestamps. Check action at speed, scrub boundaries and listen. Resolve playback covers unsupported formats and color decisions.

Record one row per usable action with ID, source length, rate, source [in,out) frames, handles, place, subject, shot size, camera and subject vectors, gaze, composition, light, focus/stability, action peak, sound cue, emotion hypothesis, story function, match ideas and evidence status. Distinguish seen, heard, sampled, reported and unknown. Flag variable rates for conform. Rank unique reactions above redundant coverage. Never promote a filename to a verified shot.

Example — C, 96 frames at 24, [8,88), handles 8/8, close smile, laugh at 68 heard, potential release. Check the tail before trimming.

Keep work local and free. Use installed tools and cleared material only. Exclude subscriptions, trials, paid add-ons and uploads. State what remains unverified.

For [human moment discovery](../../docs/editorial-intelligence.md#shot-economy-and-emotional-payoff), inspect local payoff.py suggestions in motion. Mark the visible gesture and frame within the checked interval. Keep repeated information separate from a genuine new action. Do not assign feelings or identity from detections.

---
name: footage-intelligence
description: Use when logging travel rushes, identifying selects, or locating useful moments and original audio in unorganized footage.
---

# Build a shot ledger

For Resolve, [filter bins locally](../cinematic-travel-director/scripts/discovery.md) before reading clips. For filesystem rushes, inventory authorized roots recursively. Use relative path plus media ID to disambiguate repeated camera names. Track total, inspected, duplicate, offline and unsupported counts. Check duration, timecode, orientation, nominal and actual cadence, audio channels and camera metadata. Use Resolve IntelliSearch to shortlist, then inspect candidates and overlooked bins.

Use [adaptive local indexing](../cinematic-travel-director/scripts/workflow.md) for batches. For extra coverage run `swift scripts/sample.swift "/path/clip.mov" "/new/scratch/clip01" 6` from this skill outside media. Require index.json and verify JPEG timestamps. Check action at speed, scrub boundaries and listen. Resolve playback covers unsupported formats and color decisions.

Record one row per usable action with ID, source length, rate, source [in,out) frames, handles, place, subject, shot size, camera and subject vectors, gaze, composition, light, focus/stability, action peak, sound cue, emotion hypothesis, story function, match ideas and evidence status. Distinguish seen, heard, sampled, reported and unknown. Flag variable rates for conform. Rank unique reactions above redundant coverage. Never promote a filename to a verified shot.

Example — C, 96 frames at 24, [8,88), handles 8/8, close smile, laugh at 68 heard, potential release. Check the tail before trimming.

Keep work local and free. Use installed tools and cleared material only. Exclude subscriptions, trials, paid add-ons and uploads. State what remains unverified.

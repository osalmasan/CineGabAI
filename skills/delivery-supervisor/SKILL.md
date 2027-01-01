---
name: delivery-supervisor
description: Use when checking Resolve exports for playback, sync, missing media, loudness, framing or readiness for handoff.
---

# Verify the actual file

Confirm intended destination, resolution, aspect, exact rate, color tags, audio layout, loudness targets and rights. Use source cadence unless specified. For a local review only, propose an H.264 MP4 with AAC when supported. Separate review files and masters. Record timeline ID, version, range, destination and unique filename. Render only within authority and ensure only intended jobs start.

Preflight offline media, proxy quality, missing fonts, disabled tracks, cached effects, titles, black gaps and end handles. Inspect render status and the output independently. Reimport into an authorized QC workspace or use local playback. Compare duration, first and last frames, cuts, captions, sync at head/middle/tail, levels, integrated loudness, true peak and color against the intended output. Watch the whole file with audio. Report missing measurements.

Example — at 24 fps a 10 s proof needs 240 displayed frames. Verify the laugh at 212 survives encoding and playback. A timed-out append, missing proof or unresolved rights blocks release. Return path, settings, checks passed, unchecked items and disposition. Keep delivery local.

## Playback before handoff

For every output including standalone previews run `travel_python playback.py OUTPUT FPS FRAMES REFERENCE --start FIRST` from the checkout. Use the intended exact rate, frame count and zero-based source start. Use an approved, aligned master for a transcode. Keep proofs available. Inspect all timecodes in real time with sound, including the first change, short effects and final hold. Stop on errors, unavailable monitoring or uncertain sync. Recheck the exact file after every change.

Follow the [delivery command](../../docs/av-review.md#verify-final-playback). Only confirm --monitored after real playback. A decoded frame count or matching stream lengths alone cannot establish sync.

Keep work local and free. Use installed tools and cleared material only. Exclude subscriptions, trials, paid add-ons and uploads. State what remains unverified.

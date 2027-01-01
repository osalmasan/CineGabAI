---
name: delivery-supervisor
description: Use when checking Resolve exports for playback, sync, missing media, loudness, framing or readiness for handoff.
---

For Portable verify the graph and export on the target edition. Label a Studio-only test explicitly and disclose untested dependencies. Follow [Resolve editions](../../docs/resolve-editions.md).

# Verify the actual file

Follow [production targets](../../docs/production.md). Match each declared output in role order against the approved grade, verify measured stream properties and repeat monitored delivery checks. A cached diagnostic never supplies signoff.

Confirm intended destination, resolution, aspect, exact rate, color tags, audio layout, loudness targets and rights. Use source cadence unless specified. For a local review only, propose an H.264 MP4 with AAC when supported. Separate review files and masters. Record timeline ID, version, range, destination and unique filename. Render only within authority and ensure only intended jobs start.

Preflight offline media, proxy quality, missing fonts, disabled tracks, cached effects, titles, black gaps and end handles. Inspect render status and the output independently. Reimport into an authorized QC workspace or use local playback. Compare duration, first and last frames, cuts, captions, sync at head/middle/tail, levels, integrated loudness, true peak and color against the intended output. Watch the whole file with audio. Report missing measurements.

Example — at 24 fps a 10 s proof needs 240 displayed frames. Verify the laugh at 212 survives encoding and playback. A timed-out append, missing proof or unresolved rights blocks release. Return path, settings, checks passed, unchecked items and disposition. Keep delivery local.

## Playback before handoff

For every output including standalone previews run `travel_python playback.py OUTPUT FPS FRAMES REFERENCE --start FIRST` from the checkout. Use the intended exact rate, frame count and zero-based source start. Use an approved, aligned master for a transcode. Keep proofs available. Inspect all timecodes in real time with sound, including the first change, short effects and final hold. Stop on errors, unavailable monitoring or uncertain sync. Recheck the exact file after every change.

Follow the [delivery command](../../docs/av-review.md#verify-final-playback). Only confirm --monitored after real playback. A decoded frame count or matching stream lengths alone cannot establish sync.

Keep work local and free. Use installed tools and cleared material only. Exclude subscriptions, trials, paid add-ons and uploads. State what remains unverified.

For tracked composites require the [frame-by-frame tracking checks](../cinematic-effects-director/references/tracking-verification.md) and playback with `--tracked`. Hold delivery for missing evidence, visible slip or occlusion errors.

Recheck role reconstruction and decoded program gain, timing, tails and true peak on the delivered file. Require monitored playback. See [sound design](../../docs/sound-design.md).

For [editorial color](../../docs/color-controller.md#editorial-color-consistency) verify the approved grade hash, encoding and decoded chroma. Check skin and lighting returns in monitored playback.

For editorial SDR run [strict color verification](../../docs/color-controller.md#offline-grading-acceptance) with --sdr. Matching unspecified tags on two files cannot verify color.

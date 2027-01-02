---
name: resolve-colorist
description: Use when evaluating skin tones on a vectorscope, tracking face Power Windows, correcting exposure, white balance or color casts, preparing a neutral image, planning or auditing Resolve Color page nodes, mixers, groups and stack layers, matching shots or designing a travel palette.
---

Prefer tracked windows. On Free or Portable recheck corrected windows or polygons instead of escalating to Magic Mask. Follow [Resolve editions](../../docs/resolve-editions.md).

# Carry a look across locations

Before grading mixed cameras, run the [offline camera inventory](../../docs/camera-intelligence.md) per shot. Hold proxy links, unverified profiles and missing live templates for inspection. Recheck originals after relinking.

For CineGabAI grading, follow the [controller](../../docs/color-controller.md) and resume from `./cinegabai SLUG color status`. Record each pass or hold. Never skip balance, exposure or independent review.

Use [primary controls](references/primary-controls.md) for every grade. Set anchor exposure first. Compare unchanged, Primaries Offset and Linear Gain per shot using [shot trials](references/shot-trials.md). Scan full-length proofs for RGB channel clipping before accepting either method. Hold without credible neutrals. Verify saturation, fill direction and regional vectors. Check HDR Global space before changing stops. Preserve subject detail and verify matches through motion before and after styling. CDL probes require a separate reason.

In CineGabAI use the current creative packet or follow [default personalization](../../agent.md#default-personalization) for standalone work. Ask for the intended lighting and palette if unclear. Keep blind review independent. Treat approved color measurements as reference ranges specific to the footage. Validate the current subject and light before choosing any adjustments.

Default to [scene-referred DaVinci Wide Gamut / Intermediate](references/pipeline.md#scene-referred-grade). Start every grade with the [default camera and scope workflow](references/pipeline.md). Detect each original, verify its transform path and stop on conflicting evidence. Use the local CST writer only within authorized lab scope.

[Record scope readings](references/grade.md#required-scope-readings) by default before and after each pass. Require numeric waveform levels for exposure, RGB parade values on credible neutrals for white balance and vectorscope hue and chroma for skin. Mark missing evidence unverified. Use [single-pass validation](references/pipeline.md#single-pass-validation) for saved stages and content-verified rechecks for revisions. Keep immediate scope checks between live changes.


Read [scope_review and curve trials](../../docs/grading-intelligence.md) at every checkpoint. Record curve_goal and curve_reason per shot. Choose preserve when warranted. Require paired scopes, protected skin and a motion check for applied curves. Hold Linear Gain without an isolated Gamma response.

Use [scope interpretation and curve trials](references/scopes-curves.md) to cross-check lighting intent, select a curve and verify protected regions.

Read the existing resolve-post-production skill and its relevant references before Resolve grade work. If unavailable, limit work to a proposed look and shot notes. Keep its recovery, scope and node checks. A timeline duplicate alone may share grades.

For node design, inspection or grade changes, follow [Manage Color page nodes](references/nodes.md). Report the graph path and affected shots before proposing a target.

For multiple shots, default to [shared camera transforms](references/pipeline.md#shared-camera-transforms). Keep camera groups separate from lighting references. Revalidate every affected clip after shared changes.

For mixed-camera edits, [match cameras across cuts](references/grade.md#match-cameras-across-cuts) then [verify a shared creative look](references/grade.md#carry-one-look-across-matched-cameras) with `scripts/camera_match.py`.

Before accepting a reference and after every look, [check the tonal distribution](references/tonal.md). Inspect the 0–10 IRE population, highlight area, texture, separation and roll-off. Reject held anchors. Document intentional exceptions without forcing a black or white point.

Default to the [RGB16 false-color check](references/false-color.md) for exposure and post-look decisions. Measure clean display output after the output CST and any display trims. Bypass the monitor for scopes and exports. Use the [offline check](../../docs/color-controller.md#check-exposure-offline) to compare subject and background regions against the lighting anchor. Check comparable samples through motion. Document silhouette intent, expected light sources and motivated offsets from the image before relaxing a warning. Keep protected detail under review. Hold on invalid evidence or native mismatch.

Before exposure, choose [the detail that carries the shot](references/grade.md#subject-exposure-and-shot-matching). Mark it at both ends, name a lighting anchor and protect important highlights. Check subject differences at match and after styling. Preserve motivated offsets. Never equalize scene medians or impose a universal camera-meter target.

For grading or matching, follow [Grade a sequence in Resolve](references/grade.md). Trace transforms before choosing controls. Group shots by light and flag intentional changes. Compare a representative anchor with each outlier in split screen. Set rough exposure for evaluation, balance color, then refine subject exposure and recheck neutrals before styling. Check the cut in motion.

Before styling, use [Neutral balance and live proof](references/neutral.md). Establish which surfaces are credible neutrals. Test independent patches, faces, shadows and highlight headroom. Hold uncertain matches. Use the guarded Resolve writer only on isolated authorized copies.

When neutral references fail, hold global WB, preserve motivated light and assess face exposure separately. For underexposed faces, follow [Track a face Power Window](references/windows.md) and compare matched renders for spill and drift.

After exposure, [check skin on the vectorscope](references/windows.md#check-skin-on-the-vectorscope) against a matched reference before styling.

For a stronger creative grade, use the [five cumulative trials](references/pipeline.md#stronger-creative-grade). For density, audition scene-linear chroma and density separately inside DWG before the display transform. For an explicitly display-referred SDR finish, retain the [native HSV saturation-only node](references/grade.md#native-hsv-density) and [protected density workflow](references/grade.md#protected-density-workflow). Verify skin, waveform, parade and new channel clipping against the matched control. Hold unsafe shots.

For every moving Power Window, track forward and backward from the reference frame to cover the full edit. Verify both ends and the intervening matte after any transfer. When pushing the look around moving faces, use [tracked native window protection](references/windows.md#tracked-protection-for-stronger-looks). Verify actual matte coverage and scope changes before retaining each shot.

Hand the balanced reference, protected subject and intentional differences to cinematic-look-director. After every LUT, look, strength adjustment or downstream change, require the [post-look check](references/pipeline.md#post-look-check) before approval. Recheck exposure, shadow and highlight detail, white balance, skin, every cut and returning lighting groups. If the look breaks a previously good match, reduce or constrain the look first.

Deliver anchor IDs, visible mismatch, proposed adjustment, scope, recovery evidence and before/after playback verdict. A sampler JPEG is unsuitable for judging final color.

Keep work local and free. Use installed tools and cleared material only. Exclude subscriptions, trials, paid add-ons and uploads. State what remains unverified.

For editorial grading use [color compare](../../docs/color-controller.md#editorial-color-consistency) before sequence approval. Bind both look batch files, review every lighting return and document occluded skin patches.

For mixed lighting, marked body regions and bounded regrade trials follow [offline grading acceptance](../../docs/color-controller.md#offline-grading-acceptance). Treat shadow bias as a question. Keep unverified HLG outside SDR templates.

For [cross-camera acceptance](../../docs/color-controller.md#lighting-context-repeated-marks-and-correction-timing) confirm shared light and action, repeat surface marks, inspect outliers and verify the correction through motion.

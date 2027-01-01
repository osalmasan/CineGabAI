# Automatic tracking escalation

Use this route for precise moving-subject isolation in an authorized working copy. For a broad lighting adjustment keep a soft Power Window. Deliberate feather falloff belongs outside the protected background labels.

Follow [Resolve editions](resolve-editions.md) first. On Free or Portable, pass a separately prepared corrected tracked Color window as `window_version`. A failed original window selects this alternative and repeats the same checks. Without one, hold and prepare manual polygon corrections. Studio-only repairs and Magic Mask instructions below apply only when the active policy allows them.

## Prepare independent evidence

- Check project, timeline, clip, source range, grade path, frame rate and locks under the live claim. Use local Color versions. Confirm both Power Windows and Tracking on the intended node. Copying a grade can omit its motion.
- On a diagnostic copy render an aligned neutral control and apply full desaturation to the isolated region only. Keep all other controls fixed. Render each distinct state once per guarded review. Check dimensions, timestamps and source frame alignment. Do not apply this metric to arbitrary grades, already monochrome media or cuts.
- From clean frames mark subject cores 255, protected background 0 and uncertain pixels 128 in independent masks. Follow the moving subject on every frame. Use separate face and torso regions plus a wide protected region. Exclude ambiguous highlights, similar colors and edges. Require at least 16 chromatic pixels per class. Keep the same crop coordinate system over time. Choose tolerances from subject scale before evaluation.
- Prepare a separate, matched Magic Mask version only when needed. A failed window justifies complex isolation. If none exists, use the hold from the helper to seed and solve a local version in Color, return to the window and retry. Never assume scripts can place subject clicks. Verify the whole tracking bar. Never change a protected grade.

## Run inside the guarded operator

Use Python 3.12 with NumPy and PyAV. Create one ShotProbe per contiguous shot and fixed scoring policy. Supply a clean shot, its source dependencies, a live revision function and a guarded renderer. The renderer receives a timeline-relative schedule with an exclusive end and returns an exact shot movie starting at time zero. For a longer clean control set clean_start to the first matching frame. Label functions receive a zero-based shot index and clean RGB8 crop. They must return independent labels in crop coordinates.

```python
import numpy as np
from roto import adaptive_isolation
from resolve_workflow import ShotProbe

probe = ShotProbe(
    start=first, count=n, size=(width, height), fps=fps, clean=control,
    dependencies=[source, label_file], revision=live_revision,
    guard=guard, render=render_current_version,
    regions={
        "face": (face_slice, face_labels, dict(tolerance_px=face_limit)),
        "body": (body_slice, body_labels, dict(tolerance_px=body_limit)),
        "background": (np.s_[:, :], wide_labels,
                       dict(tolerance_px=wide_limit, spill_limit=.001, flash_limit=.005)),
    },
)
result = adaptive_isolation(clip, probe, guard=guard, mask_version=prepared_name,
                            node=node_index, repairs=toggle_repairs)
```

Each fresh pair feeds all regions and the temporal test in one pass. On hosts with at least four cores and 4 GiB available, ShotProbe overlaps one temporal update with regional scoring and decode. Label callbacks must treat the shared RGB arrays as read-only. With less memory or an unknown budget it scores serially. Errors in either path stop verification. The probe reuses completed reports only in memory, including adverse findings. The guard runs even on a hit. Make live_revision return a JSON-compatible snapshot of timeline and shot IDs, source range, active version, node settings, solve generation, repairs and label revision. File signatures check path, identity, size and modification time. Increment the generation after strokes, retracking or changes invisible to readback. If uncertain, discard the probe. Rebuild after handoff, changes to scoring or manual edits. Always verify the final creative render separately.

The guard must verify ownership, working-copy identity and exact clip before edits. Omit repairs when unnecessary. Otherwise start with disabled source-linked corrections. The callback enables only those isolated corrections on True and disables them on False, verifying every readback. Stop on a lost claim or changed view, inspect the active version and recover before resuming.

The probe counts a pixel as affected when its RGB range drops by more than half. Default regional limits are 5% spill, 15% missed subject or a user-supplied relative centroid drift in pixels over three consecutive frames. The centroid measures the change in offset from the first frame, so verify that frame visually. A single 25% miss or spill also flags a failure. The temporal check flags more than 0.2% of the picture gaining or losing isolation between agreeing neighbors. Fast motion can also trigger it. Inspect flagged frames against the source.

A passing window stays active. On failure the helper loads the prepared local mask, checks node tools and verifies that state. Failed or mismatched evidence triggers restoration when the claim and version still match. Keep delivery on hold after rollback. Fix local failures with corrective strokes or same-frame source-linked corrections on a dedicated track. Never insert a baked proof. Repeat the probe, restore intended grading controls on the working grade, reopen and verify the chosen tools and final playback separately.

## Moving crops in Fusion

Use [adaptive_mask.py](../adaptive_mask.py) for a moving subject when a window or ordinary matte loses detail. Keep the Color version workflow above for grading. This path needs NumPy and OpenCV for analysis. Creating a Magic Mask branch needs a live Studio session. No third-party macro or network service is required.

1. Under the operator claim, confirm the timeline, fresh composition, source dimensions, frame range and time mapping. Use a source-linked MediaIn1 with square pixels and no prior spatial transform. Decode consecutive gray previews at a common integer reduction. Supply a textured anchor inside the subject and a box enclosing hair, equipment and extended limbs. Both boxes use top-left pixel coordinates and width and height.
2. Use the live edition policy. The helper follows reversible point motion, clamps the padded box and chooses one even canvas per shot. Its pixel budget bounds image area, not GPU memory. Lower the budget on constrained hardware. A lost anchor requires a split and a new reference. Check for gradual drift and limb clipping even on successful solves.
3. Build on an authorized fresh copy. Seed the returned mask on the first frame using the projected source positions. Inspect and track the active Fusion clip through the full range. Recheck wiring after seeding and after reopening. Connect the restored alpha to the intended effect mask and retain the original RGB path.

```python
from resolve_edition import detect
from adaptive_mask import follow, native_crop, check_crop, verify, select

plan = follow(gray_frames, anchor, subject, scale=3, budget=2_073_600)
with detect(mode=project_mode, resolve=resolve).active():
    guard()
    mask, restored = native_crop(comp, plan, start=first)
    uv = plan.project(0, (source_x, source_height - source_y))
    # Seed using Fusion's bottom-left normalized coordinates and track.
    guard()
    check_crop(comp, plan, first)
```

### Selecting a verified candidate

Call `select(apply, probe, restore)` inside the same edition context. These are guarded operator callbacks. Prepare each candidate on demand, preserve the original and make restore safe after a partially applied change. The order is Power Window, Magic Mask, Adaptive Magic Mask, then Fusion Polygon. Free and Portable skip both Magic Mask options. A passing candidate stays active. A mismatched reference, unavailable candidate or exhausted set restores the original and raises. No automated substitution for unfitted paths or unseeded masks.

```python
def probe():
    guard()
    return verify(read_pair, frame_revisions(), cache, source=source_identity,
                  method=active_method_revision(), tolerance=drift_px,
                  parts=critical_details)

with detect(mode=project_mode, resolve=resolve).active():
    result = select(apply, probe, restore)
```

- Supply an empty dict as the initial per-shot cache. Bind source identity to content, exact range and retime. Include method, seed, global settings and canvas in the method revision. Frame keys must change with paths, labels and matte edits. For propagated changes invalidate through the next independent anchor. With uncertain dependencies clear the cache. Local changes reread the changed frame and both neighbors. This reuses packed mask evidence in memory. Resolve manages its own tracking cache.
- `read_pair(i)` returns matching 2D uint8 alpha and independent labels at output resolution. Use 255 for subject, 0 for protected background and 128 elsewhere. Label both classes in every frame. Use a stable region and distribution for centroid checks. Optional parts such as `{35: {"wrist": (x, y, w, h)}}` are fully visible foreground rectangles in probe coordinates. Score accessories and occlusions separately. Avoid guessing through hidden areas.
- The gate reports first failures and frame scores for relative drift, spill, missing foreground, local detail and brief alpha gains or losses. Real motion can trigger warnings. Inspect each flagged frame with neighboring frames and the source. Always validate a fresh full export for delivery, including decoded timestamps and sound.

## Quality-first refinement

Use [mask_refinement.py](../mask_refinement.py) after a verified Studio probe. Use a fresh copy and keep the simple passing window for broad adjustments. Standard Magic Mask is the fallback for difficult silhouettes when it has stronger evidence. A low score for every option means stop for a correction. Free and Portable continue with tracked windows and editable polygons.

1. Track the main feature with `follow`. Mark independent textured patches on visible wrists, bags or similar details. `protect` follows each patch using forward and reverse feature checks. Split on occlusion or conflicting motion. Inspect the tracks before treating their small cores as foreground. They cannot identify an unseen object or infer a hidden limb.
2. For turns or independently moving limbs, use `group_plan(frame, subject, tracks, scale=scale)`. Supply a preview subject box (x, y, width, height) and three or more reliable (x, y) points in stable order per frame, all measured from the top left. Median displacement guides the crop while all tracked details constrain its bounds. Re-anchor after a lost point. For a single main track use `plan_shot` for a velocity lead, padded bounds that include the protected points, and a constant quality-first canvas within the pixel budget. Use square pixels. A preview pixel at (x,y) maps to source bottom-left coordinates (scale*x, source_height-scale*y). Clamp edge positions to valid pixels. Keep all seeds at the same source positions for comparisons.
3. Build or load the candidate with `native_crop`, seed the mapped subject and track. Keep a native standard branch and the first adaptive pass. Verify input, output and all inverse offsets after seeding and again after reopening. A higher-resolution retry is a new solve on the same geometry.
4. Supply independent labels to `adaptive_mask.verify` on every candidate. Never reuse the correction cores as test labels. Use identical source, range and limits. A turn can shift the silhouette centroid relative to sparse labels. For these shots pass the same independent `outlines` to every candidate, one `((y1,left1,right1),(y2,left2,right2),(x,top))` per frame in integer matte pixels from the top left. Right edges are exclusive. Mark two distinct rows through head and torso and a column through the crown. Check interpolated references against the source before scoring. The worst absolute edge error across five measurements replaces drift, with signed residuals and centroid motion retained for diagnosis. Missing intersections fail. Without contours the original centroid test applies. With OpenCV, enable `inspect_islands=True` and compare `detached_pixels` across matched frames. Inspect increases before accepting a higher score. Pixels outside the largest connected region may be spill or valid occluded details, so never delete them automatically. Inspect hand gaps, hair, holes, adjacent people and stray background islands at normal speed.
5. Use `assess` to test a second pass on confirmed cores, align adjacent mattes by translation and suppress edge changes where neighbors agree. Compare with raw evidence. True motion can resemble flicker. Reject smoothing that obscures detail or increases chatter. These alpha diagnostics are offline. Reproduce any accepted corrections with editable controls and recheck them before delivery.

```python
from mask_refinement import protect, plan_shot, assess, activate

# Gray frames, offsets and protected rectangles use the diagnostic resolution.
cores = protect(gray_frames, visible_patch_boxes)
marks = {
    i: [(int((x + w/2)*scale), source_height-int((y + h/2)*scale))
        for x, y, w, h in boxes]
    for i, boxes in cores.items()
}
plan = plan_shot(base_plan, marks, budget=pixel_budget)
offsets = [(x/scale, -y/scale) for x,y,w,h in plan.boxes]
with detect(mode=project_mode, resolve=resolve).active():
    decision = assess(plan, standard_report, prepare, score, cores, offsets,
                      private_cache, shot_revision, frame_revisions)
    if decision["winner"]:
        activate(decision, apply_native, recheck_native, restore)
```

`prepare(plan)` lazily returns an indexed alpha8 reader for a guarded native candidate. `score(masks)` returns a full verification report. Guard each live callback. `apply_native(name)` selects the verified standard, adaptive or escalated branch. `recheck_native()` must return True after fresh matched verification or activation rolls back. The score is one minus the worst measured fraction of a limit, clamped at zero. Any failed check scores zero. This is a safety margin, not a probability. Below 0.70 by default, try one larger canvas up to the retry budget. Exact ties favor standard. Compare output against the raw pass before accepting refinements.

The private EXR cache requires PyAV with the EXR codec. Keep a single writer per folder. Bind shot_revision to content, range, retiming, seed, model, method, software revision and global controls. Change frame revisions for every propagated change, including through the next independent anchor. A local change replaces its frame and both neighboring EXRs. Each temporal window can read two further source frames in total. Use a new identity for uncertain dependencies. This cache accelerates repeated diagnostics and consumes disk space. It never replaces the live Fusion graph or Resolve's native tracking cache.

### Correcting a moving matte

Use [matte_quality.py](../matte_quality.py) on a copy with OpenCV and NumPy. Keep the original branch, source, audio and comparison annotations fixed. Before editing, inspect the source at full resolution to identify who owns crossing hands and separated accessories. An uncertain patch is unscored. Detached pixels alone cannot establish spill.

1. Mark independent background, visible subject and unknown pixels as 0, 255 and 128 respectively. Reserve separate annotations for testing. Follow a textured background detail with `exclusions(gray_frames, {0: (x, y)}, radius=12)`. Inspect the path against the source. Use `exclusion_labels(labels, path, {0}, radius=3)` to mark only the confirmed core. A foreground crossing suspends labelling until the next anchor. A lost point yields None until an explicit re-anchor. Mark occluded frames unknown, withhold foreground anchors and split the shot at crossings.
2. Call `inspect(alpha, labels)` on alpha8. It classifies connected regions by overlap, protects subject hits, counts confirmed lost or spilled pixels and proposes interior points only on labelled errors. Never remove a whole component based on a single hit.
3. In Studio, use `correction_keys(mattes, labels, anchors, crops)` with a mapping of reviewed frame indices to foreground points. Coordinates and per-frame xywh crop boxes use the same top-left matte pixel grid. Each returned value is a Fusion MagicMaskStrokes setting for that frame. Put it on a fresh stroke spline with the selected frame as reference, run the required tracking directions and verify both signs in the exported composition. Recheck the full range after a correction. Retain the prior take if a correction makes another area worse.
4. Run `stabilize(mattes, labels, offsets)` for offline diagnosis. Supply subject displacement in matte pixels per frame and None for lost tracks. It compares aligned neighbours, repairs confirmed single-frame errors and gently smooths compatible partial-alpha edges. Do not use this translation model through perspective changes. Reproduce accepted changes with native strokes, a feathered holdout or an animated Polygon and render the native result again.
5. Pass independent `adaptive_mask.verify(..., inspect_islands=True)` reports to `select_native(baseline, candidates)`. Use standard, cvt, adaptive or polygon as candidate keys. Only include tested native options available to this installation. A missing winner means retain the original and check the rejection reasons. Never override the decision for speed. Review ambiguous islands, hair, arm gaps and accessories visually even after a pass. Use editable polygons on Free and Portable.


### Selective contour protection

Try `matte_quality.contour_policy(reference, raw, region, score, trial, occluded=flags)` before a second Studio solve. Use matched alpha8 sequences from the approved version and the fresh corrected solve. Mark a top-left integer xywh region around the affected contour with space for feather and codec variation. Keep independently labelled checks outside it. Without an approved reference, stop for review or establish a baseline first.

- Supply a scoring callback using `adaptive_mask.verify` with independent labels, the same frame keys and limits, contour probes and `inspect_islands=True`. Use separate caches or unique method revisions for each candidate.
- A passing direct solve skips the trial. For a regression on a visible contour, the lazy trial callback should render just the affected clip on a scratch composition. Prepare a MatteControl named LocalContour and RectangleMask named ContourWindow. Use `bind_local(comp, canvas, preview, box, blur, low, high, feather, guard)` with width-height pairs and the tighter window in preview pixels. It connects RestoreFrame and sets editable controls. Fit the window to the motion and check the feather stays inside the evaluation region. Feed the output to the proof and actual subject mask. Do not apply smoothing to the RGB plate.
- A local pass requires the same quality gate plus at most 1% binary disagreement relative to the approved foreground area and no more than 15% growth in partial-alpha count in any frame. Check outside changes at an eight-code-value tolerance. Inspect hair and edge detail visually. If accepted, verify the active downstream connections, repeat `bind_local` with `verify_only=True` after reopening and compare playback. Preserve the original on failure.
- If the region is occluded during a regression or the trial fails, keep the shot on hold until the guard passes the independent check below. Free and Portable retain editable polygons.

For the guard route, preserve the original solution in a second native Magic Mask named `ContourGuard`. Feed both masks directly from `MaskCanvas`. Prepare a Dissolve named `ProtectedContour` and a feathered RectangleMask named `UpperRegion` at the crop resolution. Fit it to the contour to preserve. On a guarded Studio copy, `bind_guard(comp, first, last, guard)` connects the two solved branches and region before ReturnSize. Recheck `adaptive_mask.check_crop(comp, plan, protected=True)` after reopening. Check the seam and both motion paths on playback. Log the extra solve separately.

### Visible contours and independent fallback

Before inspecting the candidate, label the original source at the review resolution. Reserve a second set of foreground and background patches for the guard. Keep occluders, fixtures and gaps as explicit background. Use 128 for genuinely unknown pixels. Freeze these labels and use fresh cache revisions for each pass.

- For each visible accessory or limb, call `adaptive_mask.track_part(gray_frames, "strap", anchors)` separately. Supply frame-indexed source boxes in top-left pixel coordinates, starting at zero. Mark hidden intervals with a None anchor and re-anchor on reappearance. Split on lost or conflicting motion. Merge paths by frame and name into `parts`. Only include objects whose ownership is clear.
- Use `source_edge(gray, axis, line, seed, radius, contrast)` on source luminance to refine a moving landmark. Positive contrast looks for brightening, negative for darkening. Check the selected edge on the source. Re-anchor weak or ambiguous edges. Never snap a reference to the candidate.
- Pass `cuts` instead of `outlines` to `adaptive_mask.verify`. Each frame needs at least three visible endpoints on two distinct scans. A scan is `(axis, line, start, stop, low, high)`. For x, line is y and the interval is [start, stop). For y, swap axes. The high landmark is exclusive. Split around an obstruction and use None for its hidden endpoints. A missing visible span fails. Hold when there is too little evidence.
- Seed every legitimate disconnected region with independent foreground patches. The visible check reports supported secondary area separately from unconfirmed pixels. Inspect unconfirmed islands, internal holes and spill on playback. A seed cannot certify an entire boundary.
- Pass `recheck=lambda: score_reserved(guard_render)` to `matte_quality.contour_policy`, using the actual full guard as reference. For a separately rendered fallback use `verify_guard(primary_guard_report, recheck)`. Both reports must pass the confidence floor on the same source and exact matte with matching limits and different labels every frame. A digest can detect reuse but cannot establish independent authorship. Preserve the prior edit on hold. Never count a requested guard as an accepted mask.

Measure alarms against blinded reviewer decisions on the same render. Report false positives over reviewer-clean samples and misses over known defects. Exclude uncertain labels explicitly. Keep exploratory probes separate and inspect their placements on the unmasked source before trusting them.

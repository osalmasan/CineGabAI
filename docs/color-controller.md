# Color Pipeline Controller

Use the controller for standalone grading and the finish phase of an edit. It records observations and decisions outside Git. It never opens an editor, measures native scopes, approves a live operation or changes a grade. A plan-only journal stops before finishing.

Use [scope and curve intelligence](grading-intelligence.md) on every grade. Check the latest scope review before continuing, including when preserving a clean shot.

## Resume before grading

Run `./cinegabai coast color status` using your actual slug. A new standalone grade uses a fresh slug without an existing film journal. An edit uses its current journal at finish. Read the returned revision and version before every change. For example, `standalone:0` means a new standalone grade and `0:0` means a new grade in revision zero. Every successful write increments version. A stale writer must reload and reconcile. Keep inputs and reports in a private project directory.

```sh
./cinegabai coast color status
./cinegabai coast color init inventory.json --at standalone:0
./cinegabai coast color record camera.json --at standalone:1
```

Inventory contains the complete locked picture in edit order. Use unique shot occurrence IDs, inclusive frame counts, a shared transform key in camera, and one anchor within each lighting group. Each appearance of a returning location belongs to the appropriate group. Include a skin field even when faces are absent.

```json
{"timeline":"cut-v1","operator":"colorist","clips":[
  {"id":"A","frames":72,"camera":"main-log","group":"pier","anchor":"A","skin":true},
  {"id":"B","frames":48,"camera":"phone","group":"pier","anchor":"A","skin":false}
]}
```

A camera record might read as follows. Substitute verified values throughout.

```json
{"clip":"A","stage":"camera","actor":"colorist","profile":"S-Log3 / S-Gamut3.Cine","transform":"verified camera input to DWG Intermediate, SDR output","verdict":"pass","note":"Original metadata and input assignment agree"}
```

Use the dashboard's next clip and stage. Each row has its verified stages, corrections and blockers. The film's `next` packet includes a compact summary. All records require clip, stage, actor, verdict and a meaningful note. Use the inventory operator until independent QC. Use verdict `hold` with a reason when evidence is missing or unsafe. A hold keeps the same stage open. Submit a fresh pass for that stage once resolved.

## Primary control evidence

Use [shot trials](../skills/resolve-colorist/references/shot-trials.md) at rough, balance, skin, match and post. For an older incomplete journal, preserve a backup before resetting the anchor to rough to collect the new evidence.

Follow [primary controls](../skills/resolve-colorist/references/primary-controls.md) for the additional required fields at rough, balance, exposure, match and post. Check each clip's guidance and computed direction in status. Finish the group anchor first at rough, match and post. When resuming an old incomplete journal without subject evidence, reset the lighting anchor to rough and reassess its group. This invalidates dependent approvals. Save existing evidence before resetting.

## Check exposure offline

Use the same clean, post-output frame as the recorded scopes. Render a full-range RGB16 TIFF in Rec.709 Gamma 2.4 with the monitor off. A still export can contain ten-bit values even in a TIFF. Use the RGB 16 bits render codec, verify range and output path, then check the [calibration instructions](../skills/resolve-colorist/references/false-color.md). Never apply the SDR guide directly to log, HDR or intermediate signal values.

Save a frame description as `frame.json`. Use your actual clip ID, clip-relative frame, lighting anchor ID and pixel rectangles. Example values are illustrative.

```json
{
  "clip":"A", "frame":12, "anchor":"A",
  "tiff":"/path/to/clean.tif", "rec709_g24":true,
  "regions":{"subject":[936,580,20,20],"background":[1050,125,100,100],"protected":[120,80,180,90]},
  "anchor_pct":36, "offset_pct":0
}
```

Run `./cinegabai coast color check frame.json`. This reads files locally without changing the journal. Use the offline analysis environment from [setup](setup.md). Coordinates are integer top-left x, y, width and height. Use comparable subject patches under matching light. Add named rectangles for face, neck, arms or scenery as needed. Supply a measured subject median in encoded percent as `anchor_pct` and an intentional lighting difference in percentage points as `offset_pct`. The comparison uses the subject median minus that adjusted target. Sample both ends, motion, occlusions and changes of light. Retain the representative frame and summarize the additional samples in the review.

Read the [supplemental scopes](../skills/resolve-colorist/references/scopes-curves.md) for each sample. These render estimates leave the exposure decision unchanged.

The result separates raw region counts, informational `observations` and actionable `reasons`. The monitoring palette and the zero-miss native comparison stay the same. These triage thresholds are conservative editorial defaults for SDR. They do not establish correct exposure or prove clipping.

- **preserve** means the marked subject fits its lighting reference and no review limit was exceeded. Small speculars and bright skies can remain visible in the observations. Confirm the clean scopes and motion.
- **review** calls for a decision. Verify the marked detail, reference and tracking first. If the subject alone falls below the intended level, audition a local lift. For changing exposure, check a turn or changing shade in motion before smoothing. When the look caused the change, constrain the look first.
- **hold** blocks a failed native comparison. Invalid inputs and control mismatches stop the check. Re-export suspect frames to new paths and verify repeatability. No automatic grading or live retries occur.

### Distinguish motivated light from a problem

Start with the original boxes and a measured reference. An anchor derived from the shot itself checks consistency only. For an absolute adjustment compare with an approved, similarly lit subject. Keep the unmodified check alongside any reinterpretation. Never set an offset from the observed error just to clear a review.

- Use `offset_pct` for a documented change in light. The ordinary tolerance is three percentage points either side of the adjusted anchor.
- Set `"silhouette": true` only for an intended silhouette. Mark the surrounding background if possible. The wider six-point tolerance requires the subject and target to be at most 15% luma and the background median (or frame median if unmarked) at least 20 points brighter. Otherwise check separation. Lost shadow detail still triggers review.
- Mark an expected bright window or practical lamp as `regions.light_source` only when its internal detail is expendable. Limit the rectangle to a quarter of the image. Only its contribution to whole-frame highlight checks is discounted. The raw counts, native comparisons and overlapping subject and protected checks stay active. If the window view matters, keep it `protected`.
- Review more than 1% near black (≤0.5% luma), at least 0.1% near white (≥99.5%), 1% solid red or 10% red. For a protected detail, blended red alone is informational. The solid red and endpoint checks still apply. A channel at maximum triggers review at 0.1% of the frame or 1% of a marked patch. A small bright reflection by itself is insufficient reason to darken the shot.

### Check a moving shot

Optionally add a `samples` list to the frame description. Each entry is another complete frame description with its own clean TIFF, unique clip-relative `frame`, current region coordinates and any control or reference files. Use one clip, anchor ID and anchor value throughout. Check the same subject feature in every sample. The primary frame remains the one paired with the journal scopes.

Run the same `color check` command. The top-level region counts describe the primary frame. Inspect `samples` for every frame including the primary. The most restrictive decision wins. A span over six points between the lowest and highest subject residuals after lighting offsets adds `subject_continuity`. This is a cue to watch the transition. Sparse samples cannot establish flicker or identify a camera fault. Changing any recorded sample file invalidates the evidence.

For each `exposure` and `post` pass, put the frame description in `exposure_check`. The controller remeasures it, verifies clip, frame and anchor IDs, records file hashes and invalidates changed evidence. Supply `exposure_review` explaining the decision if flagged. Always use the current stage's output. When the calibrated path is unavailable, document the reason in `exposure_exception` instead and supply the usual scope evidence. The dashboard labels this fallback `scope_only`. Never use an exception to dismiss a failed comparison. Existing completed records remain readable.

## Checks in order

| Stage | Evidence required for a pass |
|---|---|
| camera | Source profile and transform path. Investigate conflicts first. |
| cst | Verify normalization and absence of duplicate transforms. Record correction. |
| baseline | Record scopes on the normalized picture before changes. |
| rough | Record correction and scopes after initial exposure. |
| balance | Record correction and scopes. Validate white balance against a credible neutral. |
| exposure | Record correction and scopes. Recheck black floor, highlight detail, subject level and neutrals. |
| skin | Record correction and scopes. Inspect faces, window tracking and spill where applicable. Explain no-face cases. |
| match | After all skin checks, match each anchor first. Supply anchor, report and scopes. |
| technical | Set balance_verified, exposure_verified, subject_verified and match_verified to true only after verification. All shots must pass before styling. |
| look | Name the creative intent and strength in the note. Record correction, including a deliberately preserved clean image. |
| post | After all look decisions, compare the look with the matched control. Supply report and scopes. |
| qc | Once all post checks pass, a separate reviewer supplies actor, note, motion, detail and continuity. All three checks must be true. |

**Correction** is `adjusted` or `preserved`. Explain what changed or why the existing result was retained. Preserve motivated lighting. For sample structure only, an exposure record could look like this.

```json
{"clip":"A","stage":"exposure","exposure_check":{"clip":"A","frame":12,"anchor":"A","tiff":"/path/to/clean.tif","rec709_g24":true,"regions":{"subject":[936,580,20,20]},"anchor_pct":36},"exposure_review":"Sky texture retained on the clean waveform and image","actor":"colorist","verdict":"pass","note":"Sky detail retained, face separates from background","correction":"adjusted","source":"render","frame":12,"waveform":[5,49,93],"black":0.002,"clipped":0.001,"neutral":"gray card beside subject","rgb":[48,49,48],"skin":[124,0.12]}
```

Use clip-relative frame numbers from zero. Record low, median and high waveform readings on a 0–100 SDR scale, RGB patch levels on that scale and black and clipped fractions from 0–1. For decoded proofs use the analyzer's P01/P50/P99. Skin uses hue in degrees from positive Cb, normalized to 0–360, and chroma radius from 0–1. Only mark source `native` for observed native scope readings. Render estimates use `render`. Never invent missing measurements.

A low reading above 10 or an endpoint fraction above 0.01 requires a specific tonal_review explanation. These are review triggers. Preserve intentional haze, deep silhouettes and specular highlights when supported by the image. If no reliable neutral exists, omit rgb, set wb to `hold`, provide neutral_exception and preserve global balance. An unresolved batch neutral hold still blocks approval. Return to the [scope workflow](../skills/resolve-colorist/references/grade.md) for patch selection and technical decisions.

## Batch reports

Follow the [camera and scope workflow](../skills/resolve-colorist/references/pipeline.md) to prepare aligned video-range Rec.709 proofs and marks. Use the exact IDs, frame counts and scene names from the inventory. Mark confirmed neutrals on multiple frames and identify exposure references, skin and lighting anchors. Use a fresh report path per version. With the media environment active, run from the checkout.

```sh
pipeline=skills/resolve-colorist/scripts/pipeline.py
python "$pipeline" check --batch match corrected.mov matched.mov marks.json > match.json
python "$pipeline" check --batch look matched.mov styled.mov marks.json > post.json
```

Record each stage separately. For a rendered match or post, provide source, frame, neutral description and report filename. Choose a frame with the required neutral and skin patches. The controller imports numeric measurements from the report. A native reading remains separate and requires the full numeric fields. Both routes require passing batch reports. Do not relabel an estimate. Regenerate older look reports to include the video hash.

```json
{"clip":"A","stage":"match","actor":"colorist","verdict":"pass","anchor":"A","source":"render","frame":12,"neutral":"gray card","report":"match.json","note":"Checked against the returning pier shot"}
```

## Review, recovery and final playback

Give a separate reviewer the local proof and neutral shot IDs. Use the [shared review slots](queue.md) when available. Record their actual evidence. If no independent reviewer is available, keep QC on hold. The controller checks distinct actor labels and attestations. It cannot authenticate a person's identity, observe playback or detect unreported editor changes.

If a correction changes, run `./cinegabai coast color reset reset.json --at REVISION:VERSION` with a record such as `{"clip":"A","stage":"balance","note":"Replaced invalid neutral"}`. This clears that stage onward and withdraws sequence approval. Resetting a lighting anchor through match also reopens dependent matches. For a shared camera or CST change include `"shared":true`. Reset all other affected shots for a shared creative change. A changed report blocks further recording until affected shots are reset. Keep old evidence files intact. Use a new edit revision or standalone slug for changed inventory.

For final signoff run `./cinegabai coast color sequence playback.json --at REVISION:VERSION`. Supply the actual full proof used for the post-look report, ordered IDs, total frames and every zero-based cut boundary. Check returning lighting groups, full motion and saved/reloaded output. For the sample inventory the shape is

```json
{"actor":"independent-reviewer","verdict":"pass","order":["A","B"],"frames":120,"cuts":[72],"proof":"styled.mov","playback":true,"returns":true,"reload":true,"note":"Inspected the cut at frame 72 and checked the reopened grade"}
```

Only ready grades may leave finish. Review approval and delivery recheck the saved reports and playback proof. Keep them through delivery. A revised edit starts fresh grading evidence. The [main journal](../travel_agent.py) still requires its separate audiovisual review. After an interruption, check status again. A crash during an external operation requires inspecting that operation before retrying.

## Editorial color consistency

For editorial journals use the exact story shot IDs, frame counts and order. The controller checks the current source stamps and fingerprints the story and transition plan. Build a fresh revision when the edit changes. Older editorial inventories without the lock require fresh evidence. Standalone journals keep their existing workflow.

Run the look batch again to bind both files. Keep its input as the balanced reference and its output as the graded proof. Use confirmed display SDR with video-range BT.709 primaries, matrix and transfer tags. Check capture interpretation separately. Tags alone cannot confirm a camera transform or monitor calibration.

Use the media environment for compare and sequence. Start from the existing sequence record and add these fields, replacing the example with measured evidence.

```json
{
  "reference":"/private/matched.mov",
  "proof":"/private/graded.mov",
  "look":"harbor-v2",
  "aligned":true,
  "intent":{
    "A":{"validated":true,"skin":{"0":[140,51,149,59]},"occluded":{"1":"hand crosses cheek"}},
    "B":{"offset":[3,0,-3],"reason":"approved warm change under a practical light"}
  },
  "cut_reviews":{"72":"Verified daylight entrance and retained the natural change"}
}
```

```sh
travel_python cinegabai.py coast color compare sequence.json
travel_python cinegabai.py coast color sequence sequence.json --at 0:41
```

Use your current revision and version. Compare is read-only. Sequence repeats the analysis before accepting a pass. For already aligned controls both inputs must contain identical transition geometry. Otherwise omit aligned and the checker applies the approved push or slide to the reference. A dissolve or custom graph requires an aligned control. Unresolved intervals block approval. Keep separate independent transition evidence.

Skin boxes use zero-based clip-local frames and left, top, exclusive right and bottom on a 320 × 180 image. Supply reviewed tracking for each visible frame and document individual occlusions. Verify that the patch follows the same person through changes in pose and light. No visible sample, missing tracking or invalid patches require review. Set skin false only for shots without relevant skin. The optional color_consistency.protect helper gently limits a normalized RGB treatment on neutrals and warm hues. A hue key alone cannot verify a face.

Declare motivated RGB offsets in 8-bit display code values before comparing. Never infer an excuse from an observed mismatch. Compare reports source-relative residuals, alignment gaps, skin issues, lighting groups to recheck and the first corrective stage. Four-frame windows check within-shot changes. Differences exceeding five mean codes or eight codes of channel spread against the lighting anchor trigger review. Large absolute luma changes across a cut also require notes keyed by record frame even when the grade preserved the original change. Use the existing reset command for the affected stage and check the whole lighting group and final file again.

Scan only the approved proof for that journal revision. Keep options in separate audition runs. After blind impressions include technical_notes.color in the independent verdict. Delivery compares color tags and reduced RGB chroma as well as brightness, timing and audio. Review native waveform, parade, vectorscope and full-resolution playback separately.

## Offline grading acceptance

Use a matched limited BT.709 reference and the actual proof. The independent critic uses the continuity report's cuts only when the hash and length match the proof. Otherwise the automatic detector still supplies cuts. Check disputed_cuts before interpreting a sudden brightness change. Sustained magenta or green in low-chroma shadows is a review prompt. Foliage, wardrobe and motivated light can cause it. Never use that prompt to authorize global WB.

Use the offline Python environment from setup. Keep filenames and results private.

```sh
travel_python grade_trial.py match camera-a.mov camera-b.mov surfaces.json
travel_python grade_trial.py skin balanced.mov styled.mov marks.json
travel_python grade_trial.py trial balanced.mov styled.mov candidate.mov continuity.json measurements.json
travel_python playback.py candidate.mov 30 360 approved.mov --sdr
```

For matching, supply a JSON array of two marks with different camera IDs. Each needs camera, light, subject, frame and box. Mark the same material under the same light on both normalized proofs. A mismatch or clipped reference holds the comparison. Read the sample-minus-anchor RGB difference in display codes. Recheck the surfaces before correcting. No camera-wide correction is inferred from a single patch.

For skin, use a frame-indexed map of directly validated marks, for example
`{"150":[{"region":"arm","validated":true,"box":[20,42,40,62]}]}`.
Use face, neck, arm or hand, with zero-based frames and left, top, exclusive right and bottom pixels. Check motion and occlusions separately. The automatic below-face candidate can include clothing. It cannot establish anatomy.

For a trial, export the continuity object from the color journal and the corresponding proof's measurements object from independent review with source comparison. Require identical cadence, raster, complete alignment and locked boundaries. Confirm the proposed changes are unwanted. The command writes one separate MOV through local FFmpeg with libx264 and h264_metadata. It estimates exposure and channel offsets from the aligned frames and restores lost chroma on affected intervals. Local face detections trigger a pixel difference check over the frame, not a tracked matte. Other intentionally muted areas could change. No edits are written back. Hold any remaining or new defect. Even a clear recheck requires fresh independent review, an approved reference, export checks and actual playback. Use the real frame rate and length for playback. The example assumes 30 fps and 360 frames.

### Lighting context, repeated marks and correction timing

For intentional colored lighting, set the clip's entry in the continuity intent map to e.g. `{"lighting_bias":"green","reason":"Visible green practical illuminating the set"}`. Use green or magenta only. On a hash-matched proof this can suppress an existing shadow tint for that shot. A broad new source-relative tint can still trigger review. The shadow check looks for spatial coverage across both axes, so localized color such as foliage gets less weight. This cannot certify white balance or identify the object.

To test two real cameras, normalize both to limited BT.709, identify a common light and align by shared action. Confirm the same material is visible at each marked instant. Supply the match command a list of pairs, each containing one mark per camera. For example, one pair is
`[{"camera":"A","frame":12,"light":"overcast","subject":"roof","box":[20,10,40,26]},{"camera":"B","frame":24,"light":"overcast","subject":"roof","box":[60,32,90,56]}]`.
Repeat for at least three distinct surfaces at each of at least three corresponding instants. Use the same camera order throughout. A hold requires rechecking alignment, clipping, occlusion or missing marks. Review the per-surface deltas. When coherent is false, avoid a single camera-wide trim. A single pair still gives a spot reading only.

Trials now decode a small display sample per frame in a separate pass when exposure or balance changes are present. The five-sample median filter works within each event. The exposure reference uses up to eight frames before the first change within the shot. Check affected boundaries against the intended grade and review real-time motion before delivery.

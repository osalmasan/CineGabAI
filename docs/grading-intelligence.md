# Scope and curve intelligence

Use this workflow on every grading project, including a clean finish. The shared controller reads evidence, proposes a curve for an explicit goal and measures trials. It never opens Resolve, changes a grade or approves a look.

## Read the shot

1. Establish camera, transforms, output, lighting intent and matched control using the [controller](color-controller.md). Record optional `lighting_intent` on a measured pass, for example "blue dusk, preserve the warm doorway". Use the same output, angle convention, patch and person across comparisons.
2. Read `scope_review` in each clip from `./cinegabai coast color status`. Baseline, rough, balance, exposure, skin, match and post records generate it automatically. It compares the previous measured stage. Post compares with match. A different frame or source yields `align_control`. Recheck the same instant before drawing conclusions. Old records without analysis need fresh evidence to populate a review.
3. Treat `checks` as questions. Ask whether increased endpoints cost required detail, a raised black floor supports fog, or a neutral is lit by a colored practical. Preserve motivated differences. Missing credible neutrals keep global WB on hold. Skin angle uses a signed shortest turn and requires chroma of at least 0.01 on both samples. Recheck skin changes on face and body in motion. Confirm the lighting and region before acting.
4. Use [RGB16 checks](color-controller.md#check-exposure-offline) to inspect local concerns. Each sample summary includes percentages in the darkest and brightest histogram tenths, the zero-based strip with highest P99 from the left, exact RGB endpoint counts and occupied hue sectors. Use the full `scopes` and region counts to locate the cause. A multi-frame summary retains the most restrictive decision. Read each sample for detail. Keep decoded estimates separate from native readings even when supplied together.

Review prompts use initial heuristics. Endpoint fractions above 1%, low waveform above 10%, neutral channel spread above 3 percentage points, skin turns over 3° and chroma changes over 0.02 warrant inspection. These do not set target exposure, skin color or lighting. Existing evidence gates still apply.

## Select one relationship

Run `./cinegabai coast color curves` for the catalog. Start from a matched shot. State which range selects the change, what should move, its direction and what must stay stable. Each look requires a `curve_goal` and a specific `curve_reason`. Use `{"curve_goal":"preserve","curve_reason":"Window detail and skin already match the anchor"}` to bypass curves. Other styling can still proceed.

| Goal | Range → change | Example |
|---|---|---|
| shape_tone | tonal range → luma | Ease a harsh shoulder |
| rotate_hue | hue → hue | Separate neighboring costume and set colors |
| color_by_hue | hue → chroma | Quiet a distracting sign |
| weight_by_hue | hue → luma | Give a separated fabric more weight |
| color_by_tone | tone → chroma | Ease color in bright reflections |
| compress_color | color strength → chroma | Tame the strongest colors |
| weight_by_color | color strength → luma | Test density in richer colors |

Use the [curve guide](../skills/resolve-colorist/references/scopes-curves.md) for technique and risks. A paired [style study](style-learner.md) returns `curve_hypotheses` with the largest eligible absolute change per relationship, a zero-based bin and observed delta. The screening cutoffs are 3° or 0.02 normalized units. Compression considers decreases only. Multiple observations can arise from one change. Validate repeatability with other matched examples. Appearance-only studies return no automatic candidates. The RGB wheel and spread used by studies differ from trial Cb/Cr units. Re-establish direction on the actual target shot.

## Compare an audition

Save a local JSON file such as the following. Use separate full-range Rec.709 Gamma 2.4 RGB16 TIFFs for the same frame before and after one change. Verify visual registration yourself. The controller checks dimensions and shares the frame, region coordinates and lighting assumptions across both sides. It cannot establish the camera frame identity from stills.

```json
{
  "clip":"A", "anchor":"A", "frame":24, "rec709_g24":true,
  "anchor_pct":44, "goal":"color_by_tone", "direction":"decrease",
  "target":"reflection", "protect":["subject","hand"],
  "regions":{"reflection":[80,120,40,40],"subject":[610,310,32,32],"hand":[580,650,24,24]},
  "before":{"tiff":"/private/matched.tif"},
  "after":{"tiff":"/private/audition.tif"}
}
```

Run `./cinegabai coast color trial trial.json`. This standalone check needs no journal. Each side also accepts its own bit-exact repeat `control` and native false-color `reference`. Mark a representative target and list protected regions explicitly. Use an empty list only when appropriate. Keep subject and anchor for exposure. Test start, middle, end and moving light separately with updated boxes.

- `target_delta` is after minus before in median luma percentage points, mean vector radius or shortest hue degrees from +Cb toward +Cr. Use `increase` or `decrease` for that measured quantity. Compression requires decrease. Confirm hue direction with the picture.
- Review wrong or absent movement, sparse patches below 32 samples, additional endpoint counts, exposure concerns and protected changes above 2 luma points, 3° or 0.02 radius. Isolate homogeneous material. Mixed colors can cancel. A tiny change in the correct direction may be visually insignificant.
- `hold` blocks recording a mismatched native comparison. `review` needs a specific `curve_review` on the look record. `inspect_motion` still requires visual checks for noise, halos, skin tracking, texture and continuity.

For an applied curve record `correction` as `adjusted`, set the matching `curve_goal`, include the trial under `curve_trial`, and set `curve_motion` true only after reviewing playback. For portraits name a protected patch in `curve_skin`, for example `subject`. Check the same feature in both images. The controller captures before and after waveform strips, channel percentiles and color vectors in `scope_pair`. It blocks sparse, unstable or damaged protected skin and wrong or missing target movement. Hue direction refers to the measured Cb/Cr angle. Resolve’s rotation sign may differ. Decide the intended change before the test. Keep native readings separate from decoded TIFF estimates. The dashboard shows `curve_plan` and the measured `curve_trial`. Changed evidence clears the displayed advice and requires resetting look. Keep post-look batch validation, independent review and playback. Share diagnostics with the critic only after the blind reading.

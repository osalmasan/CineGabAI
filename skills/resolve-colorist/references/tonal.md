# Tonal distribution review

Use an aligned SDR Rec.709 display proof at exposure, match and after styling. Verify transforms, transfer function and levels separately. Exclude bars and overlays with the active crop. Review composite panels separately. Keep native waveform observations distinct from measured render estimates. Do not apply SDR thresholds directly to camera log, scene-linear, PQ or HLG.

Run the usual [stage proof](pipeline.md#post-look-check) with the same shot marks. The pipeline checks every frame, sampling one pixel in four along both axes at picture heights of 360 or more for the distribution. Existing full-picture clipping checks and marked detail checks remain independent. Review suspicious frames at full resolution. These starting tolerances prompt inspection. They are not exposure targets.

| Question | Review signal | Decision |
|---|---|---|
| Does the shot have a dark foundation? | Fewer than 1% of pixels at or below 10 IRE with P1 above 10, or at least 2% at or below 1 | Inspect textured shadows. Check data levels first. Preserve mist or a silhouette. Avoid pulling the darkest pixel to zero by habit. |
| Are highlights competing with the subject? | At least 35% at or above 85 IRE or 20% at or above 90 | Check eye trace and subject brightness. Compare bright windows and reflected light locally before lowering overall exposure. |
| Are tones separated? | P90 minus P10 below 30 IRE, or less than 6 IRE from the median to either percentile | Inspect subject separation. Night exteriors and snow can cluster naturally. |
| Is the highlight transition abrupt? | At least 1% at 99 IRE or higher, or a concentrated upper tail with at least 10% at 90+, P99.9 minus P90 below 2 and P99.9 minus P99 below 0.5 | Inspect gradients in sky, fabric and skin. A white wall alone cannot prove a bad curve. |
| Is the reference usable? | Any unresolved tonal hold | Keep diagnostic comparison IDs. Reject that reference for approval. Select a sound shot in comparable light and repeat the match. A weak pre-look anchor also holds the styled comparison. |
| Did the look remove detail? | Where both frames have at least 2% at 85+, review a P90-to-P99.9 span of at least 5 IRE shrinking by over 60%, or a loss of bright-region texture | Compare exactly aligned frames. Check bypass and reduce the offending look or local adjustment. Recheck delivery. |

Texture is the mean absolute difference between neighboring samples both at 85 IRE or above. Review losses over 50% when the baseline is at least 1 IRE, or over 80% for subtler baseline differences of 0.1 to under 1 IRE. Movement, noise and resampling can affect this proxy. A signal plateau is evidence for review, not proof of sensor clipping.

## Preserve intent

Set a shot-specific reason before evaluating a deliberate style, for example a dawn landscape with actual haze. Add this field to the [existing shot marks](grade.md#subject-exposure-and-shot-matching).

```json
{"tonal_intent":{"preserve":["raised floor","weak separation"],"reason":"Sea mist separates the boats from the hillside"}}
```

Only raised floor, dominant highlights and weak separation allow documented exceptions. These three trigger a hold when seen on at least half the frames. Shorter events still appear in the report. A night skyline may justify weak separation, a sunlit white gallery may justify dominant highlights. Confirm the intended appearance before applying an exception. Endpoint pileups, lost texture, shoulder compression, protected detail, color, skin and subject continuity retain independent checks.

Read each shot's `tonal.before`, `tonal.after`, `introduced` and `anchor_eligible`. Events include first frame and count. A requested comparison anchor can remain visible as diagnostic evidence under `rejected_anchor`, while the lighting group's approved anchor is empty. The CLI includes tonal holds in its issues and returns a nonzero status. Direct Python callers of camera_match.compare or compare_chain must check both `issues` and `tonal_holds`. No automatic regrade or taste update.

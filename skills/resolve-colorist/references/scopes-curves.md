# Reading scopes and testing curves

Start with the lighting intent, a technically balanced control and one specific question. Match time, framing, output transform, data levels and region. Check the actual picture in motion. A scope describes the result. A reference and the scene determine whether the result works.

## Cross-check the picture

Expand the native scope panel and choose the views useful for this task. A four-way view is optional. In [color check](../../../docs/color-controller.md), inspect `scopes` on each clean Rec.709 Gamma 2.4 sample. These are decoded render estimates. Keep [required measurements](grade.md#required-scope-readings) and the full-resolution highlight checks.

| Question | Native view | Offline evidence |
|---|---|---|
| How much picture is near either end? | Histogram runs from dark to bright. Height counts pixels. RGB overlays expose channel bias. Location is lost. | `histogram_y` counts all pixels in ten equal luma bins, including white in the last. |
| Where is it happening? | Waveform preserves left-to-right placement. Height gives level. Check RGB overlay for separation. | `waveform_y_pct` gives encoded P01, median and P99 per strip from left to right, up to eight. Small bright points can disappear in percentiles. |
| Which channel moved? | Parade shows R, G and B separately. Compare the same credible neutral area across traces. | `regions` includes frame and marked boxes. `parade_rgb_pct` lists those three percentiles per channel. `floor_rgb` and `ceiling_rgb` count exact endpoints at full resolution. Inspect texture before concluding damage. |
| Which colors moved together? | Vectorscope direction suggests hue, distance from center suggests chroma. Locate red clothing, blue cloth and foliage before attributing a trace to skin. | Each region has twelve 30° `hue_counts` bins from +Cb toward +Cr, excluding radius below 0.01. `angle_deg` describes the mean Cb/Cr vector and is null below that threshold. Opposing colors can cancel. Inspect bins and isolated patches. |

Region percentiles, vectors and relationships use the reported pixel stride on both axes. `samples` gives the resulting count. `chroma_by_y` gives median Cb/Cr radius by 20% luma band. `y_by_chroma` gives median encoded luma percent split at radii 0.05, 0.10, 0.20 and 0.30. Each bin needs 32 samples. Compare like materials in like lighting. These units differ from style-study RGB spread.

- Raising offset can crowd the upper end in three views of the same signal. Count this once. Check diffuse whites, faces and small speculars separately.
- A high green channel plus a cluster shifting toward green suggests a cast. Check a known neutral and color separation. Preserve a motivated colored light or a deliberately compressed night scene. Dark shadows alone cannot establish a fault.
- Enable the skin indicator in vectorscope settings. Compare isolated, tracked diffuse skin with a matched reference under similar light. Check face, neck, arms and hands across movement. Exclude makeup, lips, glare and nearby clothing. The line is a guide. Never force every complexion to it or infer exposure from angle.

## Choose a curve

For A vs B, A selects the range and B changes. Describe the desired relationship before choosing a tool. The preferences below are starting points for auditions.

| Control | Trial | Watch for |
|---|---|---|
| Custom | Start linked for tone. Anchor midtones at unity, shape toe and shoulder independently and check the slope. Separate channels for deliberate split tone. | Lost texture, unintended color shifts and a pivot that moves faces. Linked RGB can change chroma. |
| Hue vs Hue | Bracket the range. Rotate yellow-green grass slightly toward green and watch the trace. | One unbounded point can rotate everything. Moving toward a primary can feel more saturated. Check skin and foliage together. |
| Hue vs Sat | Resample the relevant band at that node and trim excess color after rotation. | Check neighboring hues and transitions. Audition another saturation method before boosting. |
| Hue vs Lum | A red garment can be darkened when well separated. Prefer a soft isolated correction if it overlaps skin. | Noise, edge artifacts and darkened faces. |
| Lum vs Sat | Anchor near working-space middle gray. Ease color out of bright reflections while keeping mids rich. | Chalky skin and abrupt transitions. Back off the original saturation push first if appropriate. |
| Sat vs Sat | Compare selective compression of strong colors with a global adjustment. Keep weak colors stable. | Boosting weak signals can color neutrals and reveal noise. Avoid routine expansion. |
| Sat vs Lum | Test a slight darkening toward higher saturation for added weight only when the reference supports it. | Red fabric, moderate skin, blues and smoke can all change. Reject muddy shadows, crawling edges or hue breaks. |

For Custom on Mac, Option-click to place a unity anchor and enable Editable Splines to manage the adjacent tangents. In the demonstrated channel strength controls, 50 is neutral, 100 gives full effect and below 50 reverses the contribution. Verify with a ramp in the installed build. Low and High set limits. Low Soft and High Soft ease the transition. Soft Clip may be invisible in the editor graph. Check its waveform and individual channels. Keep ramp experiments separate and confirm normal output processing before measurement.

For hue selection, six broad presets spaced about 60° apart favor smooth transitions. Use a picker for an in-between hue or set anchors manually. Widen a narrow correction until smooth while protecting neighbors. For Lum vs Sat use a temporary correctly encoded 18% gray patch for the working space if needed. Remove it before review. Scene gray is not a fixed display percentage.

## Close the loop

For a [reference study](../../../docs/style-learner.md), identify the tonal slope, hue direction, highlight chroma and whether stronger color coincides with darker values. Test one hypothesis on a matched shot. Compare clean and trial at identical frames with separate color checks. Keep the identity control reserved for an exact repeat export. Inspect the target, protected skin and background at the start, middle, end and lighting changes. Reduce or discard a trial that harms detail or continuity. Keep the default look unchanged without approval.

# Shot trials

These fields supplement [primary controls](primary-controls.md) and the [journal](../../../docs/color-controller.md). Use the same clean source, framing, transform and downstream look across independent trials. Never stack candidates. These tools screen measurements and operator observations. They cannot move wheels, check a native graph or watch playback. When a native control cannot be verified, hold or use the documented fallback. No paid plug-in is required.

## Rough • finish Prime before color

Always include `"prime":["exposure"]` for a simple exposure decision, including bypass. If contrast is needed, append contrast, then optionally toe, shoulder or both in that order. Pin an appropriate working-space midtone on the unity line before shaping endpoints. Supply one reading of the same display patch after each step. A change over two percentage points requires reworking the trial. Check the face when it turns into view. Pivot is a node coordinate, never a display target. For example, these fields describe preserved exposure followed by a contrast adjustment.

```json
{"prime":["exposure","contrast","toe"],"correction":"adjusted","control":"preserve","node_space":"custom log","pivot_space":"custom log","space_verified":true,"pivot":0.4,"midtones":[48,49,48.5]}
```

## Balance • evaluate independent candidates

Verify same-light diffuse patches and a separate validation surface. Keep global WB on hold without trustworthy neutral evidence. Use `python3.12 color_direction.py trial.json` with the light and patches described in primary controls. Optional linear_patches lists corresponding positive scene-linear RGB triplets. Set linear_verified true only after checking the transform and source values. The relative_gain seed uses median G/R and G/B with green fixed. Never feed encoded RGB to this calculation. A relative ratio needs a native trial before acceptance.

Use a separate Balance node for Linear Gain. Change only its gamma to Linear. Keep master Gain unchanged, read Lum Mix and inspect working gamut and both transforms. Record control linear_gain with the following linear object using actual readbacks. These example numbers are fictional.

```json
{"linear":{"node_gamma":"Linear","gamut":"DWG","input_transform":"verified input CST","output_transform":"verified display CST","verified":true,"project_unchanged":true,"master_before":1,"master_after":1,"lum_mix":100,"gain_before":[1,1,1],"gain_after":[0.97,1,1.03]}}
```

### Verify Gamma processing

Render two distinct, aligned video-range SDR proofs of this shot with the same non-unity RGB Gain, master, Lum Mix, grade and transforms. Confirm the default setting on one and Gamma → Linear on the other, then verify that only gamma differs. Keep caches and proxies consistent. Run `travel_python skills/resolve-colorist/scripts/primary_probe.py gamma.json` with the actual values.

```json
{"clip":"A","frames":120,"gain":[0.97,1,1.03],"video_range_709_verified":true,"only_gamma_changed":true,"gamma_proofs":{"default":"default.mov","linear":"linear.mov"}}
```

Merge the returned `gamma_test` into `linear` for preview and recording. The mean absolute difference across decoded RGB samples must exceed 1/1023 of full scale. This conservative screening threshold can reject subtle moves. A difference alone cannot prove the menu setting. Verify both nodes visually. Hold if either setting or response is ambiguous. A stronger diagnostic never authorizes a different production setting.

Supply trials with keys preserve, primaries_offset and linear_gain. Each value follows this example. Use the same Prime identifier and clip-relative frame. Measure the same independent neutral, subject level and endpoint fractions. Verify shadow and highlight texture, light direction, sky, foliage and every face. Include skin angle and chroma and skin_ok for portraits. For preview declare faces true or false.

```json
{"base":"clean-v2","frame":12,"subject":54,"rgb":[61,60,60],"black":0.001,"clipped":0.002,"skin":[121,0.11],"detail_ok":true,"light_ok":true,"skin_ok":true}
```

### Screen every frame before choosing a method

Export separate aligned video-range Rec.709 proofs per shot. Verify frame identity, crop, matrix and timing first. Use the clip ID and frame count from the journal and a unique base per Prime revision. Run `travel_python skills/resolve-colorist/scripts/primary_probe.py channels.json` with this shape.

```json
{"clip":"A","frames":120,"base":"A-prime-2","video_range_709_verified":true,"proofs":{"preserve":"clean.mov","primaries_offset":"offset.mov","linear_gain":"gain.mov"}}
```

Copy the returned `channel_scans` into the trial preview and journal event alongside `trials` or `creative_trials`. Set clip and frames on the preview. Low and high arrays store maximum positive increases over clean on corresponding frames, in R, G, B and any-channel order. Growth over 0.001 of the picture (0.10 percentage points) at either decoded endpoint on even one frame excludes that candidate. Check named risks against native scopes. Codec or range conversion can also cause endpoint hits. Re-render and rescan after any change.

When node Gamma → Linear cannot be confirmed, omit the Gain proof, include a `linear_unavailable` explanation in the scan input and Offset event, and supply the same top-level `base` on that event. Keep the control if Offset fails. Never certify a LUT substitute as a verified native node. Reopen Gamma and check Linear on the actual balance node.

The controller excludes endpoint growth, damaged detail, lighting problems, brightness mismatch and unsafe skin shifts. Among eligible methods it prefers less neutral spread, retaining clean for improvement under half a percentage point. These checks are screening rules. Preserve if the image looks worse. The selected adjustment must agree with the recorded scopes. For Offset without a verified linear alternative explain linear_unavailable and record actual Offset controls.

For an aesthetic comparison without reliable neutrals, preserve the documented technical hold. Only at look submit creative_trials in the same structure without rgb and give creative_choice. Include linear readbacks if selected. The journal keeps the technical status separate. A failed required check still blocks progress.

## Skin • check saturation and local light

Record both decisions even for scenes without faces. The bypass is `{"saturation":{"control":"preserve"},"window":{"control":"preserve"}}`. If either changes, record correction adjusted. Compare against balance only, inspect skin and adjoining cuts and keep the downstream look fixed. ColorSlice global saturation uses unity as its control. Do not substitute density or Primaries Saturation. Changes above 0.1 from unity require range_review. Use a separate trial to identify which operation moved skin.

```json
{"saturation":{"control":"colorslice","available":true,"before":1,"after":1.03,"balance_compared":true,"cut_ok":true},"window":{"control":"preserve"}}
```

Compare unchanged, subject-first global exposure with reduced fill and direct local rescue. For a directional key, target the opposite screen side. Use left/right or top/bottom. Keep the lit side believable. Inspect the actual result with guides hidden. Softness is normalized. Use polarity inside or outside according to the final mask. Track a moving feature only when needed and require track_verified for movement. For rescue choose subject as target, positive stops and explain rescue_reason. If key direction is ambiguous, avoid an automatic darkening decision.

```json
{"window":{"control":"subtract","key":"right","target":"left","stops":-0.2,"polarity":"inside","softness":0.7,"moving":false,"motion_ok":true,"hidden_review":true,"alternatives":["preserve","subtract","rescue"]}}
```

## Match and post • compare regional vectors

Supply regions at both stages. Use at least two samples each of a consistent subject feature and a named background. Angles run counterclockwise from positive Cb in degrees. Chroma is radial distance in normalized Rec.709 Cb/Cr. Stay in one convention throughout. The comparison measures median centers, spread and subject-to-background distance. Larger separation alone does not establish improvement. When the background changes, give it a distinct background_id so only the subject is matched. Explain flagged differences in vector_review. Keep reviewing waveform, motion and each face.

```json
{"regions":{"subject":[[122,0.12],[123,0.11]],"background":[[248,0.18],[247,0.19]],"background_id":"hull"}}
```

For render estimates run `travel_python skills/resolve-colorist/scripts/primary_probe.py marks.json` from the checkout using the [offline environment](../../../docs/setup.md#free-local-optimization). The output is the value of regions. Preview with light, regions and anchor_regions via color_direction.py. Verify the proof independently before asserting its matrix. Supply disjoint x,y,width,height rectangles in decoded pixels. Select representative frames and reject clipped or obstructed samples.

```json
{"proof":"shot.mov","video_range_709_verified":true,"background_id":"hull","marks":[{"frame":0,"subject":[30,40,10,10],"background":[80,50,12,12]},{"frame":12,"subject":[36,40,10,10],"background":[88,50,12,12]}]}
```

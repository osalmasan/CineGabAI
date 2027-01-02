# Primary controls and shot continuity

Use the [controller](../../../docs/color-controller.md) in the checkout. These fields supplement its normal scope, proof, actor and correction records. Never submit computed direction. The journal validates operator observations, it cannot set or read wheels or watch playback. A preview gives no permission to edit. Keep a clean control and verify the signal path.

Follow [shot trials](shot-trials.md) for required Prime, balance, saturation, window and regional evidence.

## Establish exposure before balance

Choose a representative reference per lighting group. Record the anchor first at rough, match and post. At rough, exposure, match and post include fields like these.

```json
{"light":"open shade","subject":"near cheek","levels":[7,54,92]}
```

Use the same names for the same subject feature and illumination within the group. If they differ, find a common surface or regroup. Read three SDR waveform percentages from protected textured dark material, the subject and a detailed highlight respectively. Keep their identities and positions in notes as they move. Record whole-frame waveform separately. Compare subject against the anchor at the same stage, using rough as the reference for refined exposure. For an intentional non-anchor difference add signed percentage points as intent_offset with intent_reason. Repeat on relevant passes.

If adjusted at rough or exposure, record control as master_offset, hdr_global, highlights or local. For hdr_global record signed stops, node_space and hdr_space including gamut and transfer, and space_verified true only after checking both. Align the HDR palette with the node and bypass the adjustment to compare. Avoid translating a display percent difference directly into stops. If native controls are unavailable, a separately authorized cdl_probe requires native_exception. Never call a CDL probe a wheel adjustment.

Optional preview from the checkout with `python3.12 color_direction.py trial.json` uses this input only when both levels are calibrated, comparable scene-linear quantities.

```json
{"light":"open shade","linear_subject":0.12,"linear_target":0.15,"linear_verified":true,"node_space":"DWG/Intermediate","hdr_space":"DWG/Intermediate","space_verified":true}
```

Treat the stop difference as a trial. Check subject, clipping and texture before acceptance. Recheck exposure after balance.

## Balance under the subject light

At balance include light. With RGB evidence include neutral_light equal to light and neutral naming the independent validation surface. Without a credible neutral omit rgb, set wb to hold, explain neutral_exception and preserve global WB. A face can inform a local decision. It cannot establish global neutrality.

After rough exposure, preview the direction using the same command with a separate input. Supply two distinct known diffuse neutral surfaces in parade percent. Exclude skin, displays, colored surfaces, reflections, mixed lighting and noisy shadows.

```json
{"light":"open shade","patches":[{"surface":"card","light":"open shade","rgb":[55,52,49]},{"surface":"paint","light":"open shade","rgb":[44,42,40]}]}
```

For adjusted balance include those pre-adjustment patches. For primaries_offset record offset_before and offset_after as three RGB panel values each. Move the color puck in small steps opposite the cast. Recheck a third independent neutral with the parade and compare isolated skin on the vectorscope and the full shot. Explain a remaining spread above three percentage points in residual_review or hold for further work. Keep exposure separate. For temp_tint or cdl_probe explain offset_exception. Never transfer wheel numbers directly to CDL. Conflicting light calls for a hold or local work.

## Match in motion

At match and post compare waveforms side by side or with a wipe. Play through the full shot and adjoining cuts. Include these additional fields only after review.

```json
{"comparison":"split","motion_checked":true,"samples":[[0,53],[12,54],[47,55]]}
```

Use split or wipe. Each pair is clip-relative frame and subject percentage. Include first, recorded frame and last. Use three distinct instants or all frames for shorter shots. Add samples across changing light. Keep calibrated TIFF samples inside exposure_check separately.

Read subject_delta, waveform_delta and subject_range in status. A subject difference over five points, endpoint risk, protected detail drift or a range over eight points calls for protection_review explaining the evidence and decision. Inspect local detail before global corrections. Preserve believable shadow movement or use keyframes and verify again. Hold unresolved problems. These thresholds prompt inspection and do not prescribe a look.

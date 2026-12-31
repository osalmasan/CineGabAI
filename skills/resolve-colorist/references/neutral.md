# Neutral balance before creative grading

The goal is a believable starting image. A warm practical, a blue sky and a person's complexion should remain distinct. Never make the full-frame RGB averages equal. Do not grade from thumbnails.

## Decide what should be neutral

1. Verify the [signal path](nodes.md), levels and input profile. Set RAW white balance at decode only when supported, authorized and recoverable. Otherwise isolate exposure and white balance in separate operations. Preserve a normalized, unstyled control.
2. Prefer a gray card under the subject light. Otherwise choose two or more diffuse surfaces likely to be gray and label the result provisional. Cross-check a different object and another frame. Exclude blown whites, displays, teeth, skin, reflections and deep noise. Repeat for each lighting setup. A green lawn or blue ocean can dominate the frame without implying a cast.
3. Locate each patch on RGB parade. Red above blue suggests warmth on a credible neutral. Compare green with both other channels for tint. If shadows and highlights disagree, check transforms and clipping first. For mixed light, prioritize the subject light and leave the background alone or propose a local correction. Never force a single global correction through conflicting evidence.
4. Reserve independent neutral samples for checking. Protect detailed dark material separately. Check each face against its own reference on the vectorscope, including cheeks, lips and transitions into shade. Never force skin to gray or a fixed angle.

## Run the local analysis

From the repo root use the offline `travel_python` environment in docs/setup.md. Render matching constant-rate, video-range BT.709 SDR proofs. Confirm the display gamma independently. Keep private plans outside Git. Example files for one 48-frame shot follow. Replace all numbers with the actual observations.

`shots.json` uses normalized left, top, right, bottom active bounds. Exclude bars. The optional exposure command needs a target median luma derived from the approved reference in the same crop.

```json
[{"id":"pier","frames":48,"crop":[0,0,1,1],"target":0.42}]
```

`patches.json` uses zero-based absolute frame, x, y and radius in proof pixels. Mark the correction node's actual space. Use display for bounded Rec.709 code values or dwg for a verified DaVinci Wide Gamut / Intermediate node between transforms. Samples always come from the rendered SDR image. The optional pivot is a working-space probe, independent of measured display brightness.

```json
[{"id":"pier","space":"display","reference":"gray card","fit":[[3,520,300,6],[3,560,300,6]],"check":[[3,610,300,6],[22,630,310,6]],"shadows":[[3,740,525,4]]}]
```

```sh
S=skills/resolve-colorist/scripts
travel_python "$S/balance.py" patches.json control.mov
travel_python "$S/balance.py" patches.json control.mov test.mov --scopes shots.json
travel_python "$S/colorist.py" shots.json control.mov
travel_python "$S/colorist.py" shots.json control.mov exposure1.mov exposure2.mov
```

Use one operation per experiment. Exposure estimates a small common slope and uses observed response on the second pass. Balance estimates luma-preserving RGB slopes for display or an empirical offset probe for Intermediate. It does not measure Kelvin. A probe must be rendered and checked. For an adjusted probe put the actual read-back trim in the shot's `applied` field with slope and offset arrays. Keep the same control and coordinates. Never treat an exposure estimate as the observed CDL.

## Execute in Resolve

Use only an authorized, separate local test project named `ColorLab-…` with a verified recovery export, single stack layer, unmanaged YRGB, V1 only and no timeline correction. Restore by reopening the untouched control or importing the recovery export under a new name. Never rename a production project to pass this check.

- Use new timeline items with local versions for each pass. Verify media, ranges, alignment, existing template compatibility and absence of shared nodes. Apply an existing DRX only to a fresh empty graph with matching input. Never reset a populated graph. Verify actual CST settings in the Color page. Leave the original Gallery still alone.
- Run `python3.12 "$S/prepare_pass.py"` and send the printed Python to davinci_resolve.run_script. Save its result object as inventory.json. Inspect the graph, especially compound nodes, enabled states and exact clip IDs. Confirm on screen that the target corresponds to the intended corrector. No metadata check alone proves isolation.
- Create edits.json in timeline order, one entry per item. Use the measured trim for gain, a scalar for exposure or 1 to leave a neutral node alone. Indices start at 1. Example for a verified unused balance node follows.

```json
[{"item":"actual-item-id","node":3,"label":"BALANCE","gain":{"slope":[0.98,1.0,1.02],"offset":[0,0,0]}}]
```

- Run `python3.12 "$S/prepare_pass.py" inventory.json edits.json`. Review and send its printed script to the same MCP tool. It preflights all targets and checks CDL and graph readback. Writes are sequential. A failure may leave a partial pass. Stop, inspect and recover on a fresh copy. Never retry blindly.
- Render the identical range. Compare RGB parade, skin, black texture, bright edges and cut playback. Use the Color page Nodes and Scopes panels for visual checks. If an operation is unavailable, give the manual step and mark it unverified. Do not substitute a different layer or node.

## Decide

A smaller maximum-minus-minimum channel spread on held-out neutrals is helpful. The tool flags increased channel clipping or crushed blacks above 0.2 percentage points, and holds on validation luma drift above 0.035. These are screening heuristics on decoded samples. Check every frame around lighting changes visually. A clipped source cannot be recovered by this test.

**Revise** on overshoot, new clipping or a shadow cast. Try the suggested weaker correction on a fresh copy. A shadow guard can replace a log offset with a slope anchored at zero. Allow at most two revisions. **Hold** on disagreement, uncertain transforms, a failed guard or implausible skin. **Review** means eligible for visual comparison only. Prefer the control if it looks better. Keep a separate neutral version before applying creative styling.

At journal review use `travel_python cinegabai.py SLUG scan --picture-only control.mov test.mov` only for video-only proofs. For films with sound retain the standard scan. Record source confidence, measured changes, held issues, version, node, proof and restore path.

## Refine exposure after white balance

Use the approved neutral render as the control. Keep the technical transforms and balance active. In the Color page use waveform qualifier focus to find the lit side of the subject, a textured dark area and a bright diffuse surface. Compare them with a reference shot under similar light. Set a reference line for each. Preserve night, backlight and silhouettes. No single luma value fits every face.

Use shot-relative frame indices with pixel coordinates and radius for at least two visible subject patches. Follow the same surface as it moves. Exclude eyes, glare, occlusions and different lighting states. Split a changing-light shot into separate evaluations. Example only, with a provisional target in normalized display luma.

```json
[{"id":"portrait","frames":48,"crop":[0,0,1,1],"target":0.33,"subject":[[0,565,200,6],[12,455,236,6],[24,622,217,6]]},
 {"id":"unchanged","frames":48,"crop":[0,0,1,1],"protect":true}]
```

Run `travel_python "$S/colorist.py" exposure.json neutral.mov`. Append each successive render in order to remeasure. With subject points, the tool meters the subject while checking the active picture for lost shadows and near-clipping. It also compares normalized RGB ratios on the marked patches. These checks flag risks and do not determine artistic approval.

- Use the suggested absolute slope only on a separate neutral exposure node in a fresh copy of the balanced grade. Keep the earlier balance CDL intact. Inspect again before writing. For protected clips use `{"item":"actual-item-id","protect":true}` in edits.json. Never reuse a populated balance node for exposure. A one-node grade needs a separate verified correction stage.
- If the entire subject and scene need the same shift, compare the bounded trim against the control. For manual work, try HDR Global in a verified working space. If lifting the face clips the window or changes the mood, stop pushing global gain. Consider a feathered tracked window, a narrower HDR zone or a midtone adjustment. Check highlight roll-off and black texture during playback.
- Compare the neutral patches again by channel ratios, since absolute values will change. Recheck skin and cast after moving an upstream control. If the meter holds, report the residual difference, intended lighting and proposed local adjustment. Keep the control, and never promote an arbitrary numerical target to a delivery requirement.

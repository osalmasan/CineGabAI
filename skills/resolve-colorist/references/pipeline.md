# Default camera and scope workflow

Use the [camera inventory](../../../docs/camera-intelligence.md) for mixed originals and proxies. Pocket 4 recognition requires the OsmoPocket4 encoder, OP-041, explicit D-Log or Rec.709, matching 1/1/1 tags and limited-range 10-bit HEVC. Both routes and iPhone HLG require manual mapping. Never reuse the Nano template for Pocket footage.

Run this for one shot or an entire sequence. Keep the original timeline intact. Follow resolve-post-production for authorization, backup, render isolation and restoration. In planning mode only detect, inspect and propose. In a managed project verify existing input and output assignments and avoid adding another conversion.

## Detect from originals

Use the offline travel_python environment in [setup](../../../docs/setup.md). From the checkout, use detect for read-only review. For a grading run, prepare already scans unique originals in parallel. Keep the evidence beside the journal. Check proxies, RAW decode, existing LUTs, input levels and timeline overrides separately. Never select gamma from filename, flat appearance or camera brand alone.

```sh
pipeline=skills/resolve-colorist/scripts/pipeline.py
travel_python "$pipeline" detect "$original"
travel_python "$pipeline" inspect
```

| Verified local route | Evidence required | Technical path |
|---|---|---|
| Sony S-Log3 | XAVC, matching M01.XML duration and S-Gamut3.Cine/S-Log3 pair, 2/2/2 tags, full-range 10-bit 4:2:2 AVC | Sony input CST to DWG/Intermediate |
| Osmo Nano D-Log M | Nano encoder, OW001 camera metadata mode 19, 1/1/1 tags, video-range 10-bit HEVC | Dedicated Nano D-Log M to Rec.709 LUT once in group pre-clip, then SDR input CST |
| iPhone SDR | Apple iPhone metadata, 1/1/1 tags, video-range 8-bit AVC | SDR input CST with no log conversion |

In this pack the Sony output CST renders Rec.709 Gamma 2.2 with the still's tone mapping. The SDR variant assumes a Rec.709 Gamma 2.2 display round trip through DWG/Intermediate with paired inverse and forward OOTFs and no second display rendering. Confirm this assumption with a round-trip proof and the intended display. Keep project settings, internal gamma and export tags distinct.

The Nano mapping is an inference from tested local footage. Check capture settings on a new device or firmware. The tags alone would misclassify it as SDR. Hold uncertain inputs including other Sony gamuts, D-Log, Apple Log, HLG and PQ. Obtain the capture pair and validate a separate transform against a reference before automating it. Never substitute the closest route.

## Apply a technical pass

Use a fresh backed-up ScopeLab- or ColorLab- project with local blank grades, V1 only, one layer, unmanaged YRGB, DWG/Intermediate timeline, Rec.709 (Scene) output setting and Auto data levels. Confirm no timeline overrides or hidden processing. The local pack uses existing 13-node stills in ~/.config/cinegabai/color/ named kodak.drx (Sony) and sdr.drx (verified SDR variant), plus the Resolve DJI Nano V1 cube for Nano only. These private assets are outside Git. The exact file hashes are pinned in pipeline.py. If missing or changed, hold automatic writes and use [manual transform inspection](grade.md) on an authorized copy.

1. Run the printed inspect script in davinci_resolve.run_script. Save its result object as inventory.json. Review item order, trim, source, graph and destination. Save the source proof.
2. Run `travel_python "$pipeline" prepare inventory.json "Technical 01"`. Run the emitted Python immediately in davinci_resolve.run_script in the same project. Regenerate after any change. This duplicates the timeline, routes clips, checks enabled input and output CSTs at nodes 1 and 10 and disables the film LUT at 11. On error inspect any partial duplicate before retrying.
3. Verify both CST panels and mapping settings in Resolve. A single shot keeps local CSTs. With two or more shots, save the returned object as plan.json. Follow the result status below. Keep a matching clip-level reference proof for comparison, including the Nano LUT when applicable.

## Shared camera transforms

Default to private Resolve groups on multi-shot lab timelines. Group by validated gamut, gamma, decoding route and range. Never group solely by brand. Every clip retains local exposure, balance, window, skin and shot trims. Camera-wide refinements require evidence across all members. A timeline look affects every pixel, including titles. Keep this writer on isolated footage-only timelines.

### Automatic transfer

Use the local camera-groups.drt in ~/.config/cinegabai/color/ by default when available. The verified preset contains three short reference clips with private media references. Keep it outside Git. Resolve imports it with source import disabled, detaches its temporary clips, names the new groups for this duplicate and removes only the temporary timeline it created. The script loads each distinct still once, copies to fresh correctors in a batch and checks every destination. Never copy from a graded shot.

When the status starts with **Grouped**, the input and output CSTs are already active. Skip manual transfer and activation. Save the result as plan.json. Run the output of `travel_python "$pipeline" snapshot plan.json` to capture state.json. Verify the reference pixels as in step 2 below. Before adding the creative finish, add one blank timeline serial corrector if absent and refresh the snapshot. Keep all scope and face checks.

If no aligned technical proof exists, use `prepare --manual` on the original inventory with a separate destination name and render the staged duplicate before moving any nodes. Reinspect the source first if its inventory changed. Reuse existing proof only for the exact same edit, media, transforms and settings.

### Manual transfer

If the preset is missing, a reserved group name is present or `--manual` is selected, the status asks for CST copying. A changed preset digest or partial transfer requires inspection before retry. Never repeat a failed write blindly.

1. Review the generated membership indices (zero-based). Confirm no group is shared with another timeline. Save a recovery project. Resolve Studio 21.2.1 rejected direct group still application during testing. Use the Color page for the transfer. For each profile, select one representative clip and copy **only node 1** into the empty Group Pre-Clip corrector. For Nano, preserve the existing LUT at 1 and add a serial corrector **after** it for the CST. Copy **only node 10** to Group Post-Clip node 1. Check the selected outline, labels, OFX settings and group membership after every paste. Leave the timeline with one empty serial corrector. Do not judge the temporary doubled image.
2. Run the Python printed by `travel_python "$pipeline" activate plan.json` through davinci_resolve.run_script. This validates all groups before disabling local 1 and 10 on the duplicate. Save its result as state.json. Render the grouped proof. Require `travel_python skills/resolve-colorist/scripts/color_groups.py marks.json --renders reference.mov grouped.mov` to return an empty array on identical high-quality render settings. Stop on any mismatch and inspect the original group mapping. The Sony and SDR outputs differ in tone mapping, so each group owns its output CST. Never add a second timeline CST.
### Common grading steps

3. Run each check below with `--batch`. The report gives per-shot exceptions, provisional low/mid/bright lighting runs and reference suggestions based on luma, reference patch color, clipping and skin stability. Inspect the edit and light visually. Set an optional `scene` string per shot in marks.json to join recurring locations in the same light across cameras and cuts. Rerun the check. A missing anchor, or a scene with no reliable skin reference, needs review. Preserve intentional differences.
4. For authorized fresh clip trims use `travel_python "$pipeline" trim plan.json state.json NODE values.json` and run the emitted script. Supply one value per clip in order, with null for skips. Use neutral-target nodes 3 for balance, 2 for exposure, 4 for a local window, 12 for skin and 13 for match. Values are bounded scalar gains or slope/offset objects as in resolve_grade.py. Recheck signal space after moving the output CST. A CDL alone affects the whole image. For face work add the mask and tracking on the intended corrector before accepting the pass. Verify tracking by node readback and rendered spill tests. Disable a failed track and flag the shot.
5. For an approved subtle SDR finish, generate a fresh cube with `travel_python skills/resolve-colorist/scripts/protected_look.py /path/to/Pearl.cube`. Install in a unique local Resolve LUT subfolder and refresh the list. Run the script from `travel_python "$pipeline" finish plan.json state.json /absolute/installed/Pearl.cube`. It requires the tested file hash and empty timeline slot. The broad hue guard also protects some warm objects. It cannot identify faces. Compare with the matched proof, inspect each subject and withhold unreliable samples.
6. Before and after any shared change, run the output of `travel_python "$pipeline" snapshot plan.json` and save both results. Run `travel_python skills/resolve-colorist/scripts/color_groups.py old.json new.json`. Revalidate the listed indices and adjacent cuts. For a timeline change recheck all shots. Membership errors require a fresh inventory. OFX parameter values may be invisible to snapshots. Always include the known edited group and compare fresh renders with `--renders` even when the snapshot is unchanged. Check again after save and reload. This is an agent-operated workflow without a background listener.

## Validate before advancing

For **every** stage record the timecode, before/after Resolve waveform levels, RGB parade on two independent credible neutrals, isolated face vectorscope angle and chroma per person, and a playback verdict. Include changing light, occlusion and cut boundaries. If no credible neutral exists, document the reference and uncertainty. Never push every complexion onto one line or force motivated light to gray.

Run `travel_python "$pipeline" check --batch STAGE BEFORE.mov AFTER.mov marks.json > report.json` alongside those readings using aligned video-range Rec.709 proofs at identical frame rate, framing and duration. Use a unique report path per stage. The checks compute normalized RGB24 measurements from renders. They cannot read the Resolve scope panel or confirm tracking. Inspect original high-bit-depth signals for marginal clipping.

Use one entry per shot in playback order. Coordinates are global zero-based frame, x, y and patch half-size in pixels. Crop is normalized left, top, right, bottom. Mark clean moving patches on multiple frames, including each visible face. Use `"faces":"none"` only when there are no faces. Example for a single 48-frame shot:

```json
[{"id":"A","frames":48,"crop":[0,0,1,1],
  "check":[[0,120,150,6],[0,300,260,6],[47,124,152,6],[47,302,260,6]],
  "skin":[[0,520,320,6],[24,534,318,6],[47,553,310,6]]}]
```

| Stage | Decision required |
|---|---|
| cst | Compare source proof to technical. Verify range, no double rendering, highlight texture and shadow floor. |
| balance | Correct white balance first. Confirm neutral spread improves under the same light. |
| exposure | Use the [RGB16 Exposure Guide](false-color.md) on clean display output and repeat after styling. Refine subject luminance and highlight headroom. Recheck neutrals. |
| window | If needed, [track face corrections](windows.md) and check background spill through motion. |
| skin | Compare each person to a natural reference in similar light. Inspect matte and hue transitions. |
| match | Compare to a protected lighting anchor and review cut deltas with [camera matching](grade.md#match-cameras-across-cuts). |
| look | Compare the approved match against each creative candidate and final protected result. Reduce or mask the look if skin changes by more than 2 degrees, 0.01 normalized luma or 5% relative chroma. |
| reload | Compare the approved render with a fresh render after reopening. Investigate any pixel change. |

Nonzero exit means hold. Review flags for new clipping, crushed blacks, unreliable patches or neutral drift. Fix and rerender or document an intentional difference with numeric evidence. Exposure, window and match checks also flag skin hue shifts over 2 degrees. CST, balance and skin passes measure changes for review because correction may be intentional. A clean report alone cannot establish correct balance, exposure, matching or artistic approval. Record why any unnecessary pass was skipped. Leave missing evidence unverified.

## Single-pass validation

During a live grade, check each new proof immediately against the last approved proof. Keep the active Resolve project and writer serial. Capture the result once at the same frame rate, crop, levels and resolution. Use the accepted output as the next input. Never reuse a render after its upstream graph, media, edit or output settings change. Check each candidate look against the same matched reference.

When two or more consecutive proofs already exist, default to one sequence review in a fresh directory. This command reads local renders only. Each named stage is compared with the preceding supplied image in workflow order. Omit only skipped corrections, and record why. For a partial sequence, start with its approved predecessor.

```sh
travel_python "$pipeline" sequence marks.json review-01 source.mov \
  --cst technical.mov --balance balanced.mov --exposure exposed.mov \
  --window tracked.mov --skin skin.mov --match matched.mov \
  --look protected.mov --reload reopened.mov
```

For a revision change the output to review-02 and append `--reuse review-01` to the command. Supply new renders for all affected stages, including downstream corrections. Use only a trusted report directory from this workflow. The manifest checks full file contents, patch plan, analysis scripts, runtime versions and report contents. A changed middle render invalidates both comparisons touching it. Upstream edits inside Resolve are invisible to a file comparison. Keep the shared-node inventory, fresh render and RGB48 comparison requirements above.

The decoder reads each supplied render once per changed run. Bounded workers calculate full-frame metrics, sharing results only across pixel-identical active pictures. Face and neutral patches, boundaries, full-frame reload checks and alerts stay independent. Review every warning, including those retained from prior reports. Exit 1 with reports means review is needed. A failed command without complete reports is unverified. No preview sampling, lower resolution or reduced precision is needed for speed.

## Scene-referred grade

1. Confirm the original media, frame offsets, levels and source gamut/transfer. Use one verified input per camera profile into DaVinci Wide Gamut with DaVinci Intermediate gamma. Use the existing managed path where available. Group by verified transform including rendering intent. Treat SDR and manufacturer log-to-SDR LUTs as limited display sources. Converting those to DWG cannot restore lost scene information.
2. Keep one verified output path to the intended display per shot. In unmanaged YRGB use group pre-clip input, local balance → exposure → tracked face lift → skin → match → creative, then group post-clip output. Check timeline nodes too. Never feed DI into a Rec.709 look. Render the matched control from originals with the output transform on. Scope each stage against its predecessor at identical frames with the same display rendering.
3. Use an empty RGB serial corrector before output. Verify layer selection in Resolve before DRX import, then read back all layers and test bypass parity on a disposable copy. Disable imported SDR stages. For moving faces follow [window tracking](windows.md) in both directions. For a diagnostic black/white matte pair bypass downstream transforms and nonlinear trims on the proof copy. Restore and verify all output paths before judging color. Check the entire matte against subject motion, especially at different source rates. Hold any incomplete track.
4. Trial chroma first, then density from the same control, replacing the first trial. For DCTL-capable Resolve use the generator below on a standard DWG/Intermediate node. It decodes to scene linear, expands chroma around DWG luminance, reduces exposure by a weighted stop amount and re-encodes. Warm attenuation is supplemental to the tracked exclusion. Without DCTL, audition native saturation and exposure separately in DWG and measure independently. Keep the match if unverified.

```sh
python3.12 skills/resolve-colorist/scripts/scene_grade.py --chroma .20
python3.12 skills/resolve-colorist/scripts/scene_grade.py --chroma .20 --stops .10
```

5. Compare the matched control, each trial, and the prior finish with waveform, RGB parade and isolated skin vectors. Measure changes relative to each branch's own control. Inspect the full sequence for per-channel excursions including shadows, highlights and saturated colors. Reduce unsafe trials. If a technical delivery roll-off is needed after the display transform, validate it separately including on held shots and bars. Repeat checks after reload and after any resize or codec change. Keep unresolved flags visible.

Transfer constants and luminance coefficients follow the [Blackmagic Design specification](https://documents.blackmagicdesign.com/InformationNotes/DaVinci_Resolve_17_Wide_Gamut_Intermediate.pdf).

### Stronger creative grade

For a stronger look, audition five cumulative stages with the same pre-output corrector and the same output guard. Save the previous finish for a same-size, same-frame toggle. Generate one DCTL per stage with unique names. Replace each trial in the node to avoid applying earlier steps twice.

```sh
for stage in 1 2 3 4 5
do
    python3.12 skills/resolve-colorist/scripts/scene_grade.py --chroma .50 --stops .25 --stage "$stage"
done
```

These values are a strong trial. Tune by light and camera. Stage 0 retains the original density-only recipe.

1. Deepen saturated color. Check background and whole-frame chroma on the vectorscope. Back off density if blue or red objects lose separation.
2. Separate tones around scene middle gray. Check the waveform and subject midtones.
3. Deepen shadows. Inspect shadow texture and individual channel floors.
4. Compress bright highlights smoothly. Compare upper waveform percentiles, individual channel peaks and texture with stage 3.
5. Separate cooler shadows and warmer light. For cyan or blue backgrounds also try stage 5 with `--cool` from the same base. Choose per shot using skin vectors, parade and playback. A higher chroma percentile alone cannot establish a better grade.

In Resolve, explicitly activate the ellipse in Window and confirm editable handles before Tracker → Window → Clip → Track Forward and Reverse. Verify the track spans the cut. A selected node alone can leave the tracker inactive. Recheck matte coverage after repairs. Withhold the look if the subject changes or skin evidence fails. Flag missing neutral references separately.

Measure every stage against the matched render and compare adjacent readings. Verify the final selection again after reload. Keep final media, project, LUT dependencies, reports and controls. For requested cleanup limit removal to identified, unlinked scratch renders from the run after recording their results and verifying their identities.

## Post-look check

Repeat the [tonal distribution review](tonal.md) against the approved match. Resolve new holds before accepting the look.

After any creative LUT (including Kodak 60), look, blend, group adjustment or output change, compare the full styled timeline with the approved pre-look match. Keep timing, sizing, display path, levels and tags identical. Render the final combined look too. An adjacent-stage comparison alone can miss cumulative drift. Reuse a prior control only when its inputs and display path still match.

```sh
travel_python skills/resolve-colorist/scripts/pipeline.py check --batch look matched.mov styled.mov marks.json > post-look.json
```

Mark every shot with a lighting group in `scene`, including returns to the same light across cameras. Use distinct labels for intentional changes. Set `"look_anchor": true` on the chosen match in each group. The first member is the fallback. Use the same credible neutral surface and mark visible skin at multiple times. Missing groups, unreliable samples or a held face require review.

- Read waveform P1, median and P99 throughout. Review shifts over 3, 5 and 5 IRE respectively. Check crushed detail and highlight texture. Inspect the RGB parade in the same shadow regions. The shadow check samples every fourth pixel in both dimensions within the matched image’s darkest decile and flags channel differences in the shift over 2.5 percentage points. Check neutral patch shifts over one point even when the cast reverses without changing spread.
- Verify skin on the vectorscope and waveform against the matched face. Keep the existing 2° hue, 5% relative chroma and 1 IRE limits. Check the delivery file separately for high-bit-depth excursions.
- Inspect all cuts in motion. Within one light, review increases in cut differences and changes in signed anchor differences above 3 IRE for shadows or midtones, 5 IRE for highlights or 0.025 normalized upper chroma. Check relative neutral shifts over one point. Different lights still require playback review. Whole-frame changes can reflect framing and movement.

These thresholds trigger review. Never force different scenes to identical scope levels. On a flag, isolate the offending stage by bypassing it, check LUT input and output transforms, reduce the mix or trim the affected shot, then rerender and repeat. Hold approval until each flag is corrected or an intentional difference is documented with measured evidence. Missing evidence remains unverified. Record the report path, anchor IDs, exceptions and timeline playback decision at finish.

### iPhone HLG preview

Apple camera evidence plus agreeing BT.2020 HLG tags (9/18/9), limited 10-bit HEVC, enables offline identification. Keep HLG separate from SDR groups. For an SDR audition use `travel_python "$pipeline" hlg-preview original.mov study.mov --ffmpeg /path/to/ffmpeg` with local zscale, tonemap, libx264 and h264_metadata support. The preview fits within 960 pixels and uses a fixed Mobius shoulder. Verify highlight detail and intended display rendering. Never apply a second input transform or substitute this preview for original footage. The live template writer holds HLG pending manual validation.

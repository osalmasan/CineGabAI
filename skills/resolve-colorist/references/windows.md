# Lift a moving face

Prefer a feathered Power Window for local adjustments. Track it only when needed. Check edges at motion extremes and crossings. Reserve Magic Mask for complex contours, hair or changing occlusions that simpler shapes cannot isolate. Record the reason before solving. For precise isolation follow [automatic drift and spill checks](../../../docs/adaptive-isolation.md) before accepting a tracked version.

Use after balance and base exposure when the background already looks right.
For adaptive tracking review, follow docs/adaptive-isolation.md in the CineGabAI checkout. Use ShotProbe for one diagnostic per distinct shot state and score all regions together. Include solve generation and repairs in the live revision. Discard uncertain evidence and verify final playback separately.

Keep a matching control render. Verify isolation and the exact clip, grade version,
node path and transforms as in [node management](nodes.md). Never mask an existing
global correction to do this. Preserve the template. Use an unused serial corrector
on an authorized local copy, or hold if none is safe.

1. Pick a clear frame. In Color, select the dedicated face node and confirm the
   active outline and node tools. Add a circular Power Window, shape it to the
   face and soften the edge. Inspect the matte around hair, foreground objects
   and the wall. Check the node that actually acquired Power Windows.
2. Use Tracker → Window in Clip mode. Start with pan and tilt for translation.
   Add zoom or rotation only when motion warrants it. Track forward to the last used frame, return
   to the reference frame and track backward to the first used frame. At an
   endpoint only the remaining direction is needed. Check the first and last
   frames and scrub the entire matte for gaps. Repeat for every moving window,
   including inverted protection. Verify source rate, retimes and sizing. Review occlusions, reflections and rapid moves in Frame mode.
   Repair drift manually. If the face leaves, animate the key out or end a
   source-aligned local overlay at exit over the untouched base. Match source
   cadence. Retrack after trimming or copying a grade. Shape alone proves no motion.
3. Raise face exposure gently while monitoring skin texture, channel clipping,
   noise, shadow direction and the surrounding light. Compare to a matched shot.
   Avoid a fixed skin target. Check for halos and brightening on objects crossing
   the face. Reshape or add a holdout if needed. Review the full cut in motion.
4. Use native panels when scripting lacks these controls. Never substitute a global
   lift or claim successful tracking from node metadata. If UI access is unavailable,
   use a separate tracked overlay only on an authorized copy with a verified
   render path as below. Otherwise leave the grade unchanged.

## Weak neutral or mixed illumination

Keep the original global balance when a reference is tinted, clipped, noisy or
unidentified. Compare another material and a shot in the same light. In batch
marks set `neutral_verified` to true only after physically identifying and
cross-checking a neutral. Two distinct sampled frames are also required.
Follow the review row's `balance_action` even when there are no numeric flags.
An exposure improvement cannot clear a balance or skin hold.

Measure cheek patches before, during and after the move. Compare face luma to
a lighting anchor and background, independently of skin hue. Preserve practical
warmth and colored light. If chroma or signal is weak, report luma only, retain
the hue hold and avoid any automatic tint correction.

For a reversible overlay fallback use a matched full-resolution, retimed,
pre-look Rec.709 render with identical framing. Never feed log or DWG into
`scripts/face_rescue.py`. Supply one track per face with local zero-based
`[frame, x, y, horizontal_radius, vertical_radius, opacity]` keys in pixels.
Trace both directions, split at occlusions and fade at exits. Use
`matte(tracks, frame, width, height)` for straight alpha and `lift(rgb, amount)`
for normalized RGB before the identical look. Pick the smallest useful lift
from measurements. Keep the same output transform once. Bypass the lift first
and check parity against the base. Inspect every frame for spill, noise and
edges. Recheck skin vectors, parade, waveform, clipping and adjacent cuts after
the look and reload. Preserve linked overlay media. Report this as a keyed
matte, never as native window tracking.

## Check matched renders

Use identical SDR Rec.709 constant-rate renders with matching timing, codec,
levels and resolution. Mark the control independently in decoded pixel coordinates.
Example for a 48-frame render with the face visible through frame 31

```json
{"frames":48,"centers":[[0,400,250],[16,500,250],[31,550,0]],
 "radius":[90,110],"subject":[[0,390,260,6],[16,490,260,6]]}
```

Centers are zero-based frame, x and y. Add marks at changes in direction.
Radius gives horizontal and vertical half sizes including feathering. Subject
entries add a square patch half size to frame, x and y. Sample visible skin
at multiple points in the move. Run from the skill directory with PyAV and NumPy.

```sh
python3.12 scripts/window_check.py base.mov tracked.mov marks.json
```

Hold on a nonzero exit. The check linearly interpolates the boxes. It flags
outside-box RGB changes above 8 codes peak or 0.5 mean absolute per frame
on an 8-bit scale, any change before or after the marked interval, new patch
clipping or patch luma increases below 0.03. These are review thresholds for
a visible lift on matched proofs. They do not determine correct exposure.
Inspect inside each box visually, especially between samples and at the exit.

## Check skin on the vectorscope

After balance and face exposure, save a matched control. In Resolve Color open
Scopes → Vectorscope or expand Scopes to Quad View. Enable the skin tone
indicator when available. Check the full frame, then isolate diffuse skin with
a temporary check window or qualifier and Highlight. Verify that the scope
actually follows the isolation. If it does not, rely on isolated render samples
for numbers. Exclude eyes, hair, lips, highlights, makeup and occluding objects.
A face window may include all of these. Clear Highlight and any temporary
isolation before judging or rendering the full image.

Compare hue direction and radial spread to the same person in comparable light.
Keep natural blush and differences between lit and shaded skin. A line is a
guide, never a complexion target. Hold if lighting or reference quality is
uncertain. For a repeatable cast, test a narrow Hue vs Hue adjustment with
protected neighboring hues on an isolated copy. Check saturation separately.
A small RGB trim in a known tracked correction is another option when the
whole region needs it. Verify the window, track and output transform survive.
Inspect lips, hair, camera edges, noise and the transition into shade in motion.

To review a hue trim, use the tracked exposure render as base. Add
`"skin_reference":[0,395,278,5]` to the marks object above, replacing the
example with a separate trusted base skin patch in the same coordinate format
as subject. Mark comparable skin on at least two frames and rerun the command.
Use only matched SDR Rec.709 proofs. The script computes chroma radius and
angle from mean decoded RGB, counterclockwise from positive Cb toward Cr.
These are render measurements, independent of Resolve scope scaling.

Skin mode replaces the lift check. It rejects clipped, very dark, bright or
near-neutral patches. Review flags cover hue moving farther from the reference
by over 0.5 degrees, luma changing by over 0.01 or chroma radius changing by
over 10 percent, plus the usual spill checks. A clean report can include an
unchanged grade. Compare actual values and full-frame playback before choosing.

## Tracked protection for stronger looks

When pushing a look, keep the technical match available. Use an inverted, feathered native Power Window to keep the creative adjustment off moving faces. Check the actual signal path and render control first. Never paste motion from a different edit. For [scene-referred grading](pipeline.md#scene-referred-grade), use the tracking checks above and the scene trials there. The numbered recipe below is for matched display-referred SDR only. A scene-referred grade needs its own verified input, working space and display rendering. Do not use a display waveform value as a universal 18% gray target.

1. Use the [native HSV and protected finish](grade.md#protected-density-workflow) through its **skin** stage only. The guard and warm key act across the full frame. Keep HSV saturation at the validated 1.02 for this recipe. Compare matched, HSV, guard and skin proofs. Stop if the base itself damages a face.
2. Add a separate serial RGB corrector after the skin LUT. Invert a soft circular or elliptical Power Window around the face. Verify the excluded region with Highlight. In Clip mode follow step 2 above for forward and backward tracking. Inspect hair, the jaw, occlusions, both ends, and the frame when a subject exits. Use separate windows for independent motion. A shared ellipse is suitable only when it covers all intended faces without suppressing important background color. Check secondary faces and hands visually.
3. On an isolated proof copy, measure the key. Replace only the outside node LUT with the black probe, render, then use the white probe and render. These are diagnostic passes only. Use the same edit and grade, no later nonlinear processing, no title overlays and identical Rec.709 levels. White minus black estimates the fraction receiving the look. Audit the complementary protection at the marked faces. Inspect the trajectory in motion. A moving center alone does not prove tracking. A static or missing mask, mean patch protection below 95%, or a subject change requires review. Split or retrack where necessary.
4. Replace the probe with the chroma trial, then separately with the dense trial. The latter adds subtractive luminance shaping outside the window. Both use a warm roll-off. Never stack them or leave probes enabled. Check the actual grade against the matched reference and adjacent stages. Verify new per-channel endpoints, skin hue, chroma, luma, true neutral references and intentionally colored background patches separately. Compare the same objects across moving frames. Document changes to marks and retain the first readings. Hold unverified shots at the match.
5. For pillarboxed footage inspect the bars separately from active-picture scopes. If the toe lifts baked black bars, measure the bounds. Where DCTL is supported use an independent final blanking node after the look. Verify its geometry, black levels, edges and active picture again. Recheck the selection after a project reload. Preserve the matched footage, project and required LUTs.

Run the helper from the checkout with the offline environment. Supply unique local output names. The window tracker is operated in Resolve. The scripts create assets and inspect proofs.

```sh
win=skills/resolve-colorist/scripts/window_grade.py
travel_python "$win" diagnostics probes
travel_python "$win" matte regions.json Black.mov White.mov matte.json
travel_python "$win" cube chroma.cube --chroma-only
travel_python "$win" cube dense.cube --strength 1
travel_python "$win" bars "$width" "$height" "$left" "$right_exclusive" > bars.dctl
travel_python skills/resolve-colorist/scripts/density.py validate regions.json matched.mov graded.mov review
```

Use the standard pipeline marks with the active crop and independently marked skin at multiple times per subject. The matte report measures only these patches. An exit status of 1 means review the reported flags or incomplete inputs. No numerical pass alone grants creative approval.

# Grade a sequence in Resolve

CineGabAI uses the tools already available in Resolve. No commercial LUTs or additional purchases are required.

Use this as a shot plan until edits are authorized and the recovery checks in resolve-post-production pass. If a tool is unavailable, give the operator a timecoded instruction and mark the result unverified. Never claim to have inspected a scope from a thumbnail.

## 1 · Trace the image before moving a wheel

Write down the camera gamut and transfer, RAW decode where applicable, data levels, timeline space, display path and delivery target. Check monitoring separately from export tags. A laptop viewer preference does not establish delivery gamma. Follow the pipeline reference in cinematic-look-director for source-specific checks. Hold an unknown input.

- **Existing managed project** — verify the input assignment per clip, working space and output rendering. Leave those conversions with the project. Inspect group, timeline and clip nodes for duplicates.
- **New unmanaged test with known sources** — a useful arrangement is an input Color Space Transform (CST) from the verified camera pair into DaVinci Wide Gamut / DaVinci Intermediate, corrections there, then one output CST into the agreed display space. Check where tone and gamut mapping occur. Test highlight roll-off and saturated edges. Do not silently change the project to get this layout.
- **LUT or PowerGrade already present** — inspect its expected input and resulting output, including hidden compound nodes. A log-to-display LUT already renders the image. Adding it after a display CST breaks the signal path. Leave an undocumented transform unresolved. Reuse a verified structure with fresh shot decisions, never a whole grade across cameras.

## Subject exposure and shot matching

Decide what needs to read in the final image. [Jacques Crafford’s public Sony S-Log3 lesson](https://www.youtube.com/watch?v=eWNeYWGDvY8) discusses the trade between shadow detail and highlight latitude. His [grading curriculum](https://jacquescrafford.shop/grading-course-enroll) places scopes and balance before look creation. The following proof protocol and review tolerances are CineGabAI design choices. Never transfer camera meter offsets or log code values to a finished Rec.709 image.

| Intent | Compare | Preserve |
|---|---|---|
| Portrait | Same person, same side of face in comparable light | Complexion and highlight texture |
| Sunset or silhouette | Lit rim or a patch of sky beside the sun | Warm gradient and deliberate dark outline |
| Neon street | Legible sign or key-lit detail | Colored lighting and deep shadows |
| Beach | Subject in the same light | Texture in sand, surf and clouds |

Keep direct light sources, specular glints and deliberately black areas outside protected texture patches. Do not use a colored wall as a neutral. When the subject changes, find a shared object or separate the lighting groups. Do not compare unrelated faces.

For each shot in the [pipeline marks](pipeline.md), keep the existing crop, skin, faces and neutral checks. Add these fields before the first trial. Example for a 48-frame opening shot with a verified, tracked face and important window detail.

```json
{
  "scene": "window light",
  "look_anchor": true,
  "exposure_ref": {"name": "traveler key cheek", "patches": "skin"},
  "protect": [[0, 840, 190, 8], [47, 846, 185, 8]]
}
```

- Choose exactly one explicit anchor per lighting group, including returns. Reuse its reference name only for comparable detail. Keep the anchor at zero offset. The match pass flags an anchor that moves by more than 3 IRE even when every shot moves together.
- Use `"skin"` for a single marked face or supply `patches` as an array of `[timeline frame, x, y, radius]` in full-resolution pixels. Track the same detail at the first and last frame and through lighting changes. Use one subject patch per sampled frame. The optional `protect` array checks additional texture anywhere in the shot.
- For an intentional difference on another shot, record e.g. `"offset_ire": -8, "reason": "subject turns away from the window"` inside its `exposure_ref` before evaluating. This preserves a signed difference relative to the anchor. Use another scene for a lighting transition.
- Run `pipeline.py check --batch match before.mov matched.mov marks.json` in the local media environment. Repeat with `look matched.mov styled.mov`. Keep the same marks. Only use aligned, video-range SDR Rec.709 display proofs. These are decoded RGB luma estimates on a 0–100 scale, never live native scope observations.
- Read `shots[].exposure` for before and after subject medians and signed anchor deltas. A positive residual means brighter than planned. Review residuals over 3 IRE in either direction and same-light exit-to-entry jumps over 3 IRE after offsets. Hold missing anchors, mismatched references and unverified edges. Existing unmarked match plans require new evidence. Marked exposure and look passes repeat the check.
- Inspect any channel reaching maximum or black floor in marked detail, including pre-existing loss. Review the numeric samples against real texture. The offset never clears clipping, skin, balance or look flags. If the face alone drifts, consider a local correction. If the whole subject and credible neutrals move together, investigate the transform and lighting first. If only the look breaks continuity, trim that stage. Check the actual cut in motion before acceptance.

## 2 · Build the smallest useful tree

First [map the graph and affected shots](nodes.md). On an isolated, recoverable version, label nodes by purpose. Read this as signal flow for the unmanaged example. Omit empty stages and respect the actual input requirements of every tool.

```text
input CST → balance → exposure trim → local corrections → scene look → output CST → [SDR trim] → False Color (monitor only)
                                      │
                       optional parallel branches
                      face / background / bright area
```

This is one possible new layout. Keep existing trees intact. If EXP precedes BALANCE, revisit EXP after balancing, then verify the downstream result. Serial nodes see previous changes. Feed independent secondaries from the same balanced image into a parallel mixer when a hue move would otherwise disturb another key. Use a layer mixer for an explicit foreground override. Inspect the matte and mixer sockets. Only test bypass on an authorized recoverable version and restore the recorded states. Keep a temporary check node for skin sampling. Clear its isolation and verify the full image before rendering.

Use early noise reduction only for a visible problem and only if available. Evaluate sharpening and grain separately at delivery size. Leave them off by default. CineGabAI's SDR look shaders require bounded Rec.709 gamma 2.4 **after** a verified display rendering. They cannot occupy the scene-look slot above. In a managed project use a separate normalized SDR proof if necessary.

## 3 · Match the light across a cut

1. In Lightbox, scan a scene for the shot that jumps out. Group by actual light. Pick a readable anchor containing a recurring subject and surface. Flag deliberate changes such as entering shade or cutting to a memory. For one shot compare early, middle and late frames.
2. In Split Screen compare selected clips, then narrow to a pair. Find corresponding detail such as a shirt, pavement and a textured shadow. Use the waveform’s qualifier focus to locate each area. Place reference lines at the anchor levels. If framing or backlight changes, compare only surfaces that still mean the same thing.
3. Set rough exposure so the subject and reference surfaces can be evaluated. Try a broad Offset move for a uniformly bright shot, or HDR Global with its working space verified. If matching the blacks sinks the face, undo that move. Separate the ends with lift and gain, revisit gamma or pivot, and check the face again. For a narrow bright range, preview an HDR zone and feather its falloff. A clipped source has no hidden texture to recover.
4. Decide whether the scene calls for neutral whites or colored light. When a neutral is reliable, check it on the RGB parade. Inspect each face separately on the vectorscope. Exclude lips, reflections and mixed edges. Check hue direction and saturation against the same person in comparable light. Preserve complexion and motivated casts. Use the histogram to spot channel pileups, and CIE chromaticity for gamut questions. Different compositions can produce different traces even when the cut works.
5. After white balance, [refine exposure on the subject](neutral.md#refine-exposure-after-white-balance). Recheck skin, neutral surfaces and adjacent shots.
6. Compare the pair at speed. If only a bright patch jumps, use a feathered local correction. If the lens turns into flare, set dynamic keyframes around the change on its own correction node. Inspect the in-between frames and both ends for pumping. Leave intentional changes in light intact.

**Example** — a phone wide and a camera close-up share a walkway at sunset. Use the better-exposed wide for the path and the clearer close-up for the face. Confirm each transform independently. After matching and testing a shared look, a hillside may still shift orange between shots. Isolate the hillside, check for spill onto skin, then watch the cut without a split. If the difference disappears at speed, stop.

## 4 · Choose a correction by the defect

| Observation | First test | Reject or revise if |
|---|---|---|
| The subject disappears into a busy room | Trace the existing light direction. With a broad, soft Power Window, extend the natural falloff into the background. | The face seems spotlit or an edge follows the camera. |
| A face moves through a similarly colored background | Start on a clear frame. Constrain the qualifier with a window, track both ways, and repair drift around occlusion. Check the matte and the normal image in motion. | Hair sparkles, edges chatter, or a hand entering frame picks up the correction. Soften the change or simplify the selection. |
| A small hue shift affects a whole color family | Try Hue vs Hue, then Hue vs Sat. For finer separation test the Color Warper with nearby colors pinned. | A garment, reflection or complexion shifts with the target. Restrict the area or back off. |
| A hazy angle cuts to a clear one | Wipe against the clear angle. If lowering Offset darkens the face but leaves milky shadows, reset it. Test Soft Light on its own node from zero key output, increasing gradually. | Check highlight headroom, skin saturation and window detail again. Remove the blend if it crushes texture or erases intentional mist. |
| Noise shows up only after lifting shadows | Compare a restrained spatial pass early in the tree with the untreated frame. Inspect movement and natural blur before considering temporal processing. | Skin turns waxy, dark texture crawls or motion trails. Avoid compensating with global sharpening. |
| Chart and eye disagree | Check chart model, patch alignment, glare and lighting. Compare the gray, white and dark patches against scopes and the actual subject. | A chart match neutralizes deliberate light or clips a channel. Recheck decode and primaries before considering RGB Mixer changes. |

For an object that crosses similar colors, try a tracked shape first. If Magic Mask is already available, inspect the isolation around crossings, correct bad frames and retrack after upstream changes. When neither method holds, reduce the correction. A subtle stable result is preferable to a precise still with a flickering edge.

Use node Key Output Gain to trim a creative correction. Where a look depends on several transforms, compare the complete branch with a clean path that ends in the same color space. Never fade a technical conversion into an incompatible signal.

## 5 · Design the look on the matched sequence

Choose a story reason, the first thing the viewer should see and one color to preserve. Retain the balanced comparison under the same display transform. Try one change at a time on the anchor and the hardest neighboring shot.

- **Contrast and separation** — shape the light already present. For a warm memory by a window, preserve the direction of the rim light, lower a competing bright patch and warm the lit detail slightly. Check that the face still reads naturally. Allow the memory to differ from the present.
- **Split tone** — locate the subject's tonal range on the waveform. Anchor it on the channel curves. Try cooling lower mids while protecting deep blacks and bright whites. Inspect a neutral ramp for abrupt bends or contaminated endpoints, then return to the image. Check multiple complexions.
- **Density** — if greenery distracts from a traveler, test a small hue shift, then a separate saturation trim. For richer color, start with [native HSV density](#native-hsv-density). Compare against simple desaturation. Check skin, fabric and leaves in shadow. Stop if texture disappears.
- **Film emulation** — check the print transform’s input and output before use. Separate tone and palette from grain and halation. If the face reddens, compare with halation off and restrict the effect to brighter highlights or omit it.
- **Texture** — compare with and without each effect at delivery size. An optional slight RGB channel displacement can soften a clinical edge in a memory sequence. Inspect faces, contrast edges and titles for colored fringes. Keep it out of technical matching and skip it when the lens already supplies the character.

## 6 · Prove it across the cut

Compare balanced, restrained and full versions with the same frames, transforms and playback speed. Use an existing authorized still for an image wipe when split screen makes small details hard to judge. Revisit the Lightbox for new outliers. Check the hardest transition in both directions, then play the sequence in story order. If the mismatch appeared only after styling, trim that stage before revisiting balance.

Check the rendered proof in the intended viewing path. Compare against the timeline at matched timecodes, including levels, tags, highlights and motion. Resolve a player or tagging discrepancy before regrading. Follow cinematic-look-director’s acceptance checks and keep the critic’s copy blind.

Record a short entry per lighting setup in the existing finish evidence. Keep detailed notes in the project journal.

```text
Scene / anchor ID + timecode / adjacent ID + timecode
Input → working → output / display / intentional difference
Mismatch + scope observation / version, node and change / protected detail
Clean vs styled playback / decision + remaining issue / recovery route
```

Example proposal — Pier A at 00:00:08:12 to Pier B at 00:00:10:03. The face matches but the rail jumps brighter. Compare the rail on the waveform and test a soft window on B. Keep the sun glint. Hold until the window stays off the moving hand and the rendered cut has been reviewed.

## Required scope readings

At every technical pass and again with the look enabled, record matched values
before and after. Use the relevant scopes even when the image appears correct.
State source, timecode, region, output transform and units. Label native Resolve
observations separately from decoded render measurements. Hold verification if
the required values or reliable references are unavailable.

- Exposure uses waveform. Record subject level, shadow and highlight levels,
  clipping and the intended lighting difference. Check changes over the shot.
- White balance uses RGB parade. Record R, G and B on diffuse neutrals under
  the subject light plus an independent check. A plausible wall can show drift
  but cannot certify absolute neutrality. Report that distinction.
- Skin uses vectorscope hue and chroma on matched skin samples plus waveform
  luma. Protect the existing subject reference through styling. Reduce the look
  or constrain it when the face changes. Keep tracking and mask edges in view.

For a portrait at the start of a matched full-frame SDR Rec.709 video-range
proof, run from the skill folder with PyAV and NumPy

```sh
python3.12 scripts/look_scopes.py control.mov look.mov marks.json
```

Example marks for a 48-frame portrait followed by protected footage

```json
{"frames":144,"end":48,"subject":[[0,400,210,6],[16,490,250,6]],
 "neutral":[[0,100,200,8],[16,105,198,8]]}
```

Replace marks with verified frame, x, y and half-size in pixels. End is exclusive.
The tool reports per-frame luma percentiles (1, 50, 99), black and clipped
fractions, RGB means and skin vectors using [these units](windows.md#check-skin-on-the-vectorscope).
Levels are normalized 0–1. Review flags include increased black or clipped area
over 0.05 percentage points, median movement over 5 points, relative channel
drift over 2 points, skin hue over 2 degrees, chroma over 5% or luma over
1 point. These are preservation checks for a subtle look, never exposure or
complexion targets. Verify timing, actual scope traces, motion and unsampled
areas separately. A clean report alone cannot establish correct white balance.

## Match cameras across cuts

Start with a protected hero shot. Log the native capture tags, actual transforms,
data levels, local grade versions and active image bounds for each camera.
Resolve input labels alone do not prove capture gamma. Never apply a log conversion
twice. Preserve the existing creative reference and duplicate the sequence.
Use independent camera trims. Balance first, then shape exposure and chroma.
Review the final output through the actual look, including every cut.

For the same scene, match common surfaces, faces and light direction on aligned
stills. For unrelated scenes, judge continuity only. Keep a darker interior,
brighter daylight or cool dusk when motivated. Treat differences in frame-wide
statistics as diagnostic. Do not equalize histograms. Check scene changes on
both sides of the edit and inspect the waveform tails for new clipping.

Run from the skill directory with PyAV and NumPy on aligned, constant-rate,
video-range SDR Rec.709 exports of identical timing and dimensions

```sh
python3.12 scripts/camera_match.py control.mov candidate.mov shots.json
```

Example with absolute zero-based frame numbers, normalized active bounds and
provisional neutral checks in full-render pixels [frame, x, y, half-size]

```json
[{"id":"reference","frames":48,"crop":[0,0,1,1],"check":[[12,150,300,6]]},
 {"id":"second","frames":48,"crop":[0.345,0,0.655,1],"check":[[60,540,462,5]]}]
```

Mark actual visible surfaces, including an independent check where possible.
Exclude sidebars. The first shot must match pixel for pixel. Record the RGB
parade patch means, waveform luma percentiles 1/50/99, clipped and pure-black
fractions, and the 90th percentile Rec.709 Cb/Cr radius on a 0–1 code scale.
Radius describes chroma strength, not hue. Recheck skin separately if a face
changes. Shot summaries are medians across frames. Cut deltas compare the
outgoing and incoming frame. Review any increase in exposure or chroma jump.
Hold on flagged changes, including a black or clipped fraction increase above
0.0001, or a neutral channel spread increase above 0.01. Inspect actual scopes
and playback too. A clean report cannot certify a match or camera calibration.

## Carry one look across matched cameras

Use a duplicate of the matched sequence. Check clip, group and timeline processing
including overlays. Keep the first shot as the already styled reference. Verify
that every other active path has the same display encoding and no existing look.
Place the exact look once on a separate serial node after each camera trim in
the intended space. Preserve the reference and verify LUT path, enabled state,
trim readback and node order. A baked mix already includes its strength.

For a bounded unit-domain 3D cube, pass the LUT as the optional fourth argument
to the camera match command. Use a control with the reference already styled and
the other shots matched but unstyled. Supply the same timing and codec on both
proofs. Prefer 4:4:4 for small skin regions. Add a skin array to each relevant
shot, for example `"skin":[[48,636,315,3],[60,632,325,3]]`. Mark comparable
diffuse skin on multiple frames. Empty skin arrays mean unmeasured. Report this
even if the rest passes. Review changes over 2 degrees hue, 1 point luma or 5%
relative chroma. Check the full face and edges in motion too.

For non-reference frames, look_errors lists sampled mean absolute RGB errors
in 8-bit codes against zero, one and two applications using trilinear interpolation.
Flag ambiguous results or a single-pass error over two codes. This checks output
consistency, not node identity. Inspect scope flags separately. A warm highlight
can trigger neutral drift. Compare the patch with the intended transform and
document any retained shift. Never relax a limit to clear a flagged look.

## Native HSV density

For the default [scene workflow](pipeline.md#scene-referred-grade), keep creative work upstream of display rendering. Use native HSV first for an explicit SDR density finish. Preserve the matched grade. In a verified SDR finishing path after matching, use a separate local serial node on the isolated candidate. Keep technical transforms, output and other looks identical. Confirm the signal at this position. Never add a second CST for a baked render. Revalidate other working spaces separately.

Run `travel_python skills/resolve-colorist/scripts/density.py` to locate the hash-verified local unity still. This prints a path only. Apply the still only to a fresh empty local graph on an isolated copy with the match already baked or upstream. A DRX can replace a whole grade. Keep existing node trees intact. If the local asset is missing, configure and verify a new serial node manually. The legacy `hsv` command generates a DCTL and is excluded from the default workflow.

1. Select **Color Space → HSV** on the node. Under **Channels** turn off 1 (hue) and 3 (value), keeping 2 (saturation) enabled. Confirm both menus or use a previously verified native grade on a fresh, empty target. A node name or the absence of a LUT cannot prove the configuration. If selection is unavailable, hold native validation. Never count a DCTL render as a native test.
2. Start at unity. Compare a small master Gain increase against bypass at identical frames. Avoid fixed global boosts. When straight gain clips saturated colors, test a gentle saturation curve that tapers at high saturation. If necessary use a separate downstream RGB node for headroom. Inspect for raised blacks or lost contrast and recheck skin. Check vectorscope hue, radius and face exposure, even though HSV value is held constant. Inspect neutral patches and preserve intentional scene lighting. Compare texture, shadow detail and highlights in motion.
3. Render matched and candidate proofs with the same timing, crop and levels in video-range Rec.709 ProRes 4444 (12-bit YUV 4:4:4). Use the pipeline marks format. Run the following from the checkout.

```sh
travel_python skills/resolve-colorist/scripts/density.py validate marks.json matched.mov native.mov review-01
```

Review summary.json and hsv.json. The standard RGB24 scope checks are supplemented by a per-pixel comparison in unclamped RGB reconstructed from 12-bit video. New high or low channel endpoints inside the active picture trigger a hold even if other pixels recover. These counts include possible codec rounding. They are warning signals, not proof of detail loss. Check the waveform and parade at flagged frames. Never claim existing clipping was repaired by an unchanged result.

4. For any new clipping, skin hue shift over 2°, absolute normalized luma shift over 0.01 or relative chroma shift over 5%, reduce the gain or constrain the node and render again. Protect faces with a tracked exclusion when needed. Keep the matched version if unsafe or uncertain. Record skipped shots separately. Unreliable patches, missing evidence or unchanged output do not establish a successful density adjustment. Only compare alternatives when requested.

## Compare color density

After matching, compare independent branches from one control in the verified display-referred Rec.709 path. Keep the camera transforms identical, remove other creative changes from the experiment and never stack the three methods for a comparison. Use clean local nodes on an isolated copy. Match export settings, shot order, timing, scaling, levels and frame rate. Check frame alignment visually. A baked SDR proof only tests this finishing position.

* **HSV saturation** — On a fresh serial node set Color Space → HSV. Under Channels disable 1 and 3 and leave only 2 (S) enabled. Start at unity, adjust master Gain gently and compare against bypass. Verify a neutral ramp and hue before using on people. Alternatively generate the explicit SDR DCTL below and apply it as the only operation in a fresh default RGB node on a compatible installation. It scales S, caps S at one and preserves HSV hue and value mathematically by scaling each channel’s distance from the maximum. It passes out-of-range pixels through. HSV value does not guarantee unchanged waveform luma. The DCTL and GUI paths require independent validation. Keep the source with the project.
* **RGB Mixer** — Test a luminance change for chosen colors. A reproducible warm-color test adds 0.02 × (B − R) to each output with Monochrome and Preserve Luminance off. Rows in RGB order are (0.98, 0, 0.02), (−0.02, 1, 0.02), (−0.02, 0, 1.02). Watch cool highlights and warm faces. Record a Monochrome plus Luminosity composite as a separate recipe if used.
* **ColorSlice** — Start from zero density. Test a small adjustment such as 0.01 and hold the other parameters fixed. Check skin exposure even if hue stays stable. Prefer selective background slices or a tracked exclusion when a master change darkens the subject.

Run in the offline travel_python environment. Use the pipeline marks format with a skin patch on two or more frames per visible subject. Add a nonempty skin_hold reason on any shot with doubtful tracking. The script never modifies Resolve. Use a new output directory each time.

```sh
density=skills/resolve-colorist/scripts/density.py
travel_python "$density" dctl 1.03 > unique-hsv.dctl
travel_python "$density" compare marks.json control.mov hsv.mov mixer.mov slice.mov review-01
```

Read summary.json and each full report. A nonzero exit means hold. Missing summaries are incomplete. Verify the actual settings and frame content separately. The three reports use the same matched control. Compare the median of frame-level 90th percentile vectorscope radii with waveform low, mid and high values. More chroma and lower brightness can each change perceived richness. No single value proves density. Inspect texture, cuts, shadows, gamut, clipping, parade neutrals and movement. A skin-only pass leaves all other warnings active. Hold any unreliable face or a marked change over 2° hue, 0.01 normalized luma or 5% relative chroma. Reduce the adjustment or protect the subject and rerender before approval. Keep the original match when no candidate passes. Never infer a universal winner from unequal control strengths.

## Protected density workflow

Use this when the brief asks for richer color. Preserve the approved technical match. Name the intended colors and mark a background object, a credible neutral and visible faces independently. A saturated object moving farther from the vectorscope center can be desirable. A lower waveform value on the selected hue may add density even without increased chroma. A deliberately colored object, tinted wall or aquarium water is unsuitable as a neutral. Do not force colored lighting to gray. If a genuine neutral is missing, record that uncertainty and hold automatic approval. A deliberate change to white balance requires its own creative reference and review.

Use native HSV first in the verified matched SDR path. This specific recipe expects channel 2 alone, uniform gain 1.02, zero offset, unity power, normal mixing, and no other changes upstream of the finishing LUT after the match. Validate the actual response on the current build. Use a fresh downstream RGB node. In an experiment with a baked SDR match the two nodes are local to each clip. Avoid placing a display-referred LUT directly in a scene-referred graph.

1. Render the control and the native HSV test. Keep failed trials isolated. Work from the matched control on each test.
2. Test **guard** to soften RGB extremes. Check new channel endpoints. The roll-off costs some contrast near black and white.
3. Test **skin** to protect warm hues by approximately reversing the known saturation gain inside a soft chroma key. This key can also protect warm scenery and can miss skin under colored lights. Check moving faces, including bystanders. Track a local exclusion where needed or retain the match.
4. Test **density** to increase selected color separation while tapering neutral, shadow and highlight influence. Inspect foliage, blues and saturated reds for lost texture. Highly saturated reds can overlap makeup or skin.
5. Test **tone** to lower colorful midtones selectively. Check face exposure, contrast, nearby shots, dark detail and highlight roll-off. Lower strength when necessary. A weaker setting still includes the guard and skin key.

Each 65-point LUT already contains the preceding LUT operations. Replace the LUT in the second node for each test. Never stack these LUTs. Generate into a new folder beside the proofs and retain the actual LUT with the project. The commands generate assets and validate existing renders. They never change Resolve.

```sh
scripts=skills/resolve-colorist/scripts
travel_python "$scripts/rich_color.py" tone tone-v1.cube --strength 1
travel_python "$scripts/density.py" validate regions.json matched.mov tone.mov tone-review
```

Use the same command for guard, skin and density, changing the stage and paths. Compare each stage to the matched control, inspect adjacent changes, and render the actual final selection again. For each shot optionally add background marks in the same [absolute frame, x, y, radius] format as skin. Follow the object across frames. In hsv.json inspect frames[].background for the mean patch vector radius, relative chroma change and normalized luma change. The additional outside_warm_key reading follows a fixed subset of the reference pixels. Very weak patch vectors below 0.02 have no relative percentage. No global chroma target guarantees a good look. Use the native HSV limits above and record unchanged fallback shots separately.

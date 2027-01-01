---
name: cinematic-fusion-director
description: Use when directing native Resolve Fusion transitions, building editable Fusion node graphs or comparing transition timing with HyperFrames on travel footage.
---

Check the host registry and project target. In Portable audit transferred graphs for AI tracking, surface and camera dependencies before accepting a render. Follow [Resolve editions](../../docs/resolve-editions.md).

# Direct a transition in Fusion

For revisions follow [native effect verification](../../docs/adaptive-workflow.md#verify-native-effects). Declare full effect ranges, group overlapping checks and compare duplicated effects against independent control frames after reopening. A matching local and full render alone cannot establish that a tracker survived duplication.

Start with a clean cut. Identify the eye trace, gesture or scene change the effect should carry. Prefer Edit controls for simple transitions. For custom transitions use an editable Fusion graph with timeline MediaIn sources and live masks, motion and keyframes. Loader sequences are prototypes until relinked and verified. Use cinematic-hyperframes for a separate rendered comparison or web animation. Keep the clean cut on a tie. Keep the soundtrack and source frames fixed.

| Recipe | Frames at 30 fps | Extra moving sequences in order | Subject alpha | Motivation |
|---|---:|---|---|---|
| triptych | 63 | 2, left and right | — | Hold the destination in the middle, then widen |
| mosaic | 54 | 20, row major from top left | A | Surround a returning face with memories |
| silhouette | 12 | 0 | B | Telegraph the next subject with a warm shape |
| smear | 12 | 0 | — | Join two matching horizontal sweeps |
| burst | 52 | 9 | — | Compress a run of action inside a red frame |
| carry | 14 | 0 | A | Change place before releasing the subject |
| inset | 18 | 1 | — | Turn a small memory into the next view |
| prelap | 14 | 0 | B | Let a person arrive just before their location |
| landing | 48 | 5 | — | Resolve a burst into a sustained shot |
| frozen-cutout | 18 | 0 | B | Announce a landmark or face four frames early |
| subject-flicker | 18 | A only | A | Accent one detail within a continuous shot |
| speed-ramp | 36 | 0 | — | Carry matching action through a fast cut |
| tile-wipe | 42 | 0 | — | Reassemble one incoming scene in staggered cells |
| strip-reveal | 18 | 0 | — | Open two vertical windows along architectural lines |

## Build outside Resolve

Use the [media environment](../../docs/setup.md) with NumPy and Pillow. From the checkout run the following with a new private output path. Replace folders with approved, aligned PNG sequences starting at p0000.png. Keep the same resolution, color interpretation, frame rate and start moment for every sequence. Include every frame even when the source is initially hidden.

```sh
./cinegabai fusion frozen-cutout cutout.setting A B --matte personB
./cinegabai fusion subject-flicker pulse.setting A --matte towerA
./cinegabai fusion speed-ramp walk.setting A B
./cinegabai fusion tile-wipe grid.setting A B --columns 5 --cadence 2
./cinegabai fusion strip-reveal street.setting A B
```

Defaults are 1920 × 1080 at 30 fps. Set --size 3840 2160 --fps 29.97 for matching UHD material. Use the offline media environment. Direct invocation via python3.12 fusion_director.py also works with NumPy and Pillow installed.

## Direct the five native variants

- **Frozen cutout** freezes B and its alpha at the midpoint. Four output frames before that cut, a single additive accent leads into three held frames. Inspect highlight clipping. Remove the accent by setting Accent Blend to zero.
- **Subject flicker** needs only A and its matte. Two one-frame white pulses highlight a detail at three frames before and one after the midpoint. The second is weaker. Avoid flashes around faces or large bright areas. Use a steady hold for flash-sensitive audiences.
- **Speed ramp** uses two TimeStretcher curves. A accelerates from normal speed toward 3× and B settles back to normal. Select enough continuous motion on both sides. Review the pose at the actual sampled frames. To finish on the Edit page, add speed points across the final 55% of A’s output and first 55% of B’s output, ease the speed curves toward the join and match the midpoint cut. Keep audio independent.
- **Tile wipe** defaults to five columns by three rows, scattered, with one frame between arrivals. Use --columns 3 for a center-first grid and --cadence 2 for a slower reveal. A single incoming plate stays synchronized across every cell.
- **Strip reveal** opens two narrow masks over B, then widens them to fill the screen. Align the windows with doorways or street signs. Avoid bisecting a face.

## Prepare the matte

Supply a straight RGBA matte sequence with opacity for the specified person. Use a checked roto export or local segmentation. Inspect hair, hands and crossing objects. Reject a slipping edge. Replace Subject with a keyed Polygon mask in Fusion if necessary. These graphs composite supplied masks. They do not generate tracking data. No Studio-only tools are required by design.

Use --start for the composition's first frame. The command prints duration at the supplied rate. Keep generated settings private because Loaders reference absolute paths. Regenerate after changing resolution, frame rate, handles or source location.

## Verify in the host

Treat generated settings as experimental until verified in the target Resolve build. Get approval before switching projects. Record the original project, page, timeline and playhead. Stop if rendering or another session is active. Create a separate project and a fresh composition matching the indicated frame range. Paste the setting text in the Fusion node editor and connect TravelResult to MediaOut. Check each Loader advances, Bitmap uses alpha and mask edges stay clean. If a Loader is unsupported, replace it with the corresponding aligned MediaIn. Inspect the BezierSpline keys and adjust timing around the cut.

Compare a rendered pass against the clean cut and HyperFrames at normal speed, half speed and frame steps. Check first and last frames, subject continuity, crop, border thickness, blur edges and hold duration. Record any offline media, clipped edges or dropped frames. Restore the original view. Keep all measurements and media private. Report simulations separately from Resolve renders.

For any moving mask, cutout, tracked insert or foreground mosaic, follow the [tracking and roto gate](../cinematic-effects-director/references/tracking.md) before approving a render. Check interior gaps and compare each affected frame with the source.

For a moving subject that loses detail, follow [the adaptive Studio mask workflow](../../docs/adaptive-isolation.md#moving-crops-in-fusion). Test a simple window first. On Free and Portable use editable polygons. Verify the active branch and compare independent limb and accessory labels before accepting.

For difficult moving subjects, use [quality-first refinement](../../docs/adaptive-isolation.md#quality-first-refinement). Follow multiple landmarks. Use the [moving matte checks](../../docs/adaptive-isolation.md#correcting-a-moving-matte) before accepting corrections. Try [local contour protection](../../docs/adaptive-isolation.md#selective-contour-protection) before a second solve. Keep diagnostic EXRs offline.

For occlusions, changing silhouettes or separate accessories, use [visible contours and independent fallback](../../docs/adaptive-isolation.md#visible-contours-and-independent-fallback). Track each part from the source, split hidden boundaries, label valid islands and reserve independent patches for every fallback frame. Keep a failed or unverified guard on hold.

For [editable transitions](../../docs/transitions.md) follow the shared plan. Treat Loader templates as prototypes. Confirm active source links and a reversible control change after reopening.

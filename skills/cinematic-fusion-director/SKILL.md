---
name: cinematic-fusion-director
description: Use when directing native Resolve Fusion transitions, building editable Fusion node graphs or comparing transition timing with HyperFrames on travel footage.
---

# Direct a transition in Fusion

Start with a clean cut. Identify the eye trace, gesture or scene change the effect should carry. Use a free Fusion graph when the editor needs adjustable motion, masks or timing. Use cinematic-hyperframes for a separate rendered comparison or web animation. Keep the clean cut on a tie. Keep the soundtrack and source frames fixed.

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

## Build outside Resolve

Use the [media environment](../../docs/setup.md) with NumPy and Pillow. From the checkout run the following with a new private output path. Replace folders with approved, aligned PNG sequences starting at p0000.png. Keep the same resolution, color interpretation, frame rate and start moment for every sequence. Include every frame even when the source is initially hidden.

```sh
python3.12 fusion_director.py triptych /tmp/example.setting A B left right --size 1920 1080 --fps 30
python3.12 fusion_director.py carry /tmp/carry.setting A B --matte personA --size 1920 1080 --fps 30
```

Supply a straight RGBA matte sequence with opacity for the specified person. Use a checked roto export or local segmentation. Inspect hair, hands and crossing objects. Reject a slipping edge. Replace Subject with a keyed Polygon mask in Fusion if necessary. These graphs composite supplied masks. They do not generate tracking data. No Studio-only tools are required by design.

Use --start for the composition's first frame. The command prints duration at the supplied rate. Keep generated settings private because Loaders reference absolute paths. Regenerate after changing resolution, frame rate, handles or source location.

## Verify in the host

Treat generated settings as experimental until verified in the target Resolve build. Get approval before switching projects. Record the original project, page, timeline and playhead. Stop if rendering or another session is active. Create a separate project and a fresh composition matching the indicated frame range. Paste the setting text in the Fusion node editor and connect TravelResult to MediaOut. Check each Loader advances, Bitmap uses alpha and mask edges stay clean. If a Loader is unsupported, replace it with the corresponding aligned MediaIn. Inspect the BezierSpline keys and adjust timing around the cut.

Compare a rendered pass against the clean cut and HyperFrames at normal speed, half speed and frame steps. Check first and last frames, subject continuity, crop, border thickness, blur edges and hold duration. Record any offline media, clipped edges or dropped frames. Restore the original view. Keep all measurements and media private. Report simulations separately from Resolve renders.

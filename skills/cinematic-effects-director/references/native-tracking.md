# Native Fusion tracking

Use a separate authorized timeline and a verified backup. Keep the reference and later comparisons on the same source frames, cadence and mix. Confirm the target item, open its Fusion page and verify the active composition contains the intended node. Isolate shots at cuts. These helpers in [roto.py](../../../roto.py) expect zero-based compositions.

## Point and attachment

1. Use a distinctive detail that will stay on the same object. For one feature, connect Tracker Position1 to a Merge Center with a separate offset Transform upstream. For rotation and scale use two spaced features with a stable baseline, inspect both paths and test Match Move with foreground over background.
2. Create a point branch and call `start_point(comp, tracker, (u,v))` with normalized bottom-left coordinates. Wait for Fusion to finish before switching pages. Poll later with `point_path(comp, tracker)`. Reject partial solves and stationary defaults on moving footage. Verify start, middle, end and crossings via `check_anchors` with independently measured bottom-left pixel coordinates.
3. For a disappearing feature, inspect the last good frame and append a nearby detail on the same moving surface using `append_at=frame`. Step across the join. On the tested build TrackForwardFromCurrentTime steps one frame. TrackForward with an explicit time runs the remaining range. Never treat an accepted command as a solve.
4. Use `attached_keys` for existing corrected pixel outlines, connect Polygon Center to Position1 and write the local keys to its Polyline spline. Preserve holes separately. Avoid applying motion twice. Confirm the live link by checking Center values against the path after reopening and inspecting the actual composite.

## Plane and other motion

- Trim to a clear start. Run `start_plane(comp, tracker, vertices, width, height)` on a single textured rigid plane in top-left pixels. Keep occluders outside. If a tree or person contaminates the patch, reset the reference or split the range. After solving call `create_transform`. Verify its Track shares the solved spline, inspect non-bogus keyed matrices, then feed the mask through Planar Transform into the Merge effect mask. Animate an opening independently. For a sign insert, audition Corner Pin and check each corner.
- On Studio, for bending fabric, test Surface Tracker with a mesh. Align the patch at the reference, preserve texture, refine softness and inspect folds. For real parallax test Camera Tracker with simple geometry before lighting the insert. Use only available tools.
- On Studio, distinguish Color Magic Mask clicks and per-frame paint from Fusion stroke corrections. Step across holes, correct locally and recheck invalidated frames. Use keyed polygons at extremes, then inspect midpoints recursively. Track narrow face windows. Keep broad environmental windows stationary when justified.
- Match light direction and contact, then match blur length to the source. A soft atmosphere mask tolerates more error than a hand. Check source identity and color transforms before balancing exposure, contrast and skin. Restore originals for final edge and sync checks.

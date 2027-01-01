# Tracking and roto gate

From the checkout use [roto.py](../../../roto.py) for editable work. The live operator owns Resolve. Use the installed OpenCV and NumPy environment for offline tracking. If unavailable, use native tools and manual inspection. Keep footage and solves private.

1. Prefer tracked Power Windows for soft corrections and Fusion Polygons for simple cutouts. For drift or spill use [adaptive isolation](../../../docs/adaptive-isolation.md). Seed manually, then use `roto.magic(clip, seeded=True, complex_edge=True)` or `roto.branch(comp, "person", complex_edge=True)`. Track both ways, correct and regenerate after retiming.
2. For walls and signs use `branch(comp, "plane")`. Outline one plane, set reference time, solve both ways and connect Planar Transform to the intended mask. Inspect all four corners. A disconnected analysis branch is insufficient.
3. For a detail use `branch(comp, "point")`. Set pattern and search boxes, check the motion path and attach the output. For an offline fallback use `track(reference_gray, current_gray, vertices, (x,y,w,h), mode)` with plane or point. Use short spans, reset on occlusions, catch ValueError and re-anchor. Never reuse the last good coordinates silently.
4. Rotoscope independent regions in source pixels. Use `refine(alpha8, add=[path], remove=[path], feather=1)` and `contours(alpha8)`. Apply each subtract flag in hierarchy order. Split clips when holes open or close. Pass each region's `spline_keys(paths, width, height)` to its Polygon Polyline spline SetKeyFrames. Confirm local frame origin and animated readback.
5. Check hair, fingers, rails, fabric and gaps against black and white. Match motion blur to the plate and feather once at output scale. Keep ground contact and shadows or move the replacement boundary. Use a clean cut when recovery fails.
6. Decode every affected frame at matching scale. Feed independent corrected alpha and aligned RGB plates to `audit(source, plate, alpha8, rendered)`. Inspect loss, spill, weak contrast, boundary chatter and abrupt area changes. No automatic pass for missing evidence or a self-derived matte. Compare original, revised and clean action at speed and stepped. Require editable connections, no repeated source time and final A/V sync. Report native solves, baked spline keys and manual approximations separately.

For native solves use the [Fusion operator steps](native-tracking.md). Confirm the tracked output actually drives a visible result.

For tracked composites record edit with `--tracked`. Require [decoded tracking evidence](tracking-verification.md) before reporting success.

[Refine moving masks](../../../docs/adaptive-isolation.md#quality-first-refinement). Check hands, accessories and inverse crop keys after reopening. Retry once, verify the native fallback or hold.

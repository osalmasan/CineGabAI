# Fusion compositing

Confirm source dimensions, trim range, frame origin, color and alpha. Work on a verified independent composition. Use a separate branch per operation. Preserve MediaIn and the existing output chain.

- Point tracking. Track a distinct feature near the target. Attach a Transform or Text+ position using the tracked path. Include rotation and scale only when supported by the points. Stop at occlusions and resume with a new segment.
- Planar attachment. Feed the plate to Planar Tracker. Choose a sharp reference, outline a textured coplanar patch, exclude passing people and track both ways. Use Corner Pin for an authorized screen insert or a generated Planar Transform for a label. Retain reflections, perspective and motion blur. Check drift at start, reference and end.
- Behind a subject. Merge title over plate, then merge the original subject back on top through an animated Polygon. Follow motion with tracking, refine hair manually and inspect alpha against light and dark backgrounds. Hand timing and lettering to travel-motion-designer.
- Cleanup. With permission, patch an incidental distraction using a clean adjacent frame, tracked mask and matching noise. Preserve factual events. For a map, use original route geometry and animate the verified journey in order. For 2.5D depth see camera-effects.

Cache only after checking alignment. Reinspect with proxies disabled. Keep editable node labels and a bypass path. If tracking drifts across a cut, split the shot or place a static label in negative space.

Use the [tracking and roto gate](tracking.md) for moving masks and attachments.

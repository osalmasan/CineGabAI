# Verify the moving result

For tracked work declare `--tracked` on `record … edit`. This persists through revisions. Run `travel_python playback.py OUTPUT FPS FRAMES MASTER --tracked` on each final export. Keep private evidence beside the output at `OUTPUT.tracking.json`. The ordinary playback command also checks a present sidecar. A successful solve, cache file count or native graph alone never clears this check.

Use a clean full-length export with identical source frames and grading, without the tested inserts. Supply ordered samples for every frame of each visible test interval. Boundaries are zero-based and end-exclusive. Example for a short test:

```json
{"clean":"clean.mov","shots":[
  {"kind":"mask","start":0,"end":2,"samples":["a.npy","b.npy"]},
  {"kind":"surface","start":2,"end":4,"samples":[[300,200,24,16],[306,205,28,19]]},
  {"kind":"camera","start":4,"end":6,"samples":[[500,300,80,18],[506,302,80,18]]}
]}
```

- For masks use 2D uint8 NumPy maps at delivery size. Label protected foreground 255 and exposed high-contrast lettering or insert 0. Use 128 elsewhere. Annotate both sides of the moving contour from the source and unobstructed graphic. Include occlusion changes. Check gaps, hands, hair and edge chatter at speed and stepped.
- For surfaces project the graphic footprint from independent garment seams or landmarks. For cameras use static scene features independent of the solve. Samples give center x, center y, width and height in output pixels. Evaluate scale, changing aspect and displacement throughout. Inspect internal bending and lighting separately.
- Isolate overlapping effects in separate passes. The checker detects channel changes above 48 levels. Avoid low-contrast fades as measurement targets and inspect them manually. Require meaningful evidence for every effect. Never derive expectations from the output under test. Stop on uncertain reference, failed frames or disagreement with visual review. Repair and rerun on the exact delivery.

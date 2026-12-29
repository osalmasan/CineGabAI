# Protect the peak

Read camera cadence, clip interpretation, timeline rate and audio sync. Check for variable frame rate, baked slow motion, prior retimes and repeated frames. Use an isolated draft. Avoid changing shared Clip Attributes.

For constant-rate, forward, one-source-frame-per-record-frame playback run from the skill folder

```sh
python3 scripts/cue.py slow 48 24 0 48 24 120
```

Inputs are interpreted fps, timeline fps, source in, exclusive out, source peak and relative record peak. Use exact rates such as 60000/1001. Here 50% maps source [0,48) to record [96,144). If already interpreted at 24 use 24 as input and 100%. Validate available frames and space before and after. Preserve the actual sound transient separately. Check frames 119–121 and adjacent cuts. Frame indexing starts at zero.

For changing speed mark entry, protected action and exit. Use Retime Controls to add speed points. Compress redundant travel, ease into a constant section around the event in Retime Curve, then remap the peak and recheck total duration and ripple. The constant calculator cannot certify a ramp. RetimeProcess alone selects interpolation. Test nearest first, then frame blend or optical flow on a short render. Reject split fingers, doubled spray, warped rails and cadence jumps. Reduce slowdown if synthesis fails.

For hyperlapse align a stable landmark and watch flicker. Use freeze or reverse only as an intentional memory device. Avoid reversing speech or implying a false event. Prefer a sound bridge to artificial trails on busy backgrounds.

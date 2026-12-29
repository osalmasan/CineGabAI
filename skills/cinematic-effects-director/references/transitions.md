# Connect two places

Mark movement, gaze, horizon and the audio lead on each side. Play straight first. For centered, even, same-rate normal-speed overlaps run `python3 scripts/cue.py join 12 6 6` from the skill folder with duration, outgoing tail and incoming head in frames. Require fits=true and enough visible clip length. Check odd, asymmetric or retimed overlaps directly. A straight cut uses zero extra frames.

- Hidden cut. Choose the darkest/fullest cover in both shots. Partial cover needs a real overlap, a visible edge that sweeps across and aligned perspectives. In Fusion put B behind A in Merge. Animate a Polygon on the foreground alpha following the moving edge. Confirm which side reveals B. Match feather to existing blur. Check hair, signs and spill frame by frame. If the edge never finishes crossing, abandon the wipe.
- Whip, spin or zoom. Match the vector and center, cut at peak blur, land on a stable subject. For small gaps keyframe Transform over 3–6 frames each side with overscan. If pans oppose, use a neutral detail or let motion settle. Avoid invented rotations.
- Sky, water or time change. Align skylines or an architectural anchor first. Try a hard match at a splash, or a short Dissolve for elapsed time. Day to night needs matching geography. Test a light leak only on an existing flare. Reject double horizons or bright pulses.

For a reusable Fusion transition expose two image inputs and one output. Animate blend with Anim Curves across edit duration. Test short and long placements for clipped motion.

# Check the encoded result

Use the offline travel_python environment in the repository README. From the skill directory run

```sh
travel_python scripts/soundcheck.py 1030 30 clean.mp4 candidate.mp4
```

Supply the actual picture frame count and exact fps (e.g. 30000/1001). Expected samples per channel equal round(frames × 48000 / fps). Each file needs one 48 kHz stereo stream and at least 400 ms. If decoded lengths disagree, inspect padding, offsets and drift before trusting a comparison. Verify picture timing and content independently.

The checker reports integrated LUFS and maximum true peak in dBTP from the local FFmpeg ebur128 filter, padding the last 100 ms window with silence. Mono loss compares average stereo power to the mono fold. Listen for cancellation. This diagnostic cannot establish intelligibility. Use [EBU R128](https://tech.ebu.ch/publications/r128) descriptors with the actual delivery brief. For local reviews aim for at least 1 dB true peak headroom after encoding. Recheck after gain changes.

Apply audition_gain_db to the respective playback copies only. Compare matched passages blind where possible. Listen through joins in stereo and mono. Check dialogue, timing, loops, pumping, tail truncation, peak headroom and sync at head, middle and tail. Audition on headphones and small speakers when available. Report untested conditions. Compare clean, effects-only and scored options when attribution matters. Log meter deltas separately from one-time setup and prompt-size estimates.

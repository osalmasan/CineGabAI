# Targeted cleanup

Use the offline travel_python helper in the repository README. Run from the skill directory on 48 kHz stereo WAV stems. Keep the original and preserve start, sample count and sync.

```sh
travel_python scripts/refine.py Location.wav
travel_python scripts/refine.py Score.wav --plan voice.json --out ScoreB.wav
travel_python scripts/refine.py Location.wav --plan clicks.json --out LocationB.wav
```

## Find repeats

Check the returned pairs of start times and correlation, then compare a second either side and verify against the cue sheet. The scanner uses gain-normalized 400 ms mono windows on a 1/30 second grid. It keeps the strongest match per offset above 0.83, showing up to eight. Use repeats(x) for the full list. It can miss shifted or masked copies and flag steady motors or intentional motifs. For long films split into short scenes and check recurring source ranges across scenes.

Retain deliberate callbacks. Replace the second distracting copy with unused cleared ambience from the same space, preserving action and sync. Crossfade for 100–400 ms and verify mono. Never move a spoken line to imply a reaction.

## Lower competition

Listen to location alone and confirm the voice or laugh. Mark seconds relative to lock, beginning inclusive and end exclusive. Use this voice.json on the music or competing bed only. This is cue-driven ducking. It does not infer speech from volume.

```json
{"voice":[[10.1,12.4],[12.3,13.7]],"depth":4,"attack":0.12,"release":0.35}
```

Depth is positive attenuation in dB. The dip begins before the cue and releases after it. Overlaps take the stronger reduction. Merge short gaps if the score pumps. Listen for syllables disappearing or music dropping out.

## Tame a transient

Spikes reports the ten strongest candidate times and dB above the local peak median. Inspect the 5 ms window and surrounding action. Protect key hits and dialogue. Use clicks.json on the offending stem. The third value is dB reduction.

```json
{"repairs":[[23.328,23.345,5]],"protect":[[23.48,23.62]]}
```

Both channels share the envelope with an 8 ms lead and 45 ms release. Protection overrides reductions. This reduces peaks without reconstructing clipped samples. Compare at equal loudness, check adjacent breaths, then sum stems once and rerun soundcheck on both encoded mixes. Report remaining defects even if the flag count falls.

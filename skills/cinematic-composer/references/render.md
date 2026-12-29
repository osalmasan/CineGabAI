# Original note renderer

From this skill directory use Python 3.12. The optional macOS renderer needs Swift, AVFoundation and the installed CoreAudio gs_instruments.dls. No audio hardware playback or external service is required. On another system import your own score into a local DAW.

Create original JSON. This one-note smoke test is intentionally short.

```json
{"fps":"30","frames":60,"notes":[[0,1,24,60,92]]}
```

Each row is zero-based General MIDI program, relative start frame, exclusive end frame, MIDI pitch and velocity. Fractional frames are allowed. For NTSC use exact fps such as "30000/1001". Leave room for release. Do not overlap a pitch on the same program. Use fresh paths.

```sh
python3.12 scripts/score.py cue.json events.json
swiftc scripts/render.swift -o /tmp/travel-render
/tmp/travel-render events.json new-stems
```

Only pass compiler output to the renderer. Check each 48 kHz stereo float WAV for onset, duration, headroom and tail. Trim no leading silence. Filename is program number. Check instrument attack by ear. Add subtle timing and velocity changes to avoid robotic repeats. Place mixer automation on separate groups. Re-render after changes. Master with the cinematic-sound-designer checks.

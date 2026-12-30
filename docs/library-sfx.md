# Library-first sound design

Start with the sound of the place. Ask once whether the editor already has a library and which folders are cleared for this film. A missing disk is a reason to reconnect, never permission to replace its contents. Keep projects and media outside Git.

> Check my existing effects first. Let the crowd carry the market. Give the move into night one dry mechanical accent. Protect voices, show three candidates at most and leave silence if none fit. Keep my original mix.

If the editor has no packs or requests an isolated test, use [zero-library mode](zero-sfx.md). It bypasses registered libraries and requires no Earshot installation.

## Optional free setup on macOS

Use the normal CineGabAI setup plus Git, uv, Python 3.12 and FFmpeg. The existing local HyperFrames FFmpeg installation is also recognized. These commands install [Real SFX](https://github.com/Clipwing/skills/tree/edbefcbc3474869e6cc1e8a7ca583b0efd0dab7e/skills/real-sfx) and [Earshot](https://github.com/Leonxlnx/earshot/tree/613c86743cc912c1dbbbf7a8c54ac472184b5b05) outside the repository. Review both upstream licenses and model terms. Allow several GB for dependencies and models. Setup downloads public code and weights. Analysis runs offline. No keys, hosted inference or uploaded audio.

Run once from the checkout. If already installed, skip to doctor.

```sh
(
  set -eu
  umask 077
  home="$HOME/.local/share/cinegabai-audio/current"
  mkdir -p "$(dirname "$home")"
  mkdir "$home"
  cd "$home"
  git clone --filter=blob:none --sparse https://github.com/Clipwing/skills.git real
  git -C real sparse-checkout set skills/real-sfx
  git -C real checkout --detach edbefcbc3474869e6cc1e8a7ca583b0efd0dab7e
  git clone https://github.com/Leonxlnx/earshot.git earshot
  git -C earshot checkout --detach 613c86743cc912c1dbbbf7a8c54ac472184b5b05
  uv venv --python 3.12 .venv
  uv pip install --python .venv/bin/python './earshot[listen]' av
  HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_XET=1 .venv/bin/earshot doctor --fetch
)
./cinegabai sound doctor
./cinegabai sound status
```

Check for Real SFX, FFmpeg and both cached models. If setup is unavailable, keep using manual library auditions and the existing [sound checks](sound.md).

## Choose a library

Use a separate `CINEGABAI_SOUND_DB` file for a film with different rights. The default private index is `~/.local/share/cinegabai-audio/library.json`. It remembers paths, usage declarations, hashes, features and search scores. Keep it private. Register each approved SFX-only WAV directory separately. Repeat add to refresh changed files. Avoid whole drives, musical loops and folders with mixed permissions. Never assume an existing license covers distribution.

```sh
./cinegabai sound add "$HOME/Sounds/Clicks" --user-local "My private clicks"
./cinegabai sound add "$HOME/Sounds/Air" --user-local "My field kit"
./cinegabai sound search "dry mechanical switch click"
```

If there is no library, explicitly run `./cinegabai sound no-library`. For gaps, prioritize clean location recordings. Only generate when justified. For example, in an existing private work directory run `./cinegabai sound make 'soft whoosh' air.wav --gap 'no short air tail'`. Put the returned record in a JSON array in rights.json beside the WAV. A recording record can look like this.

```json
[{"file":"steps.wav","source":"recorder take 8","license":"user-local","tags":"stone footsteps"}]
```

Allowed labels are user-local, generated, CC0 and CC-BY. Include credit for CC-BY. Declare accurate provenance. Private tests confer no publication rights. Use `./cinegabai sound fallback /path/to/folder` for this manifest only, then `./cinegabai sound search "soft air" --gap "missing air tail"`. Use a separate folder for each tier.

## Spot, audition and mix

Use a constant-frame-rate clip with audio up to 120 seconds. For longer films use locked excerpts. Run `./cinegabai sound spot cut.mp4` and optionally append `--fx report.json` per silent HyperFrames mix report with a timeline-relative cue. Check the same fps and frame origin. The detector proposes picture changes and audio onsets. Speech-band energy estimates busy intervals and can miss speech or flag music. Listen and correct protect ranges for dialogue, sync sound and musical hooks. Quiet grades and overlays default to silence.

Search narrows by filename and tags to 12 candidates per query. Real SFX measures recordings and Earshot ranks audible similarity. Exact word matches take precedence. Rephrase vague queries for large packs. Audition locally and substitute the returned file and id below. A z score measures prompt fit, never quality. Use the same gap reason in fallback cues. Keep only approved cues.

```json
{"fps":"30/1","frames":300,"protect":[[12,57]],
 "cues":[{"frame":150,"query":"dry mechanical switch click","file":"click.wav",
          "id":"0123456789ab","seconds":0.5,"db":-24}]}
```

```sh
./cinegabai sound mix cut.mp4 plan.json proof
./cinegabai sound review proof "dry mechanical switch click"
```

Frame zero is the first image. Protection uses half-open intervals. The trimmed effect peak aligns to frame. Gain is peak dBFS before protection and headroom. The mixer rejects changed selections, repeated recordings and overlapping events on the same stem. Use fresh output directories. Check ledger.json for fully suppressed cues. The original stays on A1. Import Library.wav on A2 and Details.wav on A3 at timeline start. All stems are 48 kHz stereo. Mix.wav is a preview. Never stack it with the original. Review writes loudness-matched A.wav and B.wav once and compares local event windows. Listen in context, check mono, true peak and the rendered file. Keep the simpler mix on a tie.

See the [three-treatment test](sound-library-benchmark.md).

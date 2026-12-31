# CineGabAI audiovisual review and creative preferences

From the [agent workflow](agent.md), tell Codex to compare alternate versions, inspect all audio and picture, and log your choices. Keep the originals and the current proofs available. Use the offline travel_python shell function from the [setup guide](../README.md).

## Review silent grading proofs

For a video-only comparison at the journal review step, use `travel_python cinegabai.py mytrip scan --picture-only control.mov grade.mov`. Both files must be silent video streams without audio tracks. Follow the [colorist workflow](../skills/resolve-colorist/references/pipeline.md) for measured scope checks. Use the normal audiovisual scan for a finished film.

## Review an edit

At review, supply every proof together. A rescan replaces this revision's complete evidence set. Check the file count before passing. For a standalone read-only report, use the second command.

```sh
travel_python cinegabai.py mytrip scan "$D/one.mov" "$D/two.mov"
travel_python av_critic.py "$D/one.mov"
```

Use one zero-based constant-rate video and one 48 kHz stereo stream per proof. The scan checks frame and audio timestamps, duration and file identity. It allows up to 4,096 extra audio samples for end padding and analyzes the picture duration. It stores frame-by-frame picture change and stereo RMS, sound attacks, approximate cuts and review prompts under ~/Movies/TravelAgent/SLUG/av-REVISION.json. Passing review requires unchanged files and evidence for that revision. A pass is an editorial decision. The tool cannot know if a proof was omitted from the command.

The analyzer uses consecutive 96×54 grayscale frames. It flags image changes of at least 18 intensity levels above 2.5 times the local median. This measures image change, including camera movement or flashes. It cannot identify gaze or intent. Very still intervals from 0.5 seconds and quiet intervals below −60 dBFS from 0.4 seconds merit inspection. Audio accents are local spectral-flux peaks above the 96th percentile in a mono fold-down. A match is within 80 ms of a candidate cut. This can include speech or an effect. A higher count does not establish better rhythm. Review motion and sound together before approving changes.

## Learning from your choices

Register one contrast before showing the versions. Saying “I prefer B” in the agent session is enough for the agent to record that selection when the pair is unambiguous. Manual equivalents follow.

```sh
python3.12 cinegabai.py mytrip offer coast framing "wide" "close"
python3.12 cinegabai.py mytrip pick coast B
python3.12 cinegabai.py mytrip next
python3.12 cinegabai.py mytrip forget framing
```

Use the same feature and label vocabulary across projects. One vote per project and feature survives. A new choice replaces it. A tie or forget clears that feature for the project. Inspect ~/Movies/TravelAgent/choices.json to see the history. A margin of two distinct projects activates a suggestion. The six strongest contrasts are shown outside review. Opposite votes cancel. Explicit preferences and current instructions win. This is a local heuristic. It does not train a model. No critic verdict is a user vote. Never treat two changes in the same pair as evidence for one feature.

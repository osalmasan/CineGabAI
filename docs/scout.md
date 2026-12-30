# Reference Scout • v1.2.0

Paste a public YouTube, Instagram or TikTok link into a CineGabAI chat. Include the moment you care about and the folder of selects. A new brief containing a supported HTTPS URL loads [cinematic-reference-scout](../skills/cinematic-reference-scout/SKILL.md). The original 16 roles stay available. Ordinary briefs skip the scout.

> Study this transition at 0:26. Tell me what you can see and what is uncertain. Find a way to use the idea with my own footage. Compare a clean cut and two variations. Analysis only.

## Autonomous visual learning

> Learn from this reference clip. Find a day-to-night transition in my waterfront selects. Compare it with a clean cut, check the horizon and keep Resolve untouched.

Enable offline analysis with `./install.sh`. Use short local video files. The first command learns from one example. The second works even after the example is moved.

```sh
./cinegabai ref learn "$HOME/Movies/example.mp4"
./cinegabai ref learn --reuse auto --clips "$HOME/Movies/selects"/*.mp4 --preview "$HOME/Movies/first-comparison"
```

Use a new preview folder outside Git. Substitute a returned ID for `auto` to isolate one example. Add `--shape vertical` to restrict candidates. You can also pass clips and preview options directly to the first command. For an authorized [silent sample](#sample-a-video-with-yt-dlp) use `./cinegabai ref learn "$URL" --sample --at 26`. Event times start at the excerpt. Add the returned sample offset for source time.

Select an idea with `--kind cut|dissolve|dip|open-x|open-y|grid|columns|rows` (one value). Without a filter, the closest match can be a straight cut. A center opening expands along the named axis. The detector measures it against black and the preview opens the incoming picture over the outgoing one. A dip fades through black. Flashes remain observations. A second pass compares energy in nine regions to recover overlapping changes, including cuts under a static overlay. A partial-grid observation keeps missing cells null and cannot drive a preview. Inspect these warnings manually. Moving subjects, low contrast and soft masks can defeat detection. Use excerpts up to 60 seconds and 1,800 frames.

Saved examples contain timing, motion and coarse color in the private library’s `patterns/` folder. Existing examples remain usable. Rescan original files to learn new types. Without clips, automatic reuse summarizes ten records with up to eight events per record. No model training or automatic taste votes. The separate candidate index and authorized sample cache retain their normal behavior.

### Build a four-shot story

> Use my market footage to show a first visit. Start outside, introduce a vendor, move closer to the food and finish on a person. Flag any missing beat. Show me a silent draft.

Use the free offline analysis setup. Choose four to twelve local selects, ideally from the same outing. Each needs a clear interval around its anchor. The first reference with at least two detected hard cuts supplies the two pairs of visual targets. Use a specific reference ID to control the choice.

```sh
./cinegabai ref learn example.mp4 --story discovery --clips selects/*.mp4 --brief --preview "$HOME/Movies/scene-01"
```

Choose `discovery` to move from a place to its details, `journey` for movement and arrival or `encounter` for a human interaction. The planner considers four distinct sources with matching orientation. It scores the whole order for recurring motifs, changes of scale suggested by the labels, beat coverage and visual continuity at all three cuts. Each shot lasts 1.2 seconds in the silent 30 fps `scene.mp4` proof. The preview directory must be new and outside Git. Original footage stays untouched.

On supported Macs, Swift runs Apple Vision locally. Each visual label needs support in at least two of three samples at the anchor and 0.4 seconds either side. Face observations provide a separate people cue. Temporary images are removed. For corrections or offline systems without Vision, pass `--notes notes.json`. The file maps distinct candidate filenames to up to twelve lowercase tags each. Entries replace automatic labels for that clip.

```json
{"lane.mp4":["street","market"],"cook.mp4":["vendor","cooking"],"dish.mp4":["bowl","food"],"table.mp4":["people","food"]}
```

The planner needs recognizable themes on at least three shots. See [theme vocabulary](../narrative.py). In brief output, each shot gives filename, anchor seconds and proposed role. `review` lists one-based positions with no expected role. `links` suggests connections across each cut. A null link needs editorial attention. Omit `--brief` to inspect tags, their source and continuity checks. Verify time, geography, identity, actual reactions and cause before describing a real event. A visual association alone cannot establish them.


### Label footage with local Qwen

On an Apple silicon Mac, the optional [Qwen3-VL 4B Instruct 4-bit checkpoint](https://huggingface.co/mlx-community/Qwen3-VL-4B-Instruct-4bit/tree/2fd8dacbdb8f1e54b8c005f081ec5bf79c56376b) runs through MLX. No API key, paid subscription or Ollama installation is required. Allow about 5 GB free for setup, including package caches. Leave memory headroom for other apps. Run these commands from the repository after normal media setup. Only installation needs internet access.

```sh
home="$HOME/.local/share/cinegabai-mlx"
mkdir -p "$home"
test -x "$home/env/bin/python" || uv venv --python 3.12 "$home/env"
uv pip install --python "$home/env/bin/python" mlx-vlm==0.8.6 mlx==0.33.0 transformers==5.27.1
"$home/env/bin/python" qwen_model.py --install
```

Verify an existing installation offline with `"$HOME/.local/share/cinegabai-mlx/env/bin/python" qwen_model.py --verify`. Keep this folder outside Git. Omit `--qwen` to skip the model entirely.

```sh
./cinegabai ref learn example.mp4 --story discovery --emotion wonder --director --qwen --motion-critique --seconds 8 --clips selects/*.mp4 --preview "$HOME/Movies/qwen-scene-01" --brief
```

Try asking “Use local Qwen to label my footage. Let CineGabAI build a discovery sequence around the train arriving, then check motion at the cuts.” Put facts you already know in shot notes. The director uses those notes in preference to automatic labels.

Qwen receives three frames of one moment. It sees no filenames, notes, reference, creative brief or competing cuts. Each request starts fresh in a local worker. Standard mode accepts known subject, action and framing labels. Qwen has no vote on edits. A label cannot establish identity, cause or emotion. Verify movement at playback speed.

For a separate experimental draft, add `--craft` to `--director` and choose a new preview folder. Leave it off for standard edits. Compare the two at playback speed and reject any insert that interrupts the action. Add the same flag to both outline and take if using manual selection without Qwen.

```sh
./cinegabai ref learn example.mp4 --story discovery --emotion wonder --director --qwen --craft --motion-critique --seconds 8 --clips selects/*.mp4 --preview "$HOME/Movies/craft-scene-01" --brief
```

With `--craft --qwen`, the observer uses an expanded subject vocabulary. CineGabAI normalizes synonyms, checks actions against context and ignores model framing suggestions. With `--craft`, CineGabAI estimates framing independently with or without Qwen. It uses detected face area where available, then the spread of image contrast. Concentrated detail can be a sign or texture. A frame full of detail can read as wide. Treat these estimates as clues and check the selected shots. Flat or unclear images can return `unknown`.

The experimental director rewards a middle shot that connects the opening to a changed ending. For example, follow a market view with hands preparing food before revealing the dish. Between similar views, try an insert tied to the same subject. Keep a return when the new view changes the scale or adds information. The director still owns timing and technical review.

Keep `--qwen` separate from `--outline` and `--take` to preserve manual choices. The brief reports `observed`, `cached`, `partial`, `skipped` or `fallback`. Omit `--brief` for coverage, worker statistics and accepted labels on selected shots. Invalid or missing observations leave the usual analysis in place. Validated labels are cached under `observations/` in the private reference library. Changing the pixels, prompt or model revision invalidates the corresponding entry. Older draft votes are never read.

### Try one directing control

Use `--craft-only` with one of the names below and `--director`. Omit `--craft` when using a single control. Keep the same clips, reference, intent and duration, and give each draft a new preview folder.

| Control | What changes |
|---|---|
| `grounding` | Uses the expanded subject and action vocabulary. Requires `--qwen`. Preserves available standard framing labels with a separate observation pass, which can add time. |
| `composition` | Uses face area and image contrast for framing. Leaves subject and action labels unchanged. |
| `progression` | Favors a middle shot connecting the opening and ending. Check that the final image shows a meaningful change. |
| `variety` | Changes how neighboring shots are scored for repetition and related changes of scale. Check whether an insert interrupts the action. |

```sh
./cinegabai ref learn example.mp4 --director --story discovery --seconds 8 --clips selects/*.mp4 --preview "$HOME/Movies/standard-01" --brief
./cinegabai ref learn example.mp4 --director --story discovery --seconds 8 --clips selects/*.mp4 --craft-only variety --preview "$HOME/Movies/variety-01" --brief
```

For local visual labels, add `--qwen` to both commands. Qwen never sees candidate edits or selects a winner. For manual selection without Qwen, keep the same control on `--outline` and `--take`. Leave both experimental switches off to use the standard director.

### Cut around the action

Make a second draft with the same selects and reference. Use new output folders outside Git. This runs locally without Resolve or a model.

```sh
./cinegabai ref learn example.mp4 --director --story discovery --emotion warmth --seconds 8 --clips selects/*.mp4 --preview "$HOME/Movies/base-01" --brief
./cinegabai ref learn example.mp4 --director --story discovery --emotion warmth --seconds 8 --clips selects/*.mp4 --preview "$HOME/Movies/action-01" --temporal
```

CineGabAI samples 17 frames around each candidate moment, compensates for camera translation and looks for movement building, continuing or settling. When handles allow, it keeps time on both sides of the local peak during initial trims and repairs. A still frame can give a moving shot a landing. Unreliable motion gets an unknown label.

Check that the connection reads on screen. For warmth, watch for a human pause after action. For wonder, check for movement leading to a reveal. For nostalgia, look for a concrete motif returning after a different shot. Repeated labels can refer to different people or places. Motion near someone can come from the background. Treat reaction and emotion as editorial possibilities.

For more specific labels, optionally add `--qwen --craft-only grounding` to both commands after local setup. Qwen only observes source frames. CineGabAI chooses the sequence and timing. Use the same settings for outline and take. Leave off `--temporal` for standard timing.

#### Learn from blind choices

1. Make two temporal drafts with different creative choices. Omit `--brief` to retain each full result. Keep a private mapping of drafts to randomized A and B labels.
2. Watch both previews, record a winner or tie, then reveal the mapping. Copy each result’s `temporal.signature` into a private JSON array like this illustrative pair.

```json
[{
  "a": {"continuity": 0.5, "progression": 0.5, "response": 1, "return": 0},
  "b": {"continuity": 0, "progression": 0, "response": 0, "return": 1},
  "winner": "a"
}]
```

3. On a future draft add `--temporal --temporal-feedback "$HOME/Movies/preferences.json"`. Use only earlier reviews. The file is read locally and must fit in 1 MiB. Values range from 0 to 1. The first two describe adjacent subject links and action resolutions. The last two flag a potential response and a returning opening motif. Winners can be `a`, `b` or `tie`. Ties contribute nothing. Evidence shifts each preference by at most 50% in either direction. Inspect `temporal.weights` in the full result. Omit the feedback flag to reset preferences for that run.

### Make an audiovisual director preview

To cut a travel diary, a rhythmic montage or an observational scene, agree on what to borrow from the reference before rendering. Use only the standards the viewer approved. For example, after approval of a diary with a rhythmic build, save the following local profile as `style.json`.

```json
{"approved": true, "standards": ["diary", "rhythm"]}
```

- `diary` favors people, place and a returning subject.
- `rhythm` favors rising movement, gestures and a quieter landing.
- `observation` favors details and a wider reveal.

The profile records an editing preference. It cannot identify a person or establish what they felt. The reference still guides cadence and visual anchors. The profile controls selection among available orders. It does not guarantee a particular shot.

```sh
./cinegabai ref learn example.mp4 --director --story discovery --emotion warmth \
  --clips selects/*.mp4 --seconds 8 --cinema-profile style.json \
  --location-audio sound --preview "$HOME/Movies/review-02" > result.json
```

Use a new folder outside Git. For each select, supply an aligned 48 kHz stereo 16-bit PCM WAV with the same filename stem, starting at the first frame of the select. For example, `selects/pier.mp4` uses `sound/pier.wav`. Use distinct stems. This option requires FFmpeg on PATH. Omit `--location-audio` for a silent concept review. Add it to a standard director run for a matched control. The director never invents missing sound.

The profile enables motion review and temporal analysis. It screens anchors for obstruction, extreme brightness, low detail and short handles, then considers up to three distinct concepts before assembly. It rejects unsupported joins and favors a consistent picture area. Check `cinema.concepts`, `cinema.rejected` and `links` in the full result. If nothing qualifies, supply stronger selects. Use a separate automatic run for this workflow, without `--outline` or `--take`. Optional `--qwen` labels visible content only. Add an earlier `--temporal-feedback` file to apply personal votes.

The silent picture remains in `scene.mp4`. The synchronized `review.mp4` follows the selected trims, tapers audio edges and applies one gain adjustment to the assembled mix. The `av` report verifies full decode and measures audio levels, quiet spans and picture changes. These checks do not judge the story. Listen for speech cut mid-word, abrupt ambience changes and distracting peaks.

Watch both films at speed with sound. For an audiovisual comparison, rate 1–5 in this order — emotional impact, visual harmony, narrative coherence, rhythm and musicality, motivated transitions, originality and professional finish. Judge rhythm against location sound when no music is used. A 3 means adequate, a 4 means a clear strength and a 5 means exceptional. Keep this rubric consistent across every case.

### Review cuts and record personal taste

Use a [local Python environment](setup.md#free-local-optimization) with the media dependencies. Keep the review folder outside Git. For a fair comparison, keep the footage, reference, observation cache, brief and duration constant. Change one control at a time. Save the full JSON result for each temporal preview, without `--brief`.

```sh
travel_python review_gate.py prepare "$HOME/Movies/review-01" \
  --pair first/scene.mp4 first.json second/scene.mp4 second.json
```

Repeat `--pair` for additional pairs in the same command. Only show the viewer the `screen` subfolder. Use silent local previews without identifying slates or metadata. Watch both cuts at speed before voting. Keep `key.json` hidden until choices are final. Record one choice per numbered pair. For example, for a single pair won by B, run

```sh
travel_python review_gate.py record "$HOME/Movies/review-01/key.json" "$HOME/Movies/preferences-01.json" B
```

Use `tie` for an actual tie. Leave an unrated review pending. The command refuses to overwrite earlier feedback. Use the resulting file with `--temporal-feedback` on a future project. This process never modifies a default or updates Qwen.

For repeatable checks, run `python3.12 /path/to/review_gate.py freeze lock.json clips/*.mp4 reference.mp4 brief.json` from the input directory. Run `verify lock.json` there with the same script before each comparison. Include any additional inputs explicitly. A change to a listed file invalidates the lock.

Keep separate footage for calibration, repeated comparisons and unseen validation. Before changing a default, compare paired creativity, story and editing ratings on both evaluation sets. `review_gate.py gate review.json` expects an object with `fixed` and `unseen` arrays. Each case supplies `sources` (stable original recording IDs), `control` and `candidate` (matching lists of seven scores per reviewer in the order above, or legacy triples for creativity, story and editing). List every source and include every case. The check requires improvement in both sets, no category regression and explicit `--human-approved` after review. An exit code of zero indicates eligibility only. The check cannot authenticate votes or identify renamed recordings.

### Compare visual connections and review motion

Use either option separately or combine them with the director. The original ranking remains the default.

```sh
./cinegabai ref learn example.mp4 --story discovery --director --seconds 8 --visual-reasoning --motion-critique --clips selects/*.mp4 --preview "$HOME/Movies/motion-01" --brief
```

- `--visual-reasoning` uses local Apple Vision through Swift on macOS. It compares three frames around each candidate moment, combines visual similarity with subject labels and movement cues, and checks whether an insert connects to its neighbors. Similarity is relative to the current pool. No identity or causal relationship is established. Missing Vision support or indistinguishable features yield `unavailable` and the existing ranking. Temporary analysis images are removed and feature prints stay in memory. You can use this option with `--outline` and repeat it when choosing a take.
- `--motion-critique` needs a render. Omit it during outline review. It checks every low-resolution grayscale frame of each 30 fps proof. It estimates dominant translation, measures local movement after camera compensation and compares movement across cuts. Flags reduce a draft's rank. A chosen take stays locked. Check any flagged reversal, jitter, stall or interrupted action at playback speed. A whip pan or pause may be intentional. Low texture and camera rotation can make translation estimates unreliable.
- In brief output `visual` lists filenames with weak links or reports unavailable evidence. `motion` pairs a zero-based proof frame with a concern. Divide by 30 for seconds. Omit `--brief` for per-pass links, possible reveals, movement peaks and reliable interval counts. Review the original footage separately for focus, dialogue and sound.

### Outline a story before editing

Give the director 3–12 local selects and a local reference with at least two detected straight cuts. Ask for an outline first. It analyzes clips locally and writes no preview.

```sh
./cinegabai ref learn example.mp4 --story discovery --director --seconds 8 --clips selects/*.mp4 --outline
```

Read the directions in order, starting at 1. Each proposes a setup, turning shot and ending. The planner rewards recurring subjects and supported changes, such as preparing food and showing a dish. It penalizes disconnected inserts, reversed preparation and unfinished gestures. These links suggest an edit. Confirm that the shots show the same event before implying cause and effect.

Each shot lists filename, anchor time in seconds and duration in 30 fps frames. A filename in `gaps` marks a weak connection into that shot. For an open montage, look for a missing action, reaction or ending. Supply `--notes tags.json` as described above if labels are missing or mistaken.

To keep the first direction, repeat the inputs and settings exactly, replacing `--outline` with `--take 1` and a fresh preview path.

```sh
./cinegabai ref learn example.mp4 --story discovery --director --seconds 8 --clips selects/*.mp4 --take 1 --preview "$HOME/Movies/market-01"
```

Up to three directions can appear. The number is recomputed from the current footage and settings. Check the returned shot list if anything changed. A chosen direction permits timing repairs while keeping the order. Use `--story-first` with `--director` for automatic selection using the outline ranking. Plain `--director` keeps the original ranking.

### Direct a short scene

Give the director a local reference with at least two detected straight cuts and 3–12 short selects with distinct filenames. Use one orientation and enough usable material for 5–30 seconds. The default is six seconds. Choose a new output folder outside Git.

```sh
./cinegabai ref learn example.mp4 --story discovery --emotion wonder --director --seconds 8 --clips selects/*.mp4 --brief --preview "$HOME/Movies/arrival-01"
```

The director samples each select for movement, reveals and pauses. It tries different scene lengths, links details through color, motion, scale or subject, and penalizes repeated views and continuity breaks. The reference guides color and relative timing. Optional `--beats times.json` takes seconds like `[0.9, 2.2, 4.1]`. A cut can move up to four frames if both shots have room. Use `--notes` for subject tags when local recognition is unavailable or mistaken.

Open `scene.mp4` and compare it with `pass-1.mp4` and any later passes. The critic checks every decoded frame for repeated imagery, exposure changes, motion breaks, loss of local detail and stray cuts. A sudden drop in center detail can flag a possible obstruction. A soft background or an intentional focus pull can trigger the same warning. Review the flagged shot in motion. The director can try up to two revisions and retain an earlier pass. Without `--preview` these silent proofs are temporary. No timeline is changed.

When the first render has a warning, the director tries a slip edit. It moves the source window by up to half a second while keeping the chosen moment, source order, shot lengths and ending. It leaves extra room around tracked gestures. A slip can replace the original only when the decoded proof clears at least one warning and adds none. Check any remaining issues in motion.

In the brief, `repair` shows `slipped` for a verified timing change or `review original` when the original needs attention. A different ending stays available as a creative alternate when one was rendered. Review it separately before changing the story.

Look for `structure` in the brief. A return revisits a setting after a human moment. A reveal moves from a detail to a place. A consequence links complementary cues such as preparation and a food close-up. These are editing suggestions. Check the actual action and context before implying that one event caused another.

When several orders fit, the director favors alternate endings and story structures for the next pass. Omit `--brief` to compare the structures and ordered filenames under `passes`. The selected draft also lists `cues` in shot order. When local tracking is unavailable, a missing cue means the movement is unknown. Tags help with subjects but cannot verify movement.

Each brief shot lists filename, requested source start in seconds, duration in 30 fps proof frames and proposed role. Playback samples the first source frame at or after each requested time. Omit `--brief` for pass rankings, warnings and detected themes. Review the actual footage before assuming a reaction, location or cause. A bridge means the intended story beat lacked a clear match. The ranking measures heuristics only.

### Compare emotional edits

> Give this outing a nostalgic feel. Let a detail from the opening return in the last shot. Keep the original and show me a surprising alternative. Use silent previews only.

```sh
./cinegabai ref learn example.mp4 --story discovery --emotion nostalgia --clips selects/*.mp4 --brief --preview "$HOME/Movies/memory-01"
```

Use any story mode with one intended feeling. Choose a new preview directory.

| Feeling | Editorial approach |
| --- | --- |
| `wonder` | Begin with a clue, accelerate toward a wider reveal and hold the view. |
| `warmth` | Move from a shared activity or detail toward people. Allow more time at the end. |
| `nostalgia` | Echo an opening motif after a change of context. Linger on the opening and closing shots. |

The planner keeps `original/scene.mp4` and, when supported, adds a version named for the feeling and a `counterpoint/scene.mp4` with a different opening or ending. Each silent edit lasts 4.8 seconds. Look at the source order and rhythm, then decide which ending earns the extra time. The intended feeling is a direction for the edit. It makes no claim about how someone in the footage felt.

The brief result identifies the proposed treatment, timing in frames, links, gaps and warnings. Omit `--brief` for all shot lists. A fallback means the evidence was too weak or the differences too small. Try adding a reaction, a wider view or a recurring detail. You can also supply verified tags with `--notes`. Omit `--emotion` for a single standard draft.

### Editorial review

Start with the story beat and compare the proposed transition with the straight cut. For an uninterrupted action, prefer a cut that keeps the movement legible. A dissolve can suggest elapsed time. Reserve a dip for a meaningful pause. Use a reveal when what appears matters. [Adobe on transitions](https://www.adobe.com/creativecloud/video/discover/smash-cut.html)

| Established practice | What the tool checks | What the editor checks |
| --- | --- | --- |
| [Eye trace](https://www.adobe.com/creativecloud/video/hub/ideas/what-is-continuity-editing-in-film.html) | Distance between face-based attention estimates or edge centroids | Follow the eyes and point of interest through the cut |
| [Continuity and match on action](https://learnaboutfilm.com/film-language/sequence/) | Opposing dominant image translations | Verify actual action phase, screen direction, eyelines and camera axis |
| [Graphic match](https://www.adobe.com/creativecloud/video/discover/match-cut.html) | Color layout and shift of the strongest horizontal edges | Compare horizon, subject scale, silhouettes and meaning |
| [Composition and visual balance](https://lightroom.adobe.com/academy/principles/composition/off-center) | Detected faces crossing panel seams or overlapping a dissolve | Check expression, negative space and the entire subject during movement |

Pairs require distinct IDs, matching orientation and handles away from other cuts. A per-shot appearance and motion cost over 95 rejects a pair. Up to eight shortlisted pairs receive continuity penalties. The local weights and thresholds are heuristics. No rule forces thirds placement or proves an axis violation. On supported Macs Apple Vision via Swift checks five frames at 120 ms intervals around the anchor. Temporary images are removed after analysis. The editor associates nearby face and index fingertip observations over time. Abrupt position shifts, reversal and cutting just before a hand settles can lower a pair’s rank. Similar movement in the next shot can support a match on action. Motion is a clue to gesture completion. Check whether viewers actually see the destination of a point or the result of an action.

`tracking` reports reliable outgoing tracks on the chosen pair. A pair suffix means both sides have that type of track. It does not establish identity. Empty tracking means insufficient evidence. `hand_check` and `face_check` report whether detectors ran. On other systems or when observations are missing, a concentrated moving area can supply a motion cue. It cannot verify gestures. Review the full interval, especially when subjects overlap or move rapidly. Rescan original files to update older detections.

Pass `--brief` for a compact handoff. Keep the preview path with it. Omit this option for component costs. Review `clean.mp4` and `learned.mp4` at 30 fps without audio. Spatial verification compares switch times against both sources within one frame. Continuous effects are checked against the intended frame pixels across nine regions. For a straight cut both proofs show the same edit. A technical pass says nothing about narrative fit. On a missed pattern inspect manually. On a weak match widen the selects.

## What the client does

A browser-capable agent can inspect visible playback and write a brief observation. The CLI alone can preserve cues, request public metadata and rank local camera shots. It cannot watch a streaming player. Visual analysis uses an authorized local copy or a permitted silent sample. Access varies by account, region and video. No paid service, login automation, video downloader or platform keys are required.

## Terminal workflow

Run `./install.sh` with media analysis enabled. The reference library defaults to `~/Movies/TravelAgent/references`. Use a private folder with `CINEGABAI_LIBRARY` to change it. Set URL and SELECTS to your own public link and local footage directory. Quote links containing ampersands.

```sh
./cinegabai ref scout "$URL" --probe
./cinegabai ref scout "$URL" --at 26 --technique split --shape wide --clips "$SELECTS"
./cinegabai ref list --find split
```

- **Link** saves a normalized address and cue. YouTube watch, Shorts, embed and short links accept seconds or time units such as 1m20s. Instagram and TikTok use an explicit `--at`. Distinct cues have distinct records.
- **Metadata** uses a title from YouTube or TikTok oEmbed when available. Only `--probe` sends the cleaned public video address to the provider. Instagram uses browser observation. A lookup marked “use player” is inconclusive.
- **Reported playback** stores a human or agent account with `--observed "$REPORT"`. This field is self-reported. Check the right video and time before using it. New observations replace the existing report at that cue. The result may retain previous observations on subsequent lookups.
- **Local evidence** comes from the file you associate with the cue. For a copy starting at the beginning, omit the offset. For an excerpt beginning at 24 seconds, use `./cinegabai ref scout "$URL" --at 26 --video "$COPY" --offset 24`. Check local second 2 with the returned local ID using `./cinegabai ref show "$ID" --at 2 --strip "$COPY"`. The local event can be up to one second away. Check its timestamp. A null event means no qualifying detection nearby. There is no automatic split-object detector. See [local analysis](../skills/cinematic-travel-director/scripts/reference.md) for supported events and matching.

## Sample a video with yt-dlp

> CineGabAI, I own this video and can download it. Grab a silent sample around 0:26, show the frames across the cut and suggest three ways to use the technique with my footage. Analysis only.

Install the optional [yt-dlp CLI](https://github.com/yt-dlp/yt-dlp) once with uv. Install FFmpeg and FFprobe or use the existing HyperFrames installation. A supported [JavaScript runtime](https://github.com/yt-dlp/yt-dlp/wiki/EJS) such as Node may be needed for YouTube.

```sh
home="$HOME/.local/share/cinegabai-scout"
uv venv --python 3.12 "$home"
uv pip install --python "$home/bin/python" 'yt-dlp[default]'
```

An existing yt-dlp on PATH also works. With URL set to a supported public link where downloads are permitted, run the following from the checkout.

```sh
./cinegabai ref scout "$URL" --sample --at 26
# Set ID, TIME and COPY from local.id, local.at and sample.path
./cinegabai ref show "$ID" --at "$TIME" --strip "$COPY"
```

Only `--sample` requests media. Without `--at`, the YouTube timestamp applies, defaulting to zero. The eight-second window starts four seconds before the cue or at zero. For example, 26 seconds becomes local second 4. The reported offset is the requested start. Stream seeking and re-encoding can shift frames. Confirm exact timing against an authorized original. A null event means inspect the sample directly.

Samples stay under the private reference library in samples/. Repeating the same source and window reuses the file. Cache hits do not confirm the remote content is unchanged. Use a fresh library to refresh. The scout ignores downloader configurations and plugins, strips unrelated query parameters and requests a video-only MP4 stream below 720p (short edge under 720 and long edge under 1280, including portrait). It rejects audio tracks and files above 64 MiB after transfer. Network traffic can exceed the saved window. Links with only combined audio and video, live streams, unsupported formats and restricted posts can fail. Do not use this feature to bypass display, login or download restrictions. Use permitted playback or supply an authorized excerpt instead.

## Study an inset

If a tutorial frames an example inside an interface, inspect the sampled frames and measure the picture bounds in displayed pixels. Give `fx study` the local center time, window length and left, top, width and height. The region below is an example for one 854 × 480 excerpt. Recheck the bounds for every source.

```sh
./cinegabai fx study "$COPY" --at 1.85 --span 1.3 --region 217 98 420 315
```

Compare the reported nine cell arrivals with the actual frames. The first frame is relative to the window origin. Each row-major cell value is relative to that first change. Watch for grouped column reveals, camera movement and flashes that may also register as a grid.

## Choosing shots

Use `split` for strong left-to-right brightness differences and low motion, `blur` for high frame change, or `overlay` for a quiet upper region and low motion. Each ranks eligible local samples independently, skips detected events and reserves 400 ms of handles. The six strongest distinct sources are paired in order. These are visual proxies. They do not measure mask quality, motion direction, facial placement or similarity to unseen video. Check the actual frames. For a decoded reference with a detected transition, use `ref match` for source similarity.

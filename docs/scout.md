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

[Blind storytelling benchmark](story-benchmark.md)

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

### Visual learning field test

[Latest P0 blind comparison](visual-p0-results.md) compares the published editor with gesture, tracking and layered detection enabled. Both versions recognized the same 12 cuts. Controlled grid recovery was less reliable.

[Held-out blind A/B results](visual-blind-results.md) cover two new references and 48 travel clips. The detector recovered 14 of 22 events. The previous development comparison follows.

A local development comparison used a cached grid tutorial excerpt, a social-video control and 32 seconds of a travel edit. Counted 17 cuts, two center openings, one grid and one column reveal. A correct detection needed the same type and onset within one frame. Two collage updates were negatives. Previous detection found 19 of 21 with two false positives. The new run found 21 of 21 with none. These examples informed tuning. They do not measure generalization. Two additional controlled transitions used held travel frames to validate a dissolve and a black dip separately.

With five moving travel selects, the previous workflow transferred two of seven requested treatments. The extension transferred all seven across six ordered shot pairs. This measures creative range only. In a separate two-shot challenge the proposed grid split faces, and the review favored the cut. For the two directly comparable treatments, serialized JSON measured 585 tokens previously, 646 in full and 150 with `--brief`. Across seven new results the totals were 1,986 full and 553 brief using o200k_base. Counts exclude video, prompts and model reasoning.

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

## Below-720p field check

The live test used yt-dlp with public posts. YouTube yielded eight seconds at 854 × 480. An Instagram control yielded 4.97 seconds at 472 × 840 and no detected cuts, consistent with visual inspection. The travel Reel had no eligible silent stream. The requested TikTok offered 768 × 576 with audio attached. Both of those references were inspected in public players instead. Browser observations are approximate and excluded from frame accuracy. Stream availability can change.

For one manually selected grid window at 30 fps, full-frame study matched five of nine visually checked tile changes within one frame. Isolating the inset matched nine of nine. The whole-clip detector missed that grid. This is a single-case calibration with hand-selected bounds, not an automatic accuracy rate.

The test ranked 18 prior camera candidates. The three diverse automatic pairs used six distinct sources. A creative review of additional camera thumbnails and moving frames produced three different applications using five shots. A foreground title, a center-first day-to-night reveal and a couple matched across locations were compared in a silent 540p proof. The creative choice was a self-review. It did not establish audience preference.

The compact handoff contained the grid measurement, two player observations, three automatic suggestions and three reviewed choices. It took 175 o200k_base tokens versus 1,317 when including all 18 clip summaries, an 86.7% reduction. This measures serialized text only and excludes browser activity, images, reasoning and tool setup.

## Choosing shots

Use `split` for strong left-to-right brightness differences and low motion, `blur` for high frame change, or `overlay` for a quiet upper region and low motion. Each ranks eligible local samples independently, skips detected events and reserves 400 ms of handles. The six strongest distinct sources are paired in order. These are visual proxies. They do not measure mask quality, motion direction, facial placement or similarity to unseen video. Check the actual frames. For a decoded reference with a detected transition, use `ref match` for source similarity.

## Field test

Three real links and 18 camera files were tested. The browser showed changing frames on Instagram and TikTok. YouTube returned title metadata and preserved the 26-second cue, but the account could not play the video. This gives two of three playable references in one session. Visual accuracy at the YouTube cue is unknown.

The three wide queries returned nine pair suggestions, seven distinct unordered pairs across seven eligible clips. All 18 suggested frame positions were decoded and inspected. Two pairs repeated across techniques. A promising opening was checked at five frames on each side. This was a creative self-review of possible edits. No audience scoring, rendering or blind comparison was performed.

Using o200k_base on compact JSON, the three results together used 858 text tokens. Including all 18 candidate summaries alongside the same results used 2,000. That saved 57.1% of the handoff. This excludes screenshots, skill prompts, browser activity and conversation usage. It is not a total session benchmark.

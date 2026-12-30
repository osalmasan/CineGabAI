# Reference Scout • v1.2.0

Paste a public YouTube, Instagram or TikTok link into a CineGabAI chat. Include the moment you care about and the folder of selects. A new brief containing a supported HTTPS URL loads [cinematic-reference-scout](../skills/cinematic-reference-scout/SKILL.md). The original 16 roles stay available. Ordinary briefs skip the scout.

> Study this transition at 0:26. Tell me what you can see and what is uncertain. Find a way to use the idea with my own footage. Compare a clean cut and two variations. Analysis only.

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

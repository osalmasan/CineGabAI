# HyperFrames travel effects

Ask CineGabAI to “Compare a staggered 3×3 wipe with the clean cut into the harbor. Keep both shots moving. Check the music cue, preserve the skyline and leave the clean cut on a tie.”

The [HyperFrames skill](../skills/cinematic-hyperframes/SKILL.md) works with the effects director, motion designer, rhythm editor and critic. It creates original local HTML/CSS animation, renders alpha movies with [HyperFrames](https://github.com/heygen-com/hyperframes) and uses PyAV, NumPy and Pillow for source compositing. No cloud or paid effects are needed. For titles see [hero overlays](typography.md#hyperframes-overlays).

## Setup

Rerun the installer to link the extra skill and enable offline media analysis. Restart the AI client. For actual rendering, use Node.js, Chrome, FFmpeg and ffprobe. Use a private workspace outside Git. The following optional install needs the network once. The tested CLI version is pinned. Keep executables on PATH for later sessions.

```sh
export HF_HOME="$HOME/.local/share/cinegabai-hf"
npm install --prefix "$HF_HOME" --ignore-scripts --no-audit --no-fund hyperframes@0.10.82
export PATH="$HF_HOME/node_modules/.bin:$PATH"
export HYPERFRAMES_BROWSER_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
export HYPERFRAMES_NO_TELEMETRY=1
command -v hyperframes ffmpeg ffprobe
./cinegabai fx list
```

If an executable is missing, install it before rendering. On Macs with Homebrew, `brew install ffmpeg` supplies both media tools. Put TMPDIR on a drive with space for temporary frames. Render one job at a time. The CLI may serialize simultaneous renders.

## Recipes

| Key | Treatment and use |
|---|---|
| grid | Nine fixed cells reveal the moving incoming scene in staggered order. Reserve for a chapter change. |
| split, shutter | Center opening or alternating horizontal slats for architectural cuts. |
| luma | Reveal highlights in the outgoing shot first. Inspect faces. |
| zoom, whip | Center push with blur or a horizontal blurred wipe. Match camera direction. |
| burn, leak | Irregular warm edge or soft diagonal light sweep. Watch highlights. |
| morph, ripple, chroma | Opposing spatial bends, radial refraction or channel offsets. Inspect straight lines. Morph is a warp, without optical flow. |
| flash | Single bright pulse. Skip for sensitive audiences. Review exposure before use. |
| amber, prism, bloom, streak | Transparent warm flare, spectral band, local glow or horizontal light. Motivate with a real light source. |
| dust, mist, vignette, frame | Floating specks, haze, edge shading or an inset border. Check subtle effects at full size. |

## Build and mix

Set OUT to a fresh private directory. Use two short constant-rate, square-pixel SDR plates A and B aligned to the **same record clock**. The first frame of each plate must represent the same timeline position. Include real moving handles on both sides. Match dimensions and rates, using 24, 25, 30, 50 or 60 fps. The default is 1280 × 720 at 30 fps. Prepare a short proof with the approved soundtrack on the same clock for optional sync.

```sh
./cinegabai fx build grid "$OUT/cache" --frames 21 --fps 30 --width 1280 --height 720 --render
# Set GRID to the folder printed by build.
./cinegabai fx mix "$GRID" "$A" "$B" "$OUT/grid.mov" --cue 53 --music "$PROOF" --radius 4
./cinegabai fx build amber "$OUT/cache" --render
# Set AMBER to the second returned folder.
./cinegabai fx overlay "$AMBER" "$A" "$OUT/amber.mov" --cue 55
```

Omit --render to generate local HTML and cue JSON only. The cache key covers the generated animation and its settings. Repeated builds check the saved files and validate the alpha movie. Use a fresh cache after renderer changes. Keep HTML and logs local. Never point the renderer at untrusted project folders.

The optional music input is a video proof with audio, up to one minute. The closest detected attack within the requested radius wins. Review it by ear. Without --music the cue is exact. The center of an even-length window is the later middle frame. A 21-frame cue at 55 occupies zero-based [45,66). Add --bars 88 only for matching 88-pixel top and bottom bars. Use the reported range when inserting. The short silent ProRes result leaves the original timeline audio in place. These are display-referred review composites, with 8-bit RGB processing. Use a color-managed finishing path for HDR or scene-linear material.

## Resolve and comparison

In an approved separate project create a matching timeline with the clean video and audio, then a copy with V2 available. Put the silent mix or overlay result at the returned start on V2. An overlay's alpha.mov can also be tried directly. Check it over footage first. Our direct alpha export showed black backgrounds despite Straight alpha metadata. The overlay command composites over the actual shot and was verified in Resolve.

For scripted placement use [place.py](../skills/cinematic-hyperframes/place.py) in a Resolve scripting context. Pass the active project object, previously confirmed QA project and timeline IDs, absolute movie path, start offset and frame count to place(). The helper refuses occupied V2 ranges. It imports the media, checks frame count and fps, and verifies the inserted interval. If insertion is ambiguous, inspect before retrying. Keep the clean track for immediate recovery. Save only the intended QA project and restore the prior view.

Export matched short controls with identical render settings. Run the comparison on one cue per excerpt.

```sh
./cinegabai fx check "$CLEAN" "$TREATED" --cue 55 --frames 21
```

The checker uses 320-pixel proxies. It reports the maximum mean absolute RGB step inside the window, maximum brightness step and largest mean deviation outside. A brightness step over 45 or outside deviation over 3 triggers hold. Almost invisible changes or no reduction in peak step favor clean. Otherwise review the candidate. This conservative heuristic often favors clean on quiet overlay shots. It does not assess photosensitivity or judge the story. Review rhythm, subject visibility and geometry in motion before approval.

## Travel proof benchmark

A private Resolve Studio 21.2.1 project compared 12 transitions over the same moving shot pair and eight overlays over a third shot. Each 37-frame excerpt contained one 21-frame effect at frame 20. Matched 720p30 exports ran 740 frames per reel. All 20 final inserts had the planned duration. The 320-pixel decoded frames outside the windows matched exactly. The first direct-alpha reel was rejected and the eight precomposited overlays were retested.

- **Editing.** Median peak RGB step fell from 17.83 to 3.28 across transitions. Nine warranted review, burn and leak favored clean, and flash triggered a hold. A separate 180-frame music proof snapped from 53 to 55, with peak step 18.10 to 2.50. Decoded audio matched between Resolve exports.
- **Creative range.** Over local frames 13–27 inclusive, 60 of 66 transition pairs and 26 of 28 overlay pairs exceeded a mean absolute RGB difference of 3 on a 0–255 scale. Repeated controls scored zero. This measures visual variation. Editorial self-review favored grid for a change of place and split for the skyline. The amber accent was restrained enough to keep the building readable. Dust was difficult to see. No audience study was run.
- **Time.** HyperFrames reported 116.7 s total and 5.9 s median for 20 uncached 21-frame assets. These renderer times exclude queueing and interrupted jobs. Revalidating all 20 cached assets took 0.694 s. Mixing 12 transitions took 7.49 s combined. A separate cold grid CLI build took 5.636 s versus 0.041 s cached, measured inside the command.
- **Tokens.** The o200k_base count for 20 compact JSON arrays of cue settings plus review was 1,192. Including the HTML string in each array took 12,180, a 90.2% reduction when kept local. This excludes images, tool calls and chat context.

## Advanced workflow

Ask CineGabAI to “Study this short wipe, carry its reveal order into my travel shots and compare it with the original grid. Check the last six effects, keep faces clear and propose a clean cut if the pattern repeats.”

The base setup above also supports reference analysis, preferences, maps and collages. The two Metal transitions and automatic person protection use the free Swift toolchain on macOS with Metal and Vision. Check `swift --version` first. Native analysis runs locally. If unavailable, keep the clean comparison or choose a base recipe.

### 1. Measure a reference

```sh
./cinegabai fx study "$REFERENCE" --at 6.44 --span .88 > "$OUT/study.json"
./cinegabai fx build grid "$OUT/cache" --study "$OUT/study.json" --frames 21 --render
```

Use an authorized local clip. Center the window in seconds on one event, with stable outgoing and incoming frames. The limit is four seconds or 480 frames. The analyzer compares nine fixed areas against both endpoints and estimates their first persistent changes. It reports the origin in seconds and zero-based first and last frame offsets. Cell delays are relative to the first crossing, in row-major order.

Inspect the window before adapting. A pan can mimic a wipe and weak differences can hide a cell. Only the grid classification drives a new build. Cut, gradual, mixed and uncertain are observations for review. Choose duration separately. The new wipe rescales the delays into the requested frame count, keeping simultaneous cells together. It reuses timing only.

### 2. Pick an effect and check repetition

```sh
./cinegabai fx select grid tides ember --recent clean split clean
./cinegabai fx select grid tides ember --history "$OUT/approved.json"
```

Supply a shortlist in editorial order. History is an array of approved cues such as `[{"start":12,"effect":"grid"},{"start":75,"effect":"tides"}]`. Use record frames on one timeline. The selector orders that history, appends any recent keys and looks at the last six. It excludes the immediately preceding effect family and keys used at least twice. Clean is always the fallback.

Explicit choices from `./cinegabai PROJECT choice transition grid split` use the existing local preference journal. Record only the user's actual decision. A net margin of at least two across projects can influence ranking. A project can revise its own vote. No automatic review writes preferences. Use --home for an isolated test journal.

### 3. Render the two Metal transitions

Build `tides` for a wave front or `ember` for an expanding warm edge. Use the same two-plate mix command as grid. HyperFrames renders the eased progress signal. The local Metal kernel turns that signal into a spatial matte, so the alpha file alone is only a timing preview. Use matching frame rates and real handles. Check building edges and faces on both sides of the cut.

### 4. Protect people

```sh
./cinegabai fx overlay "$AMBER" "$A" "$OUT/protected.mov" --cue 22 --protect
```

Vision segments people on the underlying shot. A three-frame union and feather protect the silhouette. The reported area range is a coverage check. Very small or near-full masks stop the export. Watch the complete result for flicker, halos, partial misses and trailing edges. This path covers people on overlays only. Animals and other protected objects still require manual review.

### 5. Draw an animated route

```sh
./cinegabai fx build route "$OUT/cache" --frames 81 --render \
  --point .14 .53 --point .29 .54 --point .40 .75 --point .58 .62 --point .72 .49
./cinegabai fx overlay "$ROUTE" "$A" "$OUT/journey.mov" --cue 49 --map "$CHART"
```

Use the returned build folder as ROUTE. Supply two to eight distinct normalized x/y pairs measured from top left, inset by at least six percent. An optional local map image fades behind the animated line and stretches to the active picture. Match its aspect ratio and verify each point. Without a map, use the graphic only as a schematic. No GPS or map service is queried.

### 6. Make a moving memory collage

```sh
./cinegabai fx build album "$OUT/cache" --frames 81 --render
./cinegabai fx overlay "$ALBUM" "$A" "$OUT/memories.mov" --cue 49 \
  --memories "$FIRST" "$SECOND" "$THIRD"
```

Use the returned folder as ALBUM. Align all three moving sources to the plate clock and extend them through the full cue. Check the center crops before showing anyone's face. The side cards arrive at different times and hold together over a dimmed background.

### P1 local benchmark

The silent 468-frame comparison used private travel edits at 1280 × 720, 30 fps. The four equal-length transition tests shared a day-to-night shot pair. A second comparison used the same flare with and without person protection. The final two examples used an illustrative route and a moving triptych. The table reports the local ProRes and HyperFrames measurements. A separate Resolve verification follows.

| Measure | Result |
|---|---|
| Largest frame step, 320-pixel proxy | Clean 87.11, original grid 12.61, studied grid 11.09, tides 16.83, ember 25.10 |
| Visual range | All six pairs of transition windows differed by 8.33–17.75 mean absolute RGB levels across 21 frames |
| Mean change inside one fixed face region | 7.05 without protection and 1.18 with protection |
| Outside cue windows | Largest frame mean deviation 1.28 out of 255 after local re-encoding |
| Uncached HyperFrames build | Original grid 4.14 s, studied grid 3.10 s, tides 2.69 s, ember 2.67 s, route 4.18 s, album 4.07 s |
| Additional local mix time | Original grid 0.42 s, studied grid 0.44 s, tides 1.81 s, ember 1.42 s, person protection 3.43 s, route 1.78 s, collage 2.47 s |
| Handoff tokens | 536 for eight compact cue and review records, 5,112 with HTML included, using o200k_base |

Times are single runs, include validation in builds, and vary with caching. The first shader mix took 5.78 s before warm-up. Route and collage occupied 81 frames each. Other windows occupied 21. Token counts exclude media, code, conversation and tool calls. Diversity measures visual difference. Editorial self-review favored the measured grid for its rhythm and the wave for keeping the skyline continuous. The checker favored clean on overlay shots because the graphics added motion. Use them only when they tell the viewer something.

### Resolve verification

Resolve Studio 21.2.1 imported the clean and treated timelines as separate FCPXML files in a dedicated test project. Both 720p30 ProRes LT exports contained 468 frames. All eight V2 clips matched their intended start and duration. Resolve reported 0.730 s for the clean render and 0.752 s for the treated render, excluding effect generation and import.

At 320-pixel review width, all 180 frames outside the effect windows matched exactly. The largest mean absolute RGB step was 87.53 for the cut, 12.60 for the original grid and 11.06 for the reference-timed grid. The mean change in one fixed face region fell from 8.25 to 0.25 with person protection. This measures one shot. Inspect mask edges on new footage. The four transition treatments differed by 8.36–17.96 RGB levels across the six pairs. The compact review still measured 536 tokens versus 5,112 with HTML included. Resolve Free was not tested.

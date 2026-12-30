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

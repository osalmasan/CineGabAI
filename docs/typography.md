# Cinematic typography

Ask the director to study a reference, propose original lettering and compare a clean shot with three treatments. The [typography skill](../skills/cinematic-typography-director/SKILL.md) loads on title, font or typography briefs. Everything here runs locally after optional media analysis setup. No font files ship with the project.

## Carry one system through a film

Start with the [composition and continuity principles](../skills/cinematic-typography-director/principles.md). Identify the purpose and mood from the brief. Use the following from the checkout, with SHOT and NEXT pointing to local clips and OUT to a private directory.

```sh
./cinegabai type plan "$SHOT" auto "Last Light" "NOVEMBER" "$OUT/open" --role opening --mood nostalgic
./cinegabai type plan "$NEXT" auto "Crossing Over" "CHAPTER TWO" "$OUT/chapter" --role chapter --follow "$OUT/open/plan.json"
```

Choose nostalgic, quiet, energetic, editorial or documentary. Roles are opening, chapter, location and closing. Pass the last approved plan of the same role when possible. The planner reuses the pairing and positive or reversed ink, measures installed glyph widths, reserves caption clearance and favors consistent placement. It screens texture, frame change and estimated contrast throughout the shot. A blocked region, missing face or a long title can require another shot or shorter copy. The estimates assume conventional display imagery. Inspect Text+ output for optical spacing and true legibility.

Use repeated normalized `--avoid` rectangles for moving subjects. With auto, `--box` supplies a preferred center. The fitted footprint must still clear protected areas. Composition and mood are editorial inputs. Automatic planning cannot identify a face or infer the story from pixels alone. A named preset is a separate manual exploration.

## Study a video privately

A link alone cannot guarantee visual access. [Reference Scout](scout.md) distinguishes actual browser playback from public metadata. For precise work, supply a local clip you have permission to use. Keep it and all outputs outside Git. Use constant-rate excerpts under one minute. Run these examples from the checkout with VIDEO pointing to the reference, SHOT to your selected proof and OUT to an existing private directory.

```sh
./cinegabai type study "$VIDEO" --at 2.3 --box .25 .55 .75 .60 --sheet "$OUT/inspection.jpg"
./cinegabai type fonts
./cinegabai type plan "$SHOT" dream "Last Light" "NOVEMBER" "$OUT/draft" --box .10 .25 .90 .75
```

The study sheet shows full frames around a cue at roughly six samples per second. The normalized crop determines measurements only. Coordinates run left, top, right, bottom from the top left. The bright onset is the first frame within one second either side reaching half the peak count of very bright pixels. A bright background can fool it. Colored or dark lettering may give no result. The highlight estimate is the median color of the brightest 3% at the cue. Inspect the letters before inferring timing, palette or font. The tool does not recognize font names automatically.

## Pick a pairing

| Preset | Headline | Supporting face or layout |
|---|---|---|
| minimal | Helvetica Neue Light | Georgia |
| analog | Bodoni 72 Bold | Snell Roundhand above |
| editorial | Didot Bold | Helvetica Neue |
| kinetic | Poppins Black | Split two words with Poppins Medium below |
| retro | Futura Medium | Courier New |
| journal | Georgia Italic | Courier New |
| credits | Georgia | Arial |
| swiss | Helvetica Neue Bold | Courier New |
| dream | Poppins Black | Second word in Bodoni 72 Book Italic, caption in Poppins Medium |
| documentary | Courier New Bold | Arial |

A null entry means a face is unavailable. Use a listed alternative or install a cleared font locally and restart Resolve. Poppins is available through [Google Fonts](https://fonts.google.com/specimen/Poppins). Verify the actual face in Fusion. Font availability varies by machine.

## Generate and use the graph

Omit the box to rank regions by texture and brightness stability across frames. Optionally add repeated `--avoid .1 .2 .3 .6` rectangles covering protected subjects. A manual box selects the composition center and ink sampling area. It does not clip lettering. Check long words, portrait layouts and moving subjects manually.

The planner uses audio energy changes for entrance and exit candidates. Add repeated `--cue FRAME` arguments to replace them with verified accents. Timing is zero-based relative to the first frame. Check the returned synced list. Cuts, speech and percussion can all cause peaks. No tempo is assumed.

1. Use a new output folder per version. Keep the generated plan.json beside Title.setting.
2. In an isolated project use a Fusion clip starting at frame zero with the planned duration and frame rate. Drag Title.setting into the Fusion node area. Connect MediaIn to the yellow background of TypeReveal and its output to MediaOut. Edit Headline, SecondWord when present and Byline. The graph has no backing panel.
3. Check timing, spacing and subject visibility in motion. The [12 effect recipes](../skills/cinematic-typography-director/effects.md) are manual variations. The generator creates editable typography branches, not full tracking or masking setups.
4. Export a matched control and treatment using the same format, resolution, frame count and grading. Check the full-quality files, including the entrances and exits.

```sh
./cinegabai type check "$CLEAN" "$TITLED" "$OUT/draft/plan.json"
```

## Validation and limits

The checker samples every hold frame at a 320-pixel long edge. It flags changed pixels above a 32-level channel difference and compares relative luminance with the clean frame. The reported contrast is the lowest per-frame 75th percentile over those pixels. The heuristic gate requires 4.5 or higher, 5% edge clearance, changed area above 0.2% and a scan-line gap near the expected caption. Small lettering may still be unreadable. This is neither an accessibility certification nor a substitute for viewing the render.

Three six-second 30 fps treatments used identical footage and audio in an isolated Resolve Studio 21.2.1 project. No paid plug-ins or cloud services were used. The Free edition was not independently tested.

| Treatment | Hold frames | Contrast proxy | Minimum margin | Editorial use |
|---|---:|---:|---:|---|
| Gold serif and script | 136 | 9.73 | 25.9% | Nostalgic chapter opening |
| Split red sans | 148 | 4.95 | 16.9% | High-energy cut |
| Staggered white pairing | 69 | 11.26 | 27.8% | Intimate diary entry |

The spacing test flagged an earlier descender collision and passed the corrected versions. Two supplied references informed these three layouts. The second reference's bright text entrances were detected at frames 31 and 70. These are observations on one example. Creativity was self-reviewed across type hierarchy, composition and reveal timing. No audience preference test was run.

Three compact plans with QC results measured 419 o200k_base tokens. Adding the three generated graphs produced 2,432 tokens. Keeping graphs local saved 82.8% of this handoff. Video, prompts, tools and session costs are excluded.

## Matched comparison of film-wide typography

See the [screen review](../skills/cinematic-typography-director/screen-review.md) for the research behind these decisions. Add `--lead` to an automatic opening for introductory copy above the main line. Run the stricter check on final proofs.

```sh
./cinegabai type check "$CLEAN" "$TITLED" "$OUT/open/plan.json" --review
```

The optional check isolates a band around the expected detail baseline from other changed title pixels. It takes the 75th percentile of contrast in each group on each fully visible frame and reports each group's minimum and frame index. Both must reach 4.5 alongside the existing checks. The 320-pixel review is a proxy for readability. Possible cuts are frames with mean absolute channel change above 17 on the 8-bit control. Check the edit list too.

Three previous alternatives were compared to a coordinated opening, chapter and location. Each pair used matching copy and the same six-second 30 fps travel proof. The controls matched across all 180 frames at review resolution. Audio export codecs differed. The updated system uses a common serif and sans pairing, warm ink and restrained fades.

| Role | Old headline / detail | Final headline / detail | Fully revealed frames, old → final |
|---|---|---|---|
| Opening | 10.23 / 2.67 | 8.64 / 4.84 | 136 → 136 |
| Chapter | 5.09 / 1.89 | 6.42 / 5.25 | 148 → 136 |
| Location | 11.43 / 4.69 | 6.25 / 5.30 | 69 → 136 |

One previous treatment and all three final ones passed the stricter check. The initial automatic location scored 3.81 overall. Enlarging it raised that to 4.84 but isolated detail still scored only 2.64. Stronger supporting type corrected it. Final aggregate contrast proxies were 7.08, 5.69 and 5.61. These results describe this sample only.

**Harmony and variety.** Distinct font combinations, inks and entrance types each went from three to one. The new set feels more coherent. The previous split lettering and staggered mixed-face reveal had more individual character. The originals were intentional alternatives. Comparing them as a sequence is a stress test. This was a self-review without audience preference ratings.

**Text usage.** With the same detailed QC fields, three compact JSON plan and check records measured 514 tokens before and 961 after with o200k_base. Retaining only style, font, face, secondary, ink, keys, size, motion, title, detail and the complete check took 379 in both sets. That reduced handoff omits rationale and cannot reconstruct the layout. Keep full plans locally. Counts exclude images, tools and conversation overhead.

## Give a hero title room

For an opening or closing, keep the approved film system and vary the shape of the headline. Ordinary titles stay unchanged. Use a fresh output folder for each proof.

```sh
./cinegabai type plan "$SHOT" auto "Last Light" "Postcards from" "$OUT/hero" \
  --role opening --follow "$OUT/open/plan.json" --lead --hero counterpoint
```

- **Signature** sets the full phrase in the display family's italic. Try it for a personal sign-off.
- **Panorama** opens the spacing across a wide frame. Avoid this treatment for joined scripts.
- **Counterpoint** steps from an upright first word to an italic second word. Use exactly two words with one space and a left-to-right reading order. Keep a proper name together unless the split is intentional. Check both words at phone size. The gap is calibrated on one font pair and can vary across fonts.

Pass lowercase mode names. Signature and Counterpoint require an installed Italic face. If unavailable, reconsider the treatment. The planner measures the new footprint and keeps the existing protection rules. Apply the same clean-plate review to the render. Omit `--hero` on subsequent cards.

### Matched opening benchmark

One six-second, three-shot travel sequence at 1280 × 720, 30 fps, in a separate Resolve Studio project using native Text+ and Merge. All versions shared copy, palette, Baskerville, Avenir Next, audio and fade boundaries. Each passed spacing, margins and line contrast across 136 held frames. The two contrast columns are the weakest 320-pixel proxy values. Higher is better. The threshold is 4.5.

| Treatment | Headline | Supporting line | Full tokens | Brief tokens |
|---|---:|---:|---:|---:|
| Previous opening | 8.64 | 4.84 | 320 | 122 |
| Signature | 9.87 | 4.58 | 323 | 126 |
| Panorama | 10.12 | 4.69 | 333 | 132 |
| Counterpoint revised | 9.73 | 4.76 | 367 | 127 |

Editorial review favored Counterpoint for its distinctive silhouette and shift in emphasis. Its first draft scored 4.06 on the supporting line. We tightened the word gap, enlarged the supporting line and moved the center down three percent of frame height. Panorama had the clearest headline. Signature had the smallest supporting-line safety margin. These observations come from one edit without a blind audience test.

Counts use o200k_base on compact UTF-8 JSON arrays containing one plan and its full review. The brief retains the fields listed above plus hero when present. These are handoff costs only. They exclude media, conversation and tool calls. Keep full plans for rebuilding.

## HyperFrames overlays

Ask CineGabAI to “Use HyperFrames for an expressive two-word hero over this shot. Follow the approved opening, keep the name legible, and deliver transparent MOV plus editable Text+.”

Add `--hyperframes` to the hero command above. The planner writes a self-contained `index.html` alongside `Title.setting` and `plan.json`. No footage, font binaries or external scripts are embedded. Open the HTML in a browser to see the animation once. Reload to replay.

For a transparent movie, use [HyperFrames](https://github.com/heygen-com/hyperframes) locally with Node.js, FFmpeg, ffprobe and Chrome. The first npx run downloads the free CLI. Set HYPERFRAMES_BROWSER_PATH to your Chrome executable to use an existing browser. Run in a private project directory with the approved fonts installed.

```sh
export HYPERFRAMES_NO_TELEMETRY=1
npx --yes hyperframes@0.10.82 lint "$OUT/hero"
npx --yes hyperframes@0.10.82 render "$OUT/hero" --strict --format mov \
  --fps 30 --workers 2 -o "$OUT/hero-overlay.mov"
```

Replace 30 with the proof frame rate. Place the overlay above the clean shot starting at its first frame. Use either this overlay or the Fusion branch. Review the composite against the clean plate. Check actual fonts in the browser, especially italic and supporting weights. Local font warnings are expected. If a face falls back, stop and resolve the mismatch. Use the native branch for Fusion motion accents. CSS follows the reveal timing with linear fades and can differ in spacing, weight and easing.

Local verification on the same three treatments produced three 180-frame alpha MOVs. Each had visible ink on frames 15–175 inclusive and transparent endpoints. All passed the line checks when composited locally over the clean plate using Pillow. These checks are separate from the native Resolve renders. Exporting HTML leaves the JSON handoff unchanged.

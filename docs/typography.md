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

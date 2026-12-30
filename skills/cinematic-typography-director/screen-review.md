# Screen typography review

Use these principles to make an editorial decision. No universal formula defines a cinematic title.

| Principle | Apply it to moving footage |
|---|---|
| Story and attention | Decide where the eye should go first. Compare the clean shot. If a face or gesture tells the whole story, drop the words. |
| Scale and hierarchy | Squint at the smallest target display. Read the headline first, then the supporting line. If the date disappears, strengthen the date alone. |
| Gestalt proximity and similarity | Keep related lines closer to one another than to unrelated elements. Repeat the role hierarchy, optical alignment and ink across locations. Check gaps against accents and descenders. |
| Kerning and tracking | Fix uneven pairs such as AV and To before changing line-wide spacing. Watch counters in lowercase and avoid breaking script joins. |
| Figure and ground | Inspect each line over its weakest background frame. Use a non-color cue for any meaningful distinction. Try moving, delaying or reweighting the supporting line before adding effects. |
| Safe areas | Review the actual delivery crop with captions and platform UI visible. Protect faces, moving hands and letterbox bars. Generic margins cannot predict platform overlays. |
| Temporal continuity | Start counting reading time after the last line settles. Carry a title across a cut only when its meaning and position survive the new image. Let a gesture finish before introducing another focal point. |
| Motion and flashes | Prefer still lettering over active footage and one motivated entrance over repeated pulses. Avoid strobing. This tool does not assess flash safety. |

## Review sequence

1. For introductory phrases such as “Postcards from”, use the automatic planner with `--lead` to put the phrase above the destination. Omit it for a date below. Reuse the approved plan with `--follow`.
2. Run `./cinegabai type check CLEAN TITLED PLAN --review`. Inspect the weakest frames at full size and phone size. Confirm the expected caption band actually contains the supporting line.
3. Review both sides of every known edit. The cut detector can miss subtle edits and flag camera movement. Read aloud once at normal speed.
4. Change one property at a time. Identify what improved, what lost character and whether the design still feels like the same film. Report creative judgment separately from measured results.

## Research and boundaries

- [Nielsen Norman Group on hierarchy, balance and Gestalt](https://www.nngroup.com/articles/principles-visual-design/) informs grouping and attention. [Craig Ward and Onur Senturk on title design](https://cdn.artofthetitle.com/title/offf-milano-2017/) illustrate the connection between the visual idea and the brief.
- [Adobe on character spacing](https://helpx.adobe.com/photoshop/desktop/text-typography/characters-glyphs/adjust-line-and-character-spacing.html) distinguishes pair adjustments from tracking. [Adobe on safe zones](https://helpx.adobe.com/uk/premiere/desktop/get-started/source-and-program-monitor-adjustments/view-safe-zones-in-the-monitors.html) describes adjustable guides.
- [W3C minimum contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html), [use of color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html) and [flash thresholds](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html) are web guidance. Our video checks cannot establish compliance.
- [Netflix timed text guidance](https://partnerhelp.netflixstudios.com/hc/en-us/articles/360051554394-Timed-Text-Style-Guide-Subtitle-Timing-Guidelines) informs the cut and reading-time review. Its specific timing requirements concern subtitles. Title choreography remains an editorial decision.

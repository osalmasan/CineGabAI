# Learned Style Library

CineGabAI keeps optional grades inside [cinematic-look-director](../skills/cinematic-look-director/SKILL.md). The ten built-ins keep their names and behavior. **Tropical** (`tropical`) is the first learned flavor. It pairs deep emerald leaves and teal water with warm skin and soft highlights. **Tropical Paradise** (`tropical-paradise`) is the brighter built-in shoreline look.

## How to ask CineGabAI

> CineGabAI, apply Tropical.

That is enough for the selected footage. CineGabAI picks the scene treatment and subject isolation per shot. The current finish includes warmer backgrounds, softer highlights and protected skin. You can specify strength, a person to protect or a delivery format. Resolve work needs separate authorization. Tropical stays optional for other projects.

> CineGabAI, apply Tropical to these ten clips offline. Show the current and previous recipes side by side.

> CineGabAI, apply Tropical to this street shot. Protect the two people in front and leave the passersby alone.

> CineGabAI, apply Tropical without local masks.

**Try Tropical**

> CineGabAI, try Tropical at 70% on the first 10 seconds of my balanced Taiwan waterfall clip. Keep skin warm and preserve white water detail. Show the original on the left and the grade on the right. Work offline and leave DaVinci untouched.

**Compare two styles**

> CineGabAI, compare Tropical Paradise and Tropical against the same balanced frame. Explain which suits the light and why. Give me a recommendation only. Don't open DaVinci.

**Choose by mood**

> CineGabAI, suggest two looks for a quiet emerald waterfall portrait plus a natural option. Explain the trade-offs for foliage and skin. Don't apply anything or use DaVinci.

**Use an existing subject mask**

> CineGabAI, audition Tropical in shade on this balanced street shot. Use the attached reviewed matte for the whole person. Check the neck, hands, arms, clothing and legs through movement. If tracking slips, show the global grade alone and flag the timecode. Offline only.

**Revisit the V2 comparison**

> CineGabAI, this clip already has V2 with skin lift. Compare it to the Tropical waterfall adjustment without repeating the base. Tell me whether local subject correction was active. Stay offline.

**Skip learned looks**

> CineGabAI, suggest built-in looks only for this trip. Keep a balanced option and skip Tropical. No edits.

Honor exclusions before ranking. Use the learned look when someone asks for “Tropical”. Use the built-in when they ask for “Tropical Paradise”. Keep creator attribution and revision labels internal. Treat suggestions as proposals and keep preferences unchanged unless the user explicitly requests a change.

## Offline commands

Use `tropical` for Tropical. Update older scripts that requested the built-in with that key to use `tropical-paradise`. Its exported shader is now `tropical-paradise.dctl`.

Run from the CineGabAI checkout. Catalog commands use Python. Prepare the cached [local analysis tools](setup.md#free-local-optimization) for renders. The launcher uses offline uv when available.

```sh
./cinegabai looks list
./cinegabai looks suggest "emerald waterfall portrait"
./cinegabai looks show tropical
./cinegabai looks preview tropical shot.mp4 review-01 --scene waterfall --rec709 --mix 0.7
./cinegabai looks preview tropical street.png review-02 --scene shade --rec709 --matte subject.png
./cinegabai looks preview tropical v2-skin.mp4 review-03 --scene waterfall --rec709 --input-stage v2-skin
./cinegabai looks build tropical global-01 --scene daylight
```

- Confirm matched, bounded display Rec.709 gamma 2.4 before asserting `--rec709`. The flag doesn't convert unknown inputs. Use a single pretrimmed constant-rate shot or opaque 8-bit RGB PNG with even dimensions. The command processes the entire file. Use a new output folder each time.
- Choose `waterfall`, `daylight`, `shade` or `night` by lighting. The weaker `interior` variant is experimental. See [shot guidance](../skills/cinematic-look-director/learned/tropical/style.md).
- Preview writes graded and side-by-side PNGs or silent H.264 review movies plus `report.json`. Left is input. Right is candidate. Mix runs from 0 (bypass) to 1 (full, the command default). The balanced path includes the V2 palette. Use `v2-skin` only on an existing V2 skin-lift plate.
- The default preview screens Apple Vision alpha when available. Use `--no-isolation` for global color only. A supplied `--matte` takes priority and must be grayscale with matching size, rate and count. Use `--previous` with preview or build for the earlier recipe and its original lighting names.
- A default build exports four global stages in order, base LUT, scene trim, warmth LUT and depth DCTL. The scene trim slider controls only that stage. Fusion gamma settings are separate in `fusion.json`. A build has no footage to analyze. Never stack the standalone depth kit on this chain. Built-in `build all` still exports only the ten built-ins.

## Automatic subject isolation

Review the intended subjects before grading. Prefer a supplied reviewed matte. Skip isolation for scenery or when no subject correction is needed. Treat the preview assessment as evidence to check, especially where people overlap.

| Shot evidence | Action |
| --- | --- |
| No meaningful person coverage | Keep the global finish alone. |
| Stable, simple full-person coverage | Use Apple Vision on a capable Mac. Verify alpha, hands, clothing and edges in motion. |
| Bystanders, overlapping people, unstable coverage or failed edge checks | Hold the local correction offline. In an authorized session choose Magic Mask with verified Studio capability and seeded subjects. |
| Missing tools or unreliable masks | Keep the global finish and report the limitation. Use a reviewed external matte or corrected polygon if needed. |

Offline previews screen mask area, disconnected regions and frame overlap. They cannot establish identity. Read `assessment` and `subject` in `report.json`. The selected Vision alpha is retained in `masks/` for checking. If people merge or the wrong person is selected, rerun with `--no-isolation` and mark the shot complex.

During authorized editing use `tropical_isolation.tropical_route` with the reviewed assessment and the active live edition context. For a complex shot use `apply_native` only on an isolated local version with the seed verified and the live guard held. Recheck matte coverage and render the result before acceptance. A Studio installation alone never triggers a live call.

## Evidence and extension

The original camera settings and exact grading process are unknown. Compare the result against a neutral control before adopting the style.

To add another flavor, study [cleared references](style-learner.md), then create a unique lowercase folder under [learned](../skills/cinematic-look-director/learned). Follow the Tropical example.

1. Add `manifest.json` with version 1, display name, engine, study key, lowercase cue words, optional aliases and a prompt. Reserve built-in keys and `all`. Discovery reads only manifests.
2. Include an anonymous `profile.json`, a compatible `recipe.json` and `style.md` describing scenes, limitations and review criteria. Keep media, masks, identities of subjects and machine paths outside the package.
3. Reuse the existing engine for variants with the same base and controls. For a different transform, add reviewed Python code, update engine validation and registration in `learned_library.py` and `learned_preview.py`, and add offline tests. Never execute package-supplied code.
4. Verify list, show, suggest, bypass, protected areas and held-out clips. Keep the look optional. Follow the [color controller](color-controller.md) before any separately authorized production use.

## Tropical depth in Fusion

> CineGabAI, try Tropical with richer backgrounds and natural skin. Prepare a depth kit for this street shot with Apple Vision. Check both people through the wave. Keep Resolve closed.

> CineGabAI, compare the current Tropical with the depth pass on a new Resolve timeline. Protect faces, arms and hands. Show both versions side by side.

Only use this standalone shortcut when the base is already warm. Start from a warm, display-referred Rec.709 gamma 2.4 base with the camera conversion already applied. This finish includes the earlier density correction. Replace that correction on a working copy, keeping the existing grade as the control. Avoid stacking the two. Adapt the settings to the current light.

```sh
./cinegabai looks depth tropical street-kit --scene street --rec709 --vision street.mov
./cinegabai looks depth tropical lake-kit --scene lake --rec709
```

Choose an unused folder. Scenes include window, portrait, cathedral, walking, lake, rain-walk, museum, balcony, street and cabin. Each kit contains a DCTL for the Color page and Fusion gamma settings in `fusion.json`. The command never opens Resolve. Omitting `--vision` skips mask generation. Use a reviewed alternative matte or leave local corrections off.

Apple Vision requires macOS 12 or later, Swift and the [offline media dependencies](setup.md#free-local-optimization). Supply one local constant-rate shot trimmed to the exact edit, without handles, retimes or cuts. Vision segments all visible people per frame. The tool smooths neighboring frames and feathers the alpha. It does not follow a selected identity or run Magic Mask. Bystanders, umbrellas and crossing arms can enter the mask. The RGBA PNG sequence carries coverage in alpha, so an RGB-only viewer shows black. The grayscale preview option `--matte` expects a different format.

### Apply during an authorized Resolve session

1. Check the edition, isolated timeline, local grade and recovery copy. Compare the shot's dimensions, rate and frame count with the manifest. Keep the kit available for relinking.
2. Load `masks/m_0000.png` as a sequence in Fusion. Align frame zero to the first visible source frame. Review alpha over the shot. Use animated polygons to exclude bystanders and correct missing limbs. Check the first and last frames, occlusions and motion. Do not reuse another shot's coordinates.
3. Connect MediaIn → Environment → Subject → MediaOut. Use two BrightnessContrast tools with the corresponding gamma values. Feed the reviewed alpha to both effect masks and invert only Environment. Leave Gain at 1. Apply the supplied DCTL to the isolated clip after Fusion.
4. Verify the rendered result against the control. Review both faces and exposed skin for unwanted changes in luma and hue.

# Study a color grade and try it offline

Use cleared local PNGs or seekable movies. Confirm bounded display Rec.709 gamma 2.4 and correct video levels for every input, including controls. Convert log, HDR, wide gamut and stills with other transfer curves first. The flag records your assertion at invocation. Metadata checks catch some incompatible inputs. They cannot verify an untagged file. Use clean, square-pixel selects with one lighting condition per key.

Prepare the [offline media packages](setup.md#free-local-optimization) once. The launcher selects them automatically. Run from the checkout. Replace the example filenames, project and key. A journal is optional for this standalone study.

```sh
./cinegabai island01 style-study coast-day day1.mov day2.mov --rec709
./cinegabai island01 style-preview coast-day balanced.mov --mix 0.6 --rec709
```

For stronger evidence use one frame-aligned, technically balanced before per graded reference. Keep framing, timing and cuts identical. Use a different key for a different scene or revision.

```sh
./cinegabai island01 style-study coast-dusk after1.mov after2.mov --before before1.mov before2.mov --rec709
./cinegabai island01 style-preview coast-dusk matched.png --rec709
```

Read [curve hypotheses](grading-intelligence.md#select-one-relationship) before choosing a held-out audition. Keep appearance-only estimates tentative.

## Read the study

Each clip contributes equally via the median of up to 12 evenly spaced decoded samples. Very dark or flat frames may be excluded. Check sample counts. The method checks sampled timestamps and luma correlation on usable pairs. Verify alignment visually too. A single sample cannot establish a recurring style.

- `tone` gives 5th, 25th, 50th, 75th and 95th percentile Rec.709 luma code values on a 0–1 scale.
- `tint` gives RGB offsets from luma for low-chroma shadows, mids and highlights. Null means insufficient evidence. These pixels may include colored objects.
- `density` gives 80th percentile RGB spread and typical spread for red, yellow, green, cyan, blue and magenta. `palette` estimates picture share in those sectors. Red and yellow adjustments are reduced. This is no substitute for checking actual skin.
- `curves` reports median relationships. Appearance mode describes output only. Paired mode groups by **before** pixels and measures after minus before on those same pixels. Each bin needs 32 sampled pixels per frame. Missing bins are null and excluded from aggregation. Confirm support across references before generalizing.
  - `custom` and `lum_vs_sat` give luma and RGB spread by five equal luma bands. `hue_vs_lum` and `hue_vs_sat` use the six density sectors in order, excluding input spread at or below 0.06.
  - `sat_vs_lum` and paired `sat_vs_sat` use spread bands divided at 0.05, 0.10, 0.20 and 0.40. Luma and spread use 0–1 units.
  - Paired `hue_vs_hue_deg` gives small rotations by input sector on the RGB wheel, positive from red toward yellow. Exclude output spread at or below 0.06 and rotations of 90° or more. These are diagnostic proxies. Use the [curve guide](../skills/resolve-colorist/references/scopes-curves.md) for an audition. Preview LUT generation stays unchanged.

- `change` contains paired after-minus-before differences in tone, tint and density order. Appearance-only studies use target differences at 40% strength because subject and illumination can dominate. If the range of median luma or its paired change exceeds 0.18 across sources, strength halves again. Recheck the scene group.
- The recipe adjusts tonal response, casts and color intensity. It cannot recover the creator’s nodes, isolate objects, infer exact hue remapping or reproduce texture. Assess grain, halation, bloom and sharpness at native size separately.

## Audition and reuse

Each preview creates a fresh private folder under `~/Movies/TravelAgent/PROJECT`. Open `comparison.png` for up to four matched views, clean left and candidate right. Mix ranges from 0 to 1. Try a weaker mix on another matched shot. Regenerate for different lighting. The preview evaluates the math directly on reduced 8-bit frames. Resolve LUT interpolation and full-resolution playback can differ.

With separate Resolve authorization and [technical signoff](color-controller.md), use two serial nodes in the same display space. Apply `01-tone.cube` then `02-color.cube` at unity. Mix is baked in. Lower each node’s Key Output Gain independently to taste. Keep a clean control. Check scopes, faces, clipping and shot matches following [look acceptance](../skills/cinematic-look-director/references/acceptance.md).

Studies use the shared local creative profile under the prefix `style-`. Choose a unique anonymous key. The original project can restudy its key. Changed measurements reset approval. Trials appear in profile inspection. Only approved studies enter future color guidance. For a disposable read-only study use a temporary HOME for both commands. Do not approve without explicit permission.

```sh
python3.12 cinegabai.py island01 profile
python3.12 cinegabai.py island01 approve-look style-coast-day
python3.12 cinegabai.py island01 unlearn look style-coast-day
```

The last command forgets the profile entry. It leaves existing previews and LUTs intact.

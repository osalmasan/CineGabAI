# Ten-look Resolve benchmark

Synthetic grading checks with Resolve Studio on macOS.

## Grading results

The two ProRes 4444 exports matched on all 528 decoded frames including the clean segment. The two-frame cue was preserved at relative frames 24 and 25. Samples from 16 neutral steps remained ordered and achromatic in every look. No endpoint clipping was measured to five decimal places in the moving area at x [100,1180), y [0,544). Check faces, deep shadows and specular highlights on actual footage before approval.

| Look | PSNR dB | Minimum gray step | Max warm-patch hue shift ° | Water ΔE76 |
|---|---:|---:|---:|---:|
| Tropical Paradise | 64.02 | 6.96 | 0.15 | 8.81 |
| Teal & Orange | 63.56 | 6.16 | 1.77 | 1.79 |
| Golden Summer | 64.80 | 7.11 | 1.58 | 7.28 |
| Luxury Editorial | 63.63 | 6.45 | 0.12 | 3.06 |
| Film Emulation | 63.97 | 4.93 | 0.41 | 3.91 |
| Moody Cinematic | 63.05 | 5.22 | 2.30 | 4.57 |
| Mediterranean | 64.11 | 6.67 | 0.23 | 8.44 |
| Dreamy Pastel | 65.68 | 7.03 | 0.71 | 7.46 |
| Urban Night | 62.47 | 5.22 | 2.89 | 9.92 |
| Natural Documentary | 64.04 | 7.69 | 0.07 | 0.25 |

PSNR compares decoded RGB to scalar CPU execution of the same DCTL math on the uncompressed plate. It measures pipeline agreement. It cannot rank storytelling or aesthetics. The minimum step is the smallest gap between adjacent gray patches on a 0–255 scale. Hue is the largest CIELAB hue difference across four synthetic warm colors. Water is the average CIE76 distance for two blue-green patches. Both are measured against clean with Rec.709 primaries, D65 and gamma 2.4. The viewer uses rendered stills, so its displayed curve is an illustration. Full measurements are in quality.json.

Tropical changed the water substantially while keeping warm hues close. Natural stayed closest to the input. Urban Night and Moody deserve closer face and shadow review. Film Emulation is a tone and palette treatment, without a claim to model a specific film stock. Hue-based controls can also affect clothing and reflections. No people, real camera log, mixed-light matches or HDR delivery were tested.

## Matching

06 Match - controlled cast contains a known RGB attenuation, a corrected clip and the correction followed by Golden Summer. Five neutral patches determined gains of 1.127936, 1.047027 and 1.015092. A smooth shoulder on boosted channels limits excursions above 0.98. The full-frame mean absolute RGB error over 48 frames dropped from 6.263 to 0.273 on the 0–255 scale. The 16 held-out chromatic patches improved from 6.822 to 0.294. The stacked clip differed from Golden Summer on the original by 0.269 per channel on average. Independent input-space verification is required for new footage.

## Token measurements

Run tests/benchmark.py using the README environment. With o200k_base the look router takes 310 text tokens, one tropical recipe 96, and ten separately retrieved recipes 941. Loading one recipe reduces recipe payload by 89.8%. Together with both safety references the tropical path takes 1,473 tokens. The main director grew by 29 tokens. These counts exclude model responses, image inputs, other skills and tool wrappers.


## Research used

- [Blackmagic Design color tools](https://www.blackmagicdesign.com/products/davinciresolve/color) informed the use of scopes, tracked windows and qualifiers to protect subjects.
- [Blackmagic reference manual on input and output management](https://documents.blackmagicdesign.com/UserManuals/DaVinci_Resolve_14_Reference_Manual.pdf#page=140) explains the separation between source, working and display transforms. Check actual controls against the installed version.
- [Sony picture profile guide](https://helpguide.sony.net/di/pp/v1/en/print.pdf#page=21) demonstrates why gamma and gamut must be recorded together. Never deduce either solely from a camera filename.
- The installed Developer/Scripting and Developer/DaVinciCTL references provided the local API and shader signatures. All ten formulas are original. No external LUTs or paid plugins were added.

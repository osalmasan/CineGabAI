# Effects research and validation

## Editorial choices

Brandon Li discusses small stories, manipulation of perceived time and authentic location ambience in [Sony's filmmaker interview](https://alphauniverse.com/stories/pro-tips-for-epic-travel-films/). The role tests an effect alongside clean playback and a different narrative option. It may keep the unmodified shot even in an energetic treatment.

Blackmagic's [Edit overview](https://www.blackmagicdesign.com/products/davinciresolve/edit/) covers speed curves. Its [Fusion overview](https://www.blackmagicdesign.com/products/davinciresolve/fusion) explains planar tracking and compositing. The [Fusion training guide](https://documents.blackmagicdesign.com/UserManuals/DaVinci-Resolve-18-Fusion-Visual-Effects.pdf#page=117) gives a worked example. Check the current build before following version-specific UI steps.

Local Resolve Studio developer references under /Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer provide Scripting/README.txt, Fusion Templates/README.txt and DaVinciCTL/README.txt. These distinguish composition import, property settings and transition duration. The effects helper performs calculations only. Confirm the actual scripting surface before promising automated placement.

The [mitkunz community macro collection](https://github.com/mitkunz/resolve_macros) illustrates packaging. Community download availability alone does not establish reuse terms or compatibility. Neither community assets nor additional paid effects are bundled. Use native Edit and Fusion tools or existing Studio features at no new cost. No subscription, trial or online lookup is required during editing.

## Optional original assets

- [TravelDrift.setting](../skills/cinematic-effects-director/macros/TravelDrift.setting) wraps one Transform with Size, Center, Pivot and Angle. On an authorized disposable Fusion comp, drag the setting into the Flow, inspect nodes and connect between source and output. Set Size keys from 1 to 1.035 over the chosen reveal. Smooth the keys, play and inspect the crop. The neutral default has no animation. Use the native Transform if import fails.
- [QuietEdges.dctl](../skills/cinematic-effects-director/shaders/QuietEdges.dctl) multiplies linear RGB channels by the same smooth gain. Zero is neutral. Edge Strength 0.06 lowers corner values by 6%. With explicit installation authority only, put a uniquely named copy in Resolve's LUT directory, refresh the list and select it in a DCTL effect on an isolated linear RGB test node. Confirm compilation, color space and return transform. Verify off versus zero, neutral grays and bright corners on a rendered test. To recover, reselect the preserved clean version. Keep an editable native soft window as fallback.

Both assets passed offline checks. The installed LuaJIT parsed the macro with simulated node constructors. Clang evaluated shader math with mocked DCTL types. Neither test proves Resolve import, GPU compilation or playback. Never depend on these files for release until tested on the intended system.

## Token benchmark

The travel director increased from 467 to 501 text tokens. Reading every new recipe, the skill and all ten presets costs 3,187 estimated tokens. A tropical transition loads 725 including one preset, or 1,034 with the mandatory acceptance checks. These are o200k_base text payloads. They exclude footage, tool wrappers, reasoning and actual session overhead. Additional references load when necessary for safety or quality. Run the benchmark in the [setup guide](../README.md) to reproduce the measurements.

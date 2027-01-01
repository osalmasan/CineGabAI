# False color for SDR exposure checks

## One display check at the end

Use one final serial **Timeline** node labeled `False Color | Monitor` on an authorized working copy in Studio. Keep it bypassed by default. Follow this order in manual YRGB.

```text
Input CST → balance and grade → output CST → optional display trims → False Color → output
```

If each group already owns its output CST, use the same final Timeline monitor after all groups. Complete the normal grade setup first. Do not add a second CST or insert a monitor per clip. For display-referred looks such as Tropical, check the finished signal after the look. Bypass the look for a baseline check while leaving the same display conversion active.

Verify the RGB connections and remaining output processing, including timeline overrides. The highest node number alone cannot prove the signal path. Add a dedicated serial corrector in the Color page if absent, apply only Resolve FX False Color with the settings below, and disable it. For an authorized live Studio check with an active edition context and verified final Rec.709 gamma 2.4 wiring, use `with exposure_monitor.monitor(project, timeline_id, verified_output_tail=True):` for viewer inspection only. The helper toggles the prepared node and verifies bypass on exit. Hold on ambiguous readback. Verify the clean viewer again before using scopes or delivering. CineGabAI's render helpers refuse an enabled timeline monitor. Manual renders still need a bypass check.

For managed output downstream of the graph, Resolve Free, or a timeline with mixed output paths, use the offline analyzer on the verified display render. Never move the transform or apply the SDR map directly to Log, DWG/Intermediate, HDR or gamma 2.2. If no verified Rec.709 gamma 2.4 output exists, hold this diagnostic.

## Offline check

Use the [controller check](../../../docs/color-controller.md#check-exposure-offline) by default. Use aligned, full-range RGB16 TIFFs before and after a grade. The optional `control` path is a clean round-trip TIFF that must match the input bit for bit. The optional `reference` path is an aligned RGB16 Studio Exposure Guide TIFF with the legend off. For calibration supply both. Routine exposure checks need only the clean input. Keep filenames unique. Confirm the signal path yourself. Detection of padded exports and horizontal corruption is heuristic.

The lower-level command writes optional viewing PNGs. Only explicit `--preview` accepts lower precision or PNG input. Preview cannot certify a native match. Confirm Rec.709 gamma 2.4, orientation, range and output transform separately. The flag asserts the signal path and performs no correction. Use the offline media environment in [setup](../../../docs/setup.md).

```sh
tool=skills/resolve-colorist/scripts/false_color.py
travel_python "$tool" frame.tif --rec709-g24 --map exposure.png
travel_python "$tool" frame.tif --rec709-g24 --mode custom --reference studio.tif
```

The default matches Resolve FX False Color in Creative mode with Exposure Guide. Use zero blur, black 0, white 1, gamma 1, full effect and legend off. Camera Model uses a different sensor and ISO scale. Keep the diagnostic separate from delivery.

The custom mode uses ten opaque bands. Set every alpha to one, including bands that Exposure Guide leaves transparent. Use the following lower bounds in percent and RGB hex colors in order.

```text
 0  8b41de      5  465af5     10  243b59     30  288fa4     40  53b98b
50  e9ad8d     60  c0c0b8     75  f4f2df     90  ffcf24     95  fb4544
```

Compare face, neck and arm patches under similar light. Look for changes in important background detail and highlight texture. The percentages describe encoded Rec.709 luma. A warning band does not prove clipping, and no single band is correct for every complexion. Confirm with the original waveform, parade and vectorscope. Never read exposure from the diagnostic colors on those scopes.

## Calibration

Tested in Resolve Studio 21.2.1 on macOS with the native False Color OFX in Fusion, unmanaged YRGB, Rec.709 gamma 2.4 timeline and output, 1920 × 1080 full-range RGB16 TIFF. Confirm a no-effect render matches the input exactly. Compare identical frames with overlays off. Test every 16-bit gray code, nine ramps, independent random RGB and daylight, rainy and street frames. Check for export artifacts before accepting a reference and retain failed renders separately.

The guide checks three nested warning masks in 8-bit equivalent RGB units. Yellow through red requires R > 220 and B < 150. Red also requires G ≤ 161. Solid red additionally requires G ≤ 67. The 65,536-level grayscale ramp first triggered these masks at encoded levels 54421, 59968 and 60990. Any missed or extra warning fails verification even inside the RGB tolerance. Never add overlapping counts. These colors flag details for inspection. Check actual clipping on the clean signal.

Offline replay of 17 matched frames across ten travel shots plus a separate ramp found no missed or extra warnings. All 149,442 red-warning pixels in the travel sample matched. Peak RGB error was 0.779 of one 8-bit code or less. These results apply to the tested preset and pipeline.

A comparison fails if any channel at any pixel differs by more than 257 of 65535, equivalent to one 8-bit code. The worst observed errors in the six paired frames were 0.277 codes or less for Exposure Guide and 0.685 or less for custom. The custom transition spans matched at all nine edges. The model uses 512 palette samples and interpolated boundaries inferred from renders. This is a measured approximation. Recheck for other versions, GPUs, color pipelines or presets. It does not certify camera exposure, log, HDR, the previous monitoring LUT or native scopes.

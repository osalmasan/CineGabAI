# Identify cameras before grading

Run this offline during footage discovery and again after relinking. Keep the manifest, cache and reports on private storage. They contain paths, capture details, stable device pseudonyms and, for matching, small grayscale frames. This command never opens Resolve.

Use the [media environment](setup.md) with Python 3.12, PyAV, NumPy and Pillow. The tested versions were av 19.1.0, numpy 2.6.0 and pillow 13.0.0. Optional FFprobe and ExifTool executables on PATH add independent metadata readings. The managed FFprobe directory is also searched. Check the tools list and per-shot notes when diagnosing missing evidence.

Save UTF-8 JSON with one entry per timeline occurrence. Use unique IDs and absolute file paths. Relative paths resolve from the current working directory. Optional frame fields are carried through unchanged. Map source roots to local mounts when moving a manifest between machines.

```json
{
  "roots": {"D:\\Card": "/Volumes/Card"},
  "clips": [
    {"id":"A1", "path":"D:\\Card\\A001.MP4", "source":5, "start":0, "frames":48},
    {"id":"A2", "path":"D:\\Card\\review.mov", "proxy":true,
     "candidates":["D:\\Card\\A001.MP4", "D:\\Card\\A002.MP4"]}
  ]
}
```

On Windows omit this example's roots mapping when the drive is local. From the checkout, choose a **new** report folder for each run. Reuse the cache across reports.

```sh
python3.12 cinegabai.py --cameras shots.json private/run01 --cache private/cache
```

For Windows use `py -3.12 cinegabai.py --cameras shots.json private/run01 --cache private/cache`. Windows paths have automated coverage. Native Windows execution still needs validation.

Open `index.html` locally or read `inventory.json`. A successful scan can include holds. Review each row.

- **Verified** means an exact supported profile matched the source checks. Check the original recording, input overrides, existing LUTs and project management before using a [technical route](../skills/resolve-colorist/references/pipeline.md). A live template flag indicates a known template family only.
- **Probable** records a camera brand with insufficient profile evidence. **Conflicting** or **unknown** requires inspection. The registry normalizes known Sony, DJI and iPhone model names and recognizes additional makes. A missing serial leaves the device blank. Never merge bodies based on shared model alone.
- Stream and decoded frame tags describe the signal. BT.709 tags can coexist with camera log. HLG or PQ tags alone cannot authorize a transform. Check Sony M01.XML duration, capture primaries and gamma, DJI model-specific evidence and the actual encoding. Optional ExifTool gamma and color space are supplemental observations for review.
- Mark every derivative explicitly. For full-length, same-orientation proxies, supply a small list of originals. The matcher requires duration within 150 ms and correlation above 0.97 in all four sampled grayscale frames. It rejects flat or static samples. Multiple matches stay ambiguous. Inspect any unique candidate and its original evidence, then relink and rescan. Never apply its transform to the proxy. Edited compilations, crops, retimes and rotated transcodes can miss.
- Cache checks use file stats, edge samples, matching XML, tool and detector versions. For independent reinspection use a fresh cache directory. The cache is an optimization, not a full media integrity check.

Qwen can review sampled images for visible continuity. Never let visual similarity, a filename or a model guess establish a recording profile.

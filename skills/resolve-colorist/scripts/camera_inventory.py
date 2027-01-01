"""Private camera inventory for original media and full-length proxies. No editor access."""

import argparse
import hashlib
import html
import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path, PureWindowsPath

import av
import numpy as np
import pipeline

# Detection does not imply that a tested live template exists.
ROUTES = {
    "sony-slog3-cine": "S-Gamut3.Cine / S-Log3 to working space",
    "nano-dlog-m": "Verified Osmo Nano D-Log M conversion once",
    "iphone-sdr": "Preserve Rec.709 SDR input",
    "iphone-hlg": "Rec.2100 HLG input. Verify output mapping",
    "pocket-dlog": "Verify DJI D-Gamut / D-Log input before mapping",
    "pocket-sdr": "Preserve Pocket Rec.709 SDR",
}
MAKES = {
    "sony": "Sony",
    "apple": "Apple",
    "canon": "Canon",
    "panasonic": "Panasonic",
    "blackmagic": "Blackmagic Design",
    "fujifilm": "Fujifilm",
    "gopro": "GoPro",
    "dji": "DJI",
    "nikon": "Nikon",
    "red digital cinema": "RED",
}
MODELS = {
    "osmopocket4": ("DJI", "Osmo Pocket 4"),
    "ilce-7cm2": ("Sony", "ILCE-7CM2"),
    "op-041": ("DJI", "Osmo Pocket 4"),
    "osmo pocket 4": ("DJI", "Osmo Pocket 4"),
    "osmo nano": ("DJI", "Osmo Nano"),
}


def identity(rows):
    brands, models, serials = set(), {}, set()
    for make, model, serial in rows:
        make, model, serial = (str(v or "").strip() for v in (make, model, serial))
        if make:
            brands.add(
                next(
                    (v for k, v in MAKES.items() if make.casefold().startswith(k)), make
                )
            )
        if model:
            if model.casefold() in MODELS:
                brand, model = MODELS[model.casefold()]
                brands.add(brand)
            if model.lower().startswith(("iphone ", "apple iphone ")):
                brands.add("Apple")
            models[model.casefold()] = model
        if serial.lower() not in ("", "unknown", "none", "n/a") and serial.strip("0- "):
            serials.add(serial)
    brand = next(iter(brands)) if len(brands) == 1 else None
    model = next(iter(models.values())) if len(models) == 1 else None
    conflict = max(len(brands), len(models), len(serials)) > 1
    device = None
    if brand and serials and not conflict:
        device = hashlib.sha256(
            (brand + "\0" + next(iter(serials))).encode()
        ).hexdigest()[:16]
    return {"brand": brand, "model": model, "device": device, "conflict": conflict}


def local_path(text, roots):
    for old, new in sorted(roots.items(), key=lambda item: -len(item[0])):
        cls = PureWindowsPath if "\\" in old or PureWindowsPath(old).drive else Path
        try:
            tail = cls(text).relative_to(cls(old))
        except ValueError:
            continue
        if ".." in tail.parts:
            raise ValueError("Parent traversal in mapped media")
        return Path(new).joinpath(*tail.parts)
    return Path(text)


def sidecars(path):
    return sorted(
        p
        for p in path.parent.iterdir()
        if p.name.casefold() == (path.stem + "M01.XML").casefold()
    )


def tools():
    result = {}
    for name in ("ffprobe", "exiftool"):
        exe = shutil.which(name)
        if name == "ffprobe" and not exe:
            directory = Path.home() / ".local/share/cinegabai-hf/node_modules/.bin"
            exe = shutil.which(name, path=str(directory))
        if exe:
            result[name] = str(Path(exe).absolute())
    return result


def external(name, exe, path):
    if name == "ffprobe":
        args = [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,pix_fmt:format_tags=make,model,com.apple.quicktime.make,com.apple.quicktime.model",
            "-of",
            "json",
        ]
    else:
        args = [
            "-config",
            "",
            "-json",
            "-Make",
            "-Model",
            "-SerialNumber",
            "-ColorSpace",
            "-Gamma",
        ]
    data = json.loads(
        subprocess.run(
            [exe, *args, str(path)],
            check=True,
            timeout=20,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ).stdout
    )
    if name == "ffprobe":
        tags = data.get("format", {}).get("tags", {})
        return (
            (
                tags.get("com.apple.quicktime.make", tags.get("make")),
                tags.get("com.apple.quicktime.model", tags.get("model")),
                None,
            ),
            data["streams"][0],
        )
    item = data[0]
    return (
        (item.get("Make"), item.get("Model"), item.get("SerialNumber")),
        {k: item[k] for k in ("ColorSpace", "Gamma") if k in item},
    )


def inspect_file(path, providers):
    facts = []
    notes = []
    probes = {}
    with av.open(str(path)) as c:
        stream = pipeline.video_track(c.streams.video)
        ctx = stream.codec_context
        tags = (ctx.color_primaries, ctx.color_trc, ctx.colorspace)
        meta = c.metadata
        facts.append((meta.get("make"), meta.get("model"), None))
        facts.append(
            (
                meta.get("com.apple.quicktime.make"),
                meta.get("com.apple.quicktime.model"),
                meta.get("serial_number"),
            )
        )
        enc = meta.get("encoder", "")
        if enc.startswith("DJI") or meta.get("com.dji.camera.CameraModel"):
            facts.append(
                (
                    "DJI",
                    meta.get("com.dji.camera.CameraModel") or enc.removeprefix("DJI "),
                    meta.get("com.dji.camera.CameraSerialNumber"),
                )
            )
        frame = next(c.decode(video=0))
        decoded = (frame.color_primaries, frame.color_trc, frame.colorspace)
        fmt = frame.format.name
        codec = ctx.name
        levels = frame.color_range
        count = stream.frames
    conflict = tags != decoded
    if meta.get("major_brand") == "XAVC":
        files = sidecars(path)
        if len(files) == 1:
            root = ET.parse(files[0]).getroot()
            duration = root.find("{*}Duration")
            if (
                duration is not None
                and count
                and int(duration.get("value", "0")) == count
            ):
                for node in root.findall(".//{*}Device"):
                    facts.append(
                        (
                            node.get("manufacturer"),
                            node.get("modelName"),
                            node.get("serialNo"),
                        )
                    )
                probes["xml"] = {
                    e.get("name"): e.get("value")
                    for e in root.iter()
                    if e.get("name")
                    in ("CaptureGammaEquation", "CaptureColorPrimaries")
                }
            else:
                conflict = True
        elif files:
            conflict = True
    for name, exe in providers.items():
        try:
            row, extra = external(name, exe, path)
            facts.append(row)
            probes[name] = extra
            if name == "ffprobe" and (
                extra.get("codec_name", codec) != codec
                or extra.get("pix_fmt", fmt) != fmt
            ):
                conflict = True
        except (OSError, subprocess.SubprocessError, ValueError, IndexError, KeyError):
            notes.append(name + " unavailable for this source")
    result = identity(facts)
    conflict |= result.pop("conflict")
    try:
        route = pipeline.detect(path)
        profile = route["profile"]
        probes["capture"] = route["evidence"]
    except ValueError as e:
        notes.append(str(e))
        profile = None
    expected = {"sony": "Sony", "iphone": "Apple", "pocket": "DJI", "nano": "DJI"}
    if profile:
        brand = expected[profile.split("-")[0]]
        conflict |= result["brand"] not in (None, brand)
        result["brand"] = result["brand"] or brand
    if conflict:
        profile = None
        notes.append("Conflicting source evidence")
    signal = {(9, 18, 9): "HLG", (9, 16, 9): "PQ", (1, 1, 1): "BT.709 tags"}.get(
        decoded, "unspecified"
    )
    return dict(
        **result,
        profile=profile,
        signal=signal,
        codec=codec,
        pixel_format=fmt,
        range=levels,
        tags=decoded,
        probes=probes,
        notes=notes,
        confidence="conflicting"
        if conflict
        else "verified"
        if profile
        else "probable"
        if result["brand"]
        else "unknown",
        recommendation=ROUTES.get(profile, "Hold. Inspect the original recording"),
        live_template=profile in ("sony-slog3-cine", "nano-dlog-m", "iphone-sdr"),
    )


def signature(path, providers):
    # A metadata cache only. Live preparation always reopens the original.
    st = path.stat()
    h = hashlib.sha256()
    with path.open("rb") as f:
        h.update(f.read(65536))
        f.seek(max(0, st.st_size - 65536))
        h.update(f.read())
    for item in sidecars(path):
        h.update(item.name.encode())
        h.update(item.read_bytes())
    key = [
        str(path),
        st.st_size,
        st.st_mtime_ns,
        st.st_ctime_ns,
        av.__version__,
        [(k, v, Path(v).stat().st_mtime_ns) for k, v in providers.items()],
    ]
    for code in (__file__, pipeline.__file__):
        h.update(Path(code).read_bytes())
    h.update(json.dumps(key).encode())
    return h.hexdigest()


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(json.dumps(data, ensure_ascii=False).encode())
    os.replace(f.name, path)


def fingerprint(path):
    with av.open(str(path)) as c:
        v = pipeline.video_track(c.streams.video)
        v.cctx.thread_count = 3
        if not v.duration or not v.average_rate:
            raise ValueError("Missing duration")
        duration = float(v.duration * v.time_base)
        if duration < 1:
            raise ValueError("Too short for recovery")
        frames = []
        for part in (0.17, 0.36, 0.61, 0.80):
            t = duration * part
            c.seek(int(t * 1000000), backward=True)
            f = next(f for f in c.decode(video=0) if f.time >= t - 0.001)
            frames.append(
                f.reformat(width=32, height=18, format="gray").to_ndarray().tolist()
            )
        return {"duration": duration, "frames": frames}


def similar(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.shape != b.shape or a.shape != (4, 18, 32):
        return False
    for v in (a, b):
        if v.std((1, 2)).min() < 6 or np.abs(np.diff(v, axis=0)).mean() < 1:
            return False

    def standard(v):
        return (v - v.mean((1, 2), keepdims=True)) / v.std((1, 2), keepdims=True)

    return bool((standard(a) * standard(b)).mean((1, 2)).min() > 0.97)


def recovery(query, candidates):
    hits = []
    for label, other in candidates.items():
        if abs(other["duration"] - query["duration"]) <= 0.15 and similar(
            query["frames"], other["frames"]
        ):
            hits.append(label)
    return {
        "state": "candidate"
        if len(hits) == 1
        else "ambiguous"
        if hits
        else "unmatched",
        "candidates": hits,
    }


def scan(clips, cache, providers, roots=None):
    """Keep occurrences separate. A proxy is never an original for grading."""
    cache.mkdir(parents=True, exist_ok=True)
    records = {}
    hits = 0
    rows = []
    labels = set()

    def probe(text, visual=False):
        nonlocal hits
        dirty = False
        path = local_path(text, roots or {}).resolve(strict=True)
        if not path.is_file():
            raise ValueError("Expected local media file")
        if path not in records:
            key = signature(path, providers)
            entry = cache / (key + ".json")
            try:
                data = json.loads(entry.read_bytes())
                if not isinstance(data.get("info"), dict):
                    raise TypeError
                hits += 1
            except (FileNotFoundError, TypeError, ValueError, AttributeError):
                dirty = True
                data = {"info": inspect_file(path, providers)}
            records[path] = (key, data)
        key, data = records[path]
        if visual and "visual" not in data:
            dirty = True
            data["visual"] = fingerprint(path)
        entry = cache / (key + ".json")
        if dirty:
            if signature(path, providers) != key:
                raise ValueError("Changed during scan")
            save(entry, data)
        return data

    for i, clip in enumerate(clips):
        label = str(clip.get("id", clip.get("item", i + 1)))
        if label in labels:
            raise ValueError("Duplicate occurrence ID")
        labels.add(label)
        text = clip["path"]
        row = {
            "id": label,
            "path": text,
            "source": clip.get("source"),
            "start": clip.get("start"),
            "frames": clip.get("frames"),
        }
        try:
            proxy = clip.get("proxy", False)
            if type(proxy) != bool:
                raise ValueError("Use a boolean proxy flag")
            record = probe(text, proxy)
            row.update(record["info"])
            if proxy:
                row.update(
                    brand=None,
                    model=None,
                    device=None,
                    profile=None,
                    live_template=False,
                    confidence="unknown",
                    recommendation="Review link and inspect the original. Never transform the proxy.",
                )
                candidates = {}
                for s in clip.get("candidates", []):
                    candidate = local_path(s, roots or {}).resolve()
                    if candidate == local_path(text, roots or {}).resolve():
                        continue
                    candidates[str(candidate)] = probe(s, True)["visual"]
                row["recovery"] = recovery(record["visual"], candidates)
                if row["recovery"]["state"] == "candidate":
                    original = records[Path(row["recovery"]["candidates"][0])][1][
                        "info"
                    ]
                    row["original_evidence"] = {
                        k: original.get(k)
                        for k in ("brand", "model", "device", "profile", "confidence")
                    }
        except (ValueError, OSError, ET.ParseError, StopIteration) as exc:
            row.update(
                profile=None,
                live_template=False,
                confidence="unknown",
                recommendation="Hold. Check source evidence",
                notes=[str(exc) or "Incomplete media"],
            )
        rows.append(row)
    if not rows:
        raise ValueError("No footage supplied")
    return {
        "shots": rows,
        "unique": len(records),
        "cache_hits": hits,
        "tools": list(providers),
    }


def dashboard(report):
    cols = [
        "id",
        "start",
        "source",
        "frames",
        "path",
        "brand",
        "model",
        "device",
        "confidence",
        "signal",
        "profile",
        "recommendation",
        "recovery",
        "original_evidence",
        "notes",
    ]
    out = [
        "<!doctype html><html lang=en><meta charset=utf-8><title>Camera inventory</title>",
        "<style>body{background:#102229;color:#eff7f7;font:15px system-ui;margin:2rem}table{border-collapse:collapse}td,th{padding:.7rem;text-align:left;border-bottom:1px solid #41616a;min-width:6em;overflow-wrap:anywhere}th{position:sticky;top:0;background:#17545a}tr:hover{background:#204049}td:nth-child(5){min-width:17em}</style>",
        "<h1>Camera inventory</h1><p>Private offline inspection · "
        + str(len(report["shots"]))
        + " occurrences. Verify every source before grading. Device IDs are pseudonyms.</p>",
        "<table><thead><tr>"
        + "".join("<th>" + c.title() + "</th>" for c in cols)
        + "</tr></thead><tbody>",
    ]
    for row in report["shots"]:
        info = dict(row)
        if "recovery" in row:
            info["recovery"] = (
                row["recovery"]["state"] + " " + " ".join(row["recovery"]["candidates"])
            )
        if "original_evidence" in row:
            info["original_evidence"] = " · ".join(
                str(v) for v in row["original_evidence"].values() if v
            )
        info["notes"] = " · ".join(row.get("notes", []))
        out.append(
            "<tr>"
            + "".join(
                "<td>"
                + html.escape(str(info[c] if info.get(c) is not None else "—"))
                + "</td>"
                for c in cols
            )
            + "</tr>"
        )
    return "".join(out) + "</tbody></table></html>"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, help="New private report directory")
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args(argv)
    body = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    root = args.output
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = scan(
        body["clips"], args.cache or root / "cache", tools(), body.get("roots")
    )
    save(root / "inventory.json", report)
    (root / "index.html").write_text(dashboard(report), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "shots"}))


if __name__ == "__main__":
    main()

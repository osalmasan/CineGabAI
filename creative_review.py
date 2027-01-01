"""Anonymous first readings, focused diagnostic prompts and preference studies."""

import hashlib
import json
import secrets

FIELDS = ("story", "turn", "payoff", "strongest", "attention")
MODES = {"sheets", "frames", "silent", "listening", "synchronized"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def concrete(value):
    if not isinstance(value, str):
        return False
    text = " ".join(value.casefold().split()).strip(" .!?")
    return (
        len(text) >= 12
        and sum(c.isalpha() for c in text) >= 8
        and text
        not in {
            "not reviewed",
            "not verified",
            "not checked yet",
            "pending review",
            "not applicable",
            "not monitored",
        }
    )


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def assign(proofs, names):
    require(
        names
        and all(isinstance(n, str) and n.strip() for n in names)
        and len({n.strip().casefold() for n in names}) == len(names),
        "Distinct reviewers required",
    )
    sizes = {p["sha256"]: p["frames"] for p in proofs}
    require(sizes and len(sizes) == len(proofs), "Distinct proofs required")
    order = list(sizes)
    rows = []
    for i, n in enumerate(names):
        k = i % len(order)
        rows.append(dict(reviewer=n, order=order[k:] + order[:k]))
    batch = dict(nonce=secrets.token_hex(16), sizes=sizes, assignments=rows)
    return dict(batch, id=digest(batch))


def response(batch, name, notes, modes):
    require(
        digest({k: v for k, v in batch.items() if k != "id"}) == batch["id"],
        "Assignment changed",
    )
    entry = next((e for e in batch["assignments"] if e["reviewer"] == name), None)
    require(
        entry and len(notes) == len(entry["order"]) and modes and set(modes) <= MODES,
        "Check reviewer, proof count and coverage modes",
    )
    for key, values in zip(entry["order"], notes, strict=True):
        for field in FIELDS:
            item = values.get(field, {})
            t = item.get("frame")
            require(
                type(t) == int
                and 0 <= t < batch["sizes"][key]
                and concrete(item.get("note")),
                f"Cite a frame and observation for {field}",
            )
        require(
            len({values[k]["note"].strip().casefold() for k in FIELDS}) >= 3,
            "Separate creative observations required",
        )
    return dict(entry, batch=batch["id"], notes=notes, modes=modes)


def reading_path(folder, batch, reviewer):
    return folder / ("reading-" + digest([batch["id"], reviewer]) + ".json")


def lock(folder, batch, row):
    expected = response(batch, row["reviewer"], row["notes"], row["modes"])
    require(row == expected, "Wrong order or stale reading")
    path = reading_path(folder, batch, row["reviewer"])
    try:
        with path.open("x") as f:
            json.dump(dict(row=row, id=digest(row)), f)
    except FileExistsError as exc:
        raise ValueError("Reading already recorded") from exc
    return digest(row)


def readings(folder, batch):
    result = {}
    for entry in batch["assignments"]:
        name = entry["reviewer"]
        path = reading_path(folder, batch, name)
        require(path.exists(), "Record every first reading before diagnostics")
        data = json.loads(path.read_text())
        row = data["row"]
        require(
            data["id"] == digest(row)
            and row == response(batch, name, row["notes"], row["modes"]),
            "Changed first reading",
        )
        result[name] = row
    return result


def eligible(records):
    return bool(records) and all(
        "synchronized" in row["modes"] for row in records.values()
    )


def prompts(report, metrics, plan=None, story=None):
    n = report["frames"]
    questions = {}
    frames = set()

    def add(topic, t, why, start=None, end=None):
        if type(t) != int or not 0 <= t < n:
            return
        key = f"{topic}-{t}"
        questions[key] = dict(id=key, topic=topic, frame=t, question=why)
        frames.update(
            range(
                max(0, t - 2 if start is None else start),
                min(n, t + 3 if end is None else end),
            )
        )

    add("story", n - 1, "What changed from the opening and what paid off?")
    for shot in (story or {}).get("shots", []):
        a, b = [shot["record"] + i - shot["in"] for i in shot["protect"]]
        add(
            "gesture",
            (a + b - 1) // 2,
            "What action is readable and does it change the story?",
            a - 1 if b - a <= 12 else None,
            b + 1 if b - a <= 12 else None,
        )
    for issue in metrics.get("continuity", {}).get("issues", []):
        if issue.get("kind") == "unverified skin":
            add(
                "skin",
                (issue["start"] + issue["end"] - 1) // 2,
                "Inspect exposed skin across this shot. State any limits on color comparison.",
            )
    for row in metrics.get("coverage", []):
        if (
            row["conflict"]
            or row.get("unmatched")
            or row["status"]
            not in (
                "sampled cheeks",
                "no confirmed person",
            )
        ):
            add(
                "skin",
                row["frame"],
                "Check the person and visible skin at full size. Is a lighting-matched comparison possible?",
            )
    for incident in report.get("design", {}).get("speech", {}).get("incidents", []):
        t = incident["frame"]
        key = f"speech-{t}"
        if key not in questions:
            add(
                "speech",
                t,
                "Compare isolated speech with the mix. Which words can you follow and which other sounds interfere?",
            )
        if key in questions:
            questions[key].setdefault("intervals", []).append(incident)
    for row in report.get("design", {}).get("audibility", []):
        if "incidents" in row:
            for incident in row["incidents"]:
                t = incident["frame"]
                key = f"listening-{t}"
                if key not in questions:
                    add(
                        "listening",
                        t,
                        "Compare each interval in stereo and mono with isolated layers. What is audible and what should lead?",
                    )
                if key in questions:
                    questions[key].setdefault("intervals", []).append(
                        dict(incident, role=row["role"])
                    )
            continue
        for flag, key in (("risk", "frame"), ("mono_risk", "mono_frame")):
            if row.get(flag):
                add(
                    "listening",
                    row[key],
                    "Compare the full mix in stereo and mono with isolated layers. What is audible and what should lead?",
                )
    for marks in report.get("design", {}).get("listen", {}).values():
        for t in marks:
            add("sound", t, "Describe audible layers, masking and intended space.")
    for e in report.get("music", {}).get("events", []):
        add("music", e.get("observed"), "How does the picture relate to the phrase?")
    if not report.get("music", {}).get("events"):
        add(
            "music",
            next(iter(report.get("hits", [])), 0),
            "What does the rhythm contribute?",
        )
    add(
        "sound",
        report.get("loudest", n // 2),
        "What is audible, masked or intentionally quiet?",
    )
    for e in (plan or {}).get("joins", []):
        if e["selected"] != "cut":
            add(
                "transition",
                e["frame"],
                "Does the movement serve the change of shot?",
                e["start"] - 1,
                e["end"] + 1,
            )
    for e in metrics.get("continuity", {}).get("cuts", []):
        if e.get("review"):
            add(
                "color",
                e["frame"],
                "Compare lighting, skin and subject readability on both sides.",
            )
    for e in metrics.get("frame_color", {}).get("candidates", []):
        add("color", e["start"], "Check the color change and both boundaries.")
    source = metrics.get("source_color", {})
    for e in source.get("shadow_review", []):
        add("color", e["start"], "Check possible " + e["bias"] +
            " shadow bias against lighting and the original. Do not assume a neutral.")
    for e in source.get("candidates", []):
        add("source", e["start"], "Compare sustained color difference with the intended look.")
    for e in source.get("changes", []):
        add("source", e["start"], "Compare the aligned source and the rendered change.")
    for row in source.get("cheeks", []):
        if (row.get("secondary") or {}).get("status") == "review":
            add("region", row["frame"], "Verify the below-face region is skin before assessing its change.")
        if row["kind"] == "local_chroma_loss":
            add(
                "skin",
                row["frame"],
                "Compare cheek color against the same source frame and confirm visibility.",
            )
    for row in metrics.get("source_color", {}).get("unverified_regions", []):
        add(
            "region",
            row["frame"],
            "Check the local color difference against source. Is skin actually visible?",
        )
    for t in report.get("resumes", []):
        add(
            "resume",
            t,
            "Check the hold exit for a discontinuity or a real change of shot.",
        )
    for t in report.get("cuts", []):
        add("cut", t, "Where does attention land across this cut?")
    control = next((t for t in range(n // 2, n) if t not in frames), 0)
    add("control", control, "Inspect this comparison interval for missed issues.")
    return dict(
        questions=list(questions.values()), frames=sorted(frames), frame_count=n
    )


def answers(diagnostics, notes):
    require(isinstance(notes, dict), "Supply checks by question ID")
    for q in diagnostics["questions"]:
        require(concrete(notes.get(q["id"])), f"Inspect {q['id']} before approval")

    if len(diagnostics["questions"]) > 1:
        require(
            len({notes[q["id"]].strip().casefold() for q in diagnostics["questions"]})
            > 1,
            "Do not repeat one answer for every diagnostic",
        )


def consensus(votes, options):
    first = dict.fromkeys(options, 0.0)
    names = set()
    for vote in votes:
        name = vote["reviewer"].strip().casefold()
        tiers = vote["ranking"]
        require(
            name
            and name not in names
            and tiers
            and all(isinstance(g, list) and g for g in tiers)
            and sorted(x for g in tiers for x in g) == sorted(options),
            "Duplicate reviewer or incomplete ranking",
        )
        names.add(name)
        for x in tiers[0]:
            first[x] += 1 / len(tiers[0])
    return dict(
        first=first,
        ballots=votes,
        unanimous=len(votes) > 1 and max(first.values()) == len(votes),
    )


def focused_frames(path, diagnostics, folder):
    """Write anonymous consecutive-frame comparison sheets after blind reading."""
    import av
    from PIL import Image, ImageDraw

    folder.mkdir(parents=True, exist_ok=True)
    needed = set(diagnostics["frames"])
    count = 0
    sheets = []
    with av.open(str(path)) as c:
        for i, frame in enumerate(c.decode(video=0)):
            if i not in needed:
                continue
            needed.remove(i)
            if count % 12 == 0:
                sheet = Image.new("RGB", (960, 4 * 200))
                draw = ImageDraw.Draw(sheet)
            x = 320 * (count % 3)
            y = 200 * ((count // 3) % 4)
            from PIL import ImageOps

            sheet.paste(ImageOps.pad(frame.to_image(), (320, 180)), (x, y))
            draw.text((x + 3, y + 180), str(i), fill="white")
            count += 1
            if count % 12 == 0 or not needed:
                file = folder / f"frames-{len(sheets):03d}.jpg"
                sheet.save(file, quality=96)
                sheets.append(file.name)
            if not needed:
                break
    require(not needed, "Missing requested frames")
    return sheets

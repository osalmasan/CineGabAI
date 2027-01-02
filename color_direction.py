"""Offline, operator-guided primary controls. No host calls or CDL conversion."""

from math import isfinite, log2
from statistics import median

GUIDANCE = {
    "rough": "Establish subject exposure against the lighting anchor before WB",
    "balance": "Confirm same-light diffuse samples. Try Primaries Offset first for a broad cast",
    "exposure": "Recheck face, dark detail and highlights after balance",
    "match": "Compare same-light waveforms and subject through the cut",
    "post": "Recheck subject and motion against the styled anchor",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def text(row, key):
    value = row.get(key)
    check(isinstance(value, str) and value.strip().casefold() not in
          ("", "unknown", "n/a", "tbd", "none", "ok", "done"), "Provide " + key)
    return value.strip().casefold()


def scalar(x):
    check(type(x) in (int, float) and isfinite(x), "Expected finite reading")
    return x


def level(x):
    check(0 <= scalar(x) <= 100, "Use SDR signal percent")
    return x


def triple(values):
    check(isinstance(values, list) and len(values) == 3, "Need three readings")
    return [scalar(v) for v in values]


def offset_plan(patches, light):
    """Recommend wheel direction only. The working space determines magnitude."""
    check(isinstance(patches, list) and len(patches) >= 2, "Need two diffuse surfaces")
    names, casts = set(), []
    for p in patches:
        check(isinstance(p, dict) and text(p, "light") == light,
              "Mixed light. Hold global WB")
        names.add(text(p, "surface"))
        rgb = triple(p.get("rgb"))
        check(min(rgb) > 6 and max(rgb) < 94, "Dark or clipped neutral")
        mean = sum(rgb) / 3
        casts.append([x / mean - 1 for x in rgb])
    check(len(names) >= 2, "Need independent surfaces")
    result = []
    for values in zip(*casts):
        check(max(values) - min(values) <= .09 and not (min(values) < -.02 and max(values) > .02),
              "Conflicting casts. Recheck lighting")
        shift = median(values)
        result.append("lower" if shift > .01 else "raise" if shift < -.01 else "hold")
    return result


def balance(row, light):
    if row.get("rgb") is None:
        check(row.get("correction") == "preserved" and row.get("wb") == "hold",
              "Hold global WB without a reference")
        return {"control": "hold"}
    check(text(row, "neutral_light") == light, "Check neutral under subject light")
    if row.get("correction") == "preserved":
        return {"control": "preserve"}
    directions = offset_plan(row.get("patches"), light)
    check(set(directions) != {"hold"}, "No broad cast established")
    check(text(row, "neutral") not in {text(p, "surface") for p in row["patches"]},
          "Use a separate validation surface")
    rgb = triple(row["rgb"])
    if max(rgb) - min(rgb) > 3:
        text(row, "residual_review")
    control = row.get("control")
    if control == "primaries_offset":
        before, after = (triple(row.get(k)) for k in ("offset_before", "offset_after"))
        moves = [b - a for a, b in zip(before, after)]
        check(max(moves) > min(moves), "Uniform Offset is an exposure move")
        weights = {"lower": -1, "hold": 0, "raise": 1}
        mean = sum(moves) / 3
        check(sum((m - mean) * weights[d] for m, d in zip(moves, directions)) > 0,
              "Check Offset direction against the measured cast")
    else:
        check(control in ("temp_tint", "cdl_probe"), "Specify the balance control")
        text(row, "offset_exception")
    return dict(first_choice="primaries_offset", control=control, channel_direction=directions)


def verify_space(row):
    check(row.get("space_verified") is True and
          text(row, "node_space") == text(row, "hdr_space"),
          "Verify HDR gamut and gamma against the node")


def preview(row):
    """Preview independent trials. Never compute stop ratios from a display waveform."""
    check(isinstance(row, dict), "Provide a planning object")
    light = text(row, "light")
    plan = dict(balance="hold", exposure="inspect waveform against anchor")
    if "linear_subject" in row or "linear_target" in row:
        verify_space(row)
        subject, target = (scalar(row.get(k)) for k in ("linear_subject", "linear_target"))
        check(row.get("linear_verified") is True and min(subject, target) > 0,
              "Require positive comparable scene-linear readings")
        plan.update(exposure="hdr_global", trial_stops=round(log2(target) - log2(subject), 4))
    if row.get("patches") is not None:
        directions = offset_plan(row["patches"], light)
        plan.update(balance="primaries_offset" if set(directions) != {"hold"} else "preserve",
                    channel_direction=directions)
    return plan


def exposure_control(row):
    if row.get("correction") == "preserved":
        return "preserve"
    control = row.get("control")
    check(control in ("hdr_global", "master_offset", "highlights", "local", "cdl_probe"),
          "Specify the exposure control")
    if control == "hdr_global":
        verify_space(row)
        check(scalar(row.get("stops")) != 0, "Record signed HDR Global stop change")
    if control == "cdl_probe":
        text(row, "native_exception")
    return control


def motion(row, frames):
    check(row.get("comparison") in ("split", "wipe") and row.get("motion_checked") is True,
          "Compare waveforms and review playback")
    return subject_range(row, frames)


def subject_range(row, frames):
    samples = row.get("samples")
    check(isinstance(samples, list), "Need motion samples")
    seen = {}
    for pair in samples:
        check(isinstance(pair, list) and len(pair) == 2, "Sample frame and subject")
        i, value = pair
        check(type(i) is int and 0 <= i < frames and i not in seen, "Invalid sample frame")
        seen[i] = level(value)
    check({0, row["frame"], frames - 1} <= seen.keys() and len(seen) >= min(3, frames)
          and abs(seen[row["frame"]] - row["levels"][1]) <= .5,
          "Check first, representative and last subject readings")
    return max(seen.values()) - min(seen.values())


def review(row, clip, clips):
    stage = row["stage"]
    light = text(row, "light")
    if row.get("correction") == "preserved":
        check(row.get("control") in (None, "preserve", "hold"), "Conflicting preservation claim")
    anchor = clips[clip["anchor"]]
    if stage != "rough":
        base = clip["passes"].get("rough", {})
        check("direction" in base, "Reset to rough for subject evidence")
        check(light == text(base, "light"), "Reassess lighting group")
        if stage == "balance":
            return balance(row, light)
        check(text(row, "subject") == text(base, "subject"), "Subject changed")
    subject = text(row, "subject")
    dark, mid, bright = map(level, triple(row.get("levels")))
    check(dark <= bright, "Check protected shadow and highlight order")
    ref_stage = "rough" if stage == "exposure" else stage
    ref = row if anchor is clip and stage == ref_stage else anchor["passes"].get(ref_stage, {})
    check(text(ref, "subject") == subject and text(ref, "light") == light,
          "Use the same subject and light as the anchor")
    offset = scalar(row.get("intent_offset", 0))
    if offset:
        check(anchor is not clip, "Anchor defines the reference")
        text(row, "intent_reason")
    target = level(ref["levels"][1] + offset)
    delta = mid - target
    risks = []
    if dark <= 1 or row.get("black", 0) > .01:
        risks.append("shadow detail")
    if bright >= 98 or row.get("clipped", 0) > .01:
        risks.append("highlight detail")
    if abs(delta) > 5:
        risks.append("subject mismatch")
    prior = clip["passes"].get("rough")
    if prior:
        lo, _, hi = prior["levels"]
        if stage in ("match", "post") and abs(mid - prior["levels"][1]) > 5:
            risks.append("subject drift since rough")
        if lo - dark > 5 or bright - hi > 5:
            risks.append("protected region drift")
    result = dict(anchor=anchor["id"], subject_delta=round(delta, 3), risks=risks)
    if stage in ("match", "post"):
        result["waveform_delta"] = [round(x - y, 3) for x, y in
                                    zip(triple(row.get("waveform")), triple(ref.get("waveform")))]
        result["subject_range"] = motion(row, clip["frames"])
        if result["subject_range"] > 8:
            risks.append("changing light")
    else:
        result["control"] = exposure_control(row)
    if risks:
        text(row, "protection_review")
    if "changing light" in risks:
        recommendation = "inspect keyframes or preserve motivated change"
    elif risks:
        recommendation = "inspect local detail before any global move"
    elif abs(delta) > 2:
        recommendation = "trial brighter exposure" if delta < 0 else "trial darker exposure"
    else:
        recommendation = "preserve and verify"
    return dict(result, recommendation=recommendation)


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(preview(json.loads(args.plan.read_text()))))
    except (ValueError, OSError) as error:
        parser.error("Hold. " + str(error))

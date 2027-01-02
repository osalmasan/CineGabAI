"""Offline, operator-guided primary controls. No host calls or CDL conversion."""

from math import log2
import color_trials as ct
from color_trials import check, level, scalar, text, triple
from statistics import median

GUIDANCE = {
    "rough": "Establish subject exposure against the lighting anchor before WB",
    "balance": "Confirm same-light diffuse samples. Compare clean, Offset and Linear Gain",
    "exposure": "Recheck face, dark detail and highlights after balance",
    "skin": "Check saturation, key direction and fill before local rescue",
    "match": "Compare same-light waveforms and subject through the cut",
    "post": "Recheck subject and motion against the styled anchor",
}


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


def balance(row, light, faces, frames):
    if row.get("rgb") is None:
        check(row.get("correction") == "preserved" and row.get("wb") == "hold",
              "Hold global WB without a reference")
        return {"control": "hold"}
    check(text(row, "neutral_light") == light, "Check neutral under subject light")
    if row.get("correction") == "preserved":
        if "trials" in row:
            result = ct.compare(row["trials"], faces, linear=row.get("linear"), scans=row.get("channel_scans"),
                                clip=row["clip"], frames=frames)
            check(row["trials"]["preserve"]["frame"] == row["frame"], "Wrong trial frame")
            return dict(result, control="preserve")
        return {"control": "preserve"}
    directions = offset_plan(row.get("patches"), light)
    check(set(directions) != {"hold"}, "No broad cast established")
    check(text(row, "neutral") not in {text(p, "surface") for p in row["patches"]},
          "Use a separate validation surface")
    rgb = triple(row["rgb"])
    if max(rgb) - min(rgb) > 3:
        text(row, "residual_review")
    control = row.get("control")
    result = {}
    if control == "linear_gain":
        moves = ct.linear_gain(row.get("linear"), row["clip"], frames)
    if control == "primaries_offset":
        before, after = (triple(row.get(k)) for k in ("offset_before", "offset_after"))
        moves = [b - a for a, b in zip(before, after)]
        check(max(moves) > min(moves), "Uniform Offset is an exposure move")
    if control in ("linear_gain", "primaries_offset"):
        weights = {"lower": -1, "hold": 0, "raise": 1}
        mean = sum(moves) / 3
        check(sum((m - mean) * weights[d] for m, d in zip(moves, directions)) > 0,
              "Check wheel direction against the measured cast")
        if control == "primaries_offset" and "trials" not in row:
            text(row, "linear_unavailable")
            scans = row.get("channel_scans")
            check(isinstance(scans, dict), "Require Offset channel scan")
            text(row, "base")
            check(not ct.channel_risks(scans.get(control), control, row["clip"], row["base"], frames),
                  "Offset increases channel clipping")
        else:
            result = ct.compare(row.get("trials"), faces, linear=row.get("linear"), scans=row.get("channel_scans"),
                                clip=row["clip"], frames=frames)
            selected = row["trials"][control]
            check(selected["frame"] == row["frame"] and selected["rgb"] == rgb and
                  (not faces or selected["skin"] == row["skin"]), "Trial differs from scopes")
            check(result["choice"] == control, "Preserve or revisit the safer balance trial")
    else:
        check(control in ("temp_tint", "cdl_probe"), "Specify the balance control")
        text(row, "offset_exception")
    return dict(result, first_choice=control, control=control, channel_direction=directions)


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
    if "linear_patches" in row:
        check(row.get("linear_verified") is True and isinstance(row["linear_patches"], list) and row.get("patches") and
              len(row["linear_patches"]) == len(row["patches"]), "Verify matching linear samples")
        plan["relative_gain"] = ct.gain_seed(row["linear_patches"])
    if "trials" in row:
        check(type(row.get("faces")) is bool, "Declare faces")
        plan["comparison"] = ct.compare(row["trials"], row["faces"], creative=not row.get("patches"),
                                        linear=row.get("linear"), scans=row.get("channel_scans"), clip=row.get("clip"),
                                        frames=row.get("frames"))
    if row.get("patches") is not None:
        directions = offset_plan(row["patches"], light)
        plan.update(balance="compare" if set(directions) != {"hold"} else "preserve",
                    channel_direction=directions)
    if "regions" in row:
        plan["vectors"] = ct.region_match(row["regions"], row.get("anchor_regions"))
    if "window" in row:
        plan["window"] = ct.window(row["window"])
    return plan


def exposure_control(row):
    if row.get("correction") == "preserved":
        return "preserve"
    control = row.get("control")
    if control == "preserve" and row.get("stage") == "rough" and len(row["prime"]) > 1:
        return control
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
    if stage == "skin":
        before = clip["passes"]["exposure"].get("skin") if clip["skin"] else None
        sat = ct.saturation(row.get("saturation"), before, row.get("skin"))
        window = ct.window(row.get("window"))
        changed = sat != "preserve" or window["control"] != "preserve"
        check(changed == (row.get("correction") == "adjusted"), "Check secondary decision")
        return dict(saturation=sat, window=window)
    light = text(row, "light")
    if row.get("correction") == "preserved":
        check(row.get("control") in (None, "preserve", "hold"), "Conflicting preservation claim")
    anchor = clips[clip["anchor"]]
    if stage != "rough":
        base = clip["passes"].get("rough", {})
        check("direction" in base, "Reset to rough for subject evidence")
        check(light == text(base, "light"), "Reassess lighting group")
        if stage == "balance":
            return balance(row, light, clip["skin"], clip["frames"])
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
        result["vectors"] = ct.region_match(row.get("regions"), ref.get("regions"))
        if result["vectors"]["review"]:
            text(row, "vector_review")
        result["waveform_delta"] = [round(x - y, 3) for x, y in
                                    zip(triple(row.get("waveform")), triple(ref.get("waveform")))]
        result["subject_range"] = motion(row, clip["frames"])
        if result["subject_range"] > 8:
            risks.append("changing light")
    else:
        if stage == "rough":
            result["prime"] = ct.prime(row)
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

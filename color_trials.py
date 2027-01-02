"""Offline decisions from aligned measurements. No editor or third-party imports."""

from math import isfinite, cos, dist, radians, sin
from statistics import median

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


def obj(value):
    check(isinstance(value, dict), "Supply a decision object")
    return value


def gain_seed(samples):
    """Relative to green. Input must be verified scene-linear diffuse RGB."""
    check(isinstance(samples, list) and len(samples) >= 2, "Need independent linear samples")
    rows = [triple(v) for v in samples]
    check(all(min(v) > 0 for v in rows), "Invalid linear samples")
    ratios = [[scalar(g / r), 1, scalar(g / b)] for r, g, b in rows]
    check(all(max(c) / min(c) < 1.1 for c in zip(*ratios)), "Inconsistent linear casts")
    return [round(median(c), 6) for c in zip(*ratios)]


def linear_gain(g, clip=None, frames=None):
    obj(g)
    for k in ("input_transform", "gamut", "output_transform"):
        text(g, k)
    check(g.get("verified") is True and g.get("project_unchanged") is True and
          text(g, "node_gamma") == "linear", "Verify Linear node and unchanged project")
    level(g.get("lum_mix"))
    check(scalar(g.get("master_before")) == scalar(g.get("master_after")) > 0,
          "Keep master exposure separate")
    a, b = (triple(g.get(k)) for k in ("gain_before", "gain_after"))
    check(min(a + b) > 0, "Invalid Gain readback")
    move = [round(scalar(y / x) - 1, 6) for x, y in zip(a, b)]
    check(max(move) > min(move), "Need a chromatic Gain change")
    test = g.get("gamma_test")
    check(isinstance(test, dict) and test.get("only_gamma_changed") is True
          and test.get("gain") == b and type(test.get("frames")) is int
          and test["frames"] > 0 and (frames is None or test["frames"] == frames)
          and (clip is None or test.get("clip") == clip),
          "Require matching Gamma control and verified settings")
    check(1 / 1023 < scalar(test.get("mean_delta")) <= 1,
          "Gamma response indistinguishable from control")
    return move


def prime(r):
    steps = r.get("prime")
    check(isinstance(steps, list) and steps and steps[0] == "exposure",
          "Start Prime with exposure")
    if len(steps) == 1:
        check(not any(k in r for k in ("pivot","pivot_space","midtones")),
              "Record contrast before supplying pivot evidence")
        return dict(steps=steps)
    check(steps[1] == "contrast" and steps[2:] in ([], ["toe"], ["shoulder"], ["toe","shoulder"]),
          "Check contrast before shaping endpoints")
    check(r.get("correction") == "adjusted" and r.get("space_verified") is True and
          text(r, "node_space") == text(r, "pivot_space"), "Verify pivot working space")
    pivot = scalar(r.get("pivot"))
    check(0 < pivot < 1, "Supply working-space pivot")
    samples = r.get("midtones")
    check(isinstance(samples, list) and len(samples) == len(steps), "Measure after each step")
    drift = max(abs(level(x) - level(samples[0])) for x in samples)
    check(drift <= 2, "Midtone moved. Revisit pivot or redo exposure")
    return dict(steps=steps, pivot=pivot, drift=round(drift, 3))


def point(pair):
    check(isinstance(pair, list) and len(pair) == 2, "Need angle and chroma")
    h, c = map(scalar, pair)
    check(0 <= h <= 360 and 0 <= c <= 1, "Invalid chroma vector")
    return (c*cos(radians(h)), c*sin(radians(h)))


def cloud(samples):
    check(isinstance(samples, list) and len(samples) >= 2, "Sample the region twice")
    points = [point(v) for v in samples]
    center = tuple(median(v) for v in zip(*points))
    return center, median(dist(center, p) for p in points)


def region_match(current, anchor):
    """Use corresponding regions only, including their spread, never a frame-wide target."""
    a, b = obj(current), obj(anchor)
    subject, spread = cloud(a.get("subject"))
    other, reference_spread = cloud(b.get("subject"))
    background, width = cloud(a.get("background"))
    ref_bg, ref_width = cloud(b.get("background"))
    shared = text(a, "background_id") == text(b, "background_id")
    values = dict(subject_distance=dist(subject, other), separation=dist(subject, background),
                  spread_delta=abs(spread - reference_spread))
    if shared:
        values.update(background_distance=dist(background, ref_bg),
                      background_spread_delta=abs(width - ref_width),
                      separation_delta=abs(values["separation"] - dist(other, ref_bg)))
    review = any(x > .03 for k, x in values.items() if k != "separation")
    result = {k: round(x, 5) for k, x in values.items()}
    if not shared:
        result["background_distance"] = None
    return dict(result, review=review)


def skin_safe(a, b):
    point(a)
    point(b)
    return abs((a[0] - b[0] + 180) % 360 - 180) <= 6 and abs(a[1]-b[1]) <= max(.01, a[1]*.12)


def channel_risks(scan, method, clip, base, frames):
    """Peak frame-aligned growth in decoded endpoint fractions, RGB and union."""
    check(isinstance(scan, dict), "Require full-shot channel scan")
    check(type(frames) is int and frames > 0 and type(scan.get("frames")) is int
          and scan["frames"] == frames and scan.get("method") == method
          and scan.get("clip") == clip and scan.get("base") == base,
          "Channel evidence differs from clip, Prime, method or frame count")
    risks = []
    for edge in ("low", "high"):
        peaks = scan.get(edge)
        check(isinstance(peaks, list) and len(peaks) == 4, "Need RGB and union peaks")
        for channel, peak in zip(("R","G","B","any"), peaks):
            check(0 <= scalar(peak) <= 1, "Invalid channel growth")
            if peak > .001:
                risks.append(f"{edge}_{channel}")
    return risks


def compare(trials, faces, creative=False, *, scans=None, clip=None, frames=None, linear=None):
    """Rank technical evidence conservatively. Creative comparisons never certify WB."""
    names = ("preserve", "primaries_offset", "linear_gain")
    check(set(obj(trials)) == set(names), "Compare two independent trials with clean control")
    base = obj(trials["preserve"])
    text(base, "base")
    check(type(base.get("frame")) is int and base["frame"] >= 0, "Identify source frame")
    check(isinstance(scans, dict) and set(scans) == set(names[1:]), "Require both channel scans")
    first = obj(scans[names[1]])
    if clip is None:
        clip = first.get("clip")
    if frames is None:
        frames = first.get("frames")
    text(dict(clip=clip), "clip")
    check(type(frames) is int and base["frame"] < frames, "Trial outside shot")
    scores, blocked = {}, {}
    for name in names:
        t = obj(trials[name])
        check((t.get("frame"), t.get("base")) == (base["frame"], base["base"]),
              "Use identical Prime and frame")
        risks = [] if name == "preserve" else channel_risks(
            scans[name], name, clip, base["base"], frames)
        if name == "linear_gain":
            try:
                linear_gain(linear, clip, frames)
            except ValueError:
                risks.append("unverified_gamma")
        if abs(level(t.get("subject")) - level(base.get("subject"))) > 2:
            risks.append("exposure")
        for k in ("black", "clipped"):
            check(0 <= scalar(t.get(k)) <= 1, "Invalid endpoint fraction")
            if t[k] > base[k] + .001:
                risks.append(k)
        for k in ("detail_ok", "light_ok"):
            if t.get(k) is not True:
                risks.append(k)
        if faces and (t.get("skin_ok") is not True or not skin_safe(base.get("skin"), t.get("skin"))):
            risks.append("skin")
        if not creative:
            values = [level(x) for x in triple(t.get("rgb"))]
            if min(values) <= 6 or max(values) >= 94:
                risks.append("validation patch")
            scores[name] = round(max(values) - min(values), 4)
        if risks:
            blocked[name] = risks
    check("preserve" not in blocked, "Recheck baseline evidence")
    if creative:
        return dict(technical_wb="unverified", blocked=blocked)
    best = min((k for k in names if k not in blocked), key=scores.get)
    if scores["preserve"] - scores[best] < .5:
        best = "preserve"
    return dict(choice=best, residual=scores, blocked=blocked)


def saturation(s, before, after):
    control = obj(s).get("control")
    if control == "preserve":
        check(s.get("before") == s.get("after"), "Conflicting saturation bypass")
        return control
    check(control == "colorslice" and s.get("available") is True and
          s.get("balance_compared") is True and s.get("cut_ok") is True,
          "Verify global ColorSlice, balance-only alternative and continuity")
    check(scalar(s.get("before")) == 1 and scalar(s.get("after")) >= 0 and s["after"] != 1,
          "Compare against unity")
    if round(abs(s["after"] - 1), 6) > .1:
        text(s, "range_review")
    if before is not None:
        check(skin_safe(before, after), "Recheck skin before accepting saturation")
    return control


def window(w):
    control = obj(w).get("control")
    if control == "preserve":
        check(w.get("stops", 0) == 0, "Conflicting window bypass")
        return dict(control=control)
    check(control in ("subtract", "rescue") and
          isinstance(w.get("alternatives"), list) and all(k in w["alternatives"] for k in ("preserve","subtract","rescue")),
          "Compare global anchor, subtractive fill and rescue")
    check(w.get("motion_ok") is True and w.get("hidden_review") is True and
          w.get("polarity") in ("inside","outside") and 0 < scalar(w.get("softness")) <= 1,
          "Review falloff and motion with guides hidden")
    moving = w.get("moving")
    check(type(moving) is bool and (not moving or w.get("track_verified") is True),
          "Check tracked edges")
    sides = dict(left="right", right="left", top="bottom", bottom="top")
    key = text(w, "key")
    stops = scalar(w.get("stops"))
    if control == "subtract":
        check(key in sides and text(w, "target") == sides[key] and stops < 0,
              "Reduce fill opposite the key")
    else:
        text(w, "rescue_reason")
        check(text(w, "target") == "subject" and stops > 0, "Verify local rescue")
    return dict(control=control, shape="gradient" if control == "subtract" else "ellipse",
                track=moving, stops=stops)

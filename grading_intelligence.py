"""Style-independent scope interpretation and advisory curve trials. No editor I/O."""


def recipe(curve, metric, action, risk):
    return dict(curve=curve, metric=metric, action=action, inspect=risk)


RECIPES = {
    "shape_tone": recipe(
        "Custom",
        "luma",
        "Anchor the pivot and shape one side of the toe or shoulder.",
        "Texture, face level and channel limits",
    ),
    "rotate_hue": recipe(
        "Hue vs Hue",
        "hue",
        "Bracket the sampled hue with wide anchors and turn the center slightly.",
        "Neighbor hues, skin and perceived saturation",
    ),
    "color_by_hue": recipe(
        "Hue vs Sat",
        "chroma",
        "Sample the current hue and ease the center relative to neighbors.",
        "Foliage edges, skin and oversaturation",
    ),
    "weight_by_hue": recipe(
        "Hue vs Lum",
        "luma",
        "Test a small shift on a well-separated hue. Prefer isolation for overlap.",
        "Noise and skin overlap",
    ),
    "color_by_tone": recipe(
        "Lum vs Sat",
        "chroma",
        "Anchor working-space middle gray and taper the selected tonal range.",
        "Bleached highlights and colored shadows",
    ),
    "compress_color": recipe(
        "Sat vs Sat",
        "chroma",
        "Anchor weak colors and roll down the upper range.",
        "Neutral noise and loss of separation",
    ),
    "weight_by_color": recipe(
        "Sat vs Lum",
        "luma",
        "Anchor weak colors and gently shape brightness toward stronger colors.",
        "Muddy colors, faces and edge artifacts",
    ),
}


def plan(goal):
    if goal == "preserve":
        return None
    if not isinstance(goal, str) or goal not in RECIPES:
        raise ValueError("Choose preserve or a goal from color curves")
    return dict(goal=goal, **RECIPES[goal])


def turn(a, b):
    return round((b - a + 180) % 360 - 180, 4)


def interpret(row, prior=None):
    """Rows have already passed controller validation. Never infer intent from color."""
    low, mid, high = row["waveform"]
    checks = []
    report = dict(
        source=row["source"],
        frame=row["frame"],
        stage=row.get("stage"),
        lighting_intent=row.get("lighting_intent"),
        checks=checks,
        waveform_span_pct=round(high - low, 3),
        mid_pct=mid,
    )
    if row["clipped"] > 0.01:
        checks.append("inspect_highlights")
    if row["black"] > 0.01:
        checks.append("inspect_shadows")
    if low > 10:
        checks.append("confirm_raised_floor")
    rgb = row.get("rgb")
    if rgb is None:
        checks.append("hold_global_wb")
    else:
        spread = round(max(rgb) - min(rgb), 3)
        report["neutral_spread_pct"] = spread
        if spread > 3:
            checks.append("check_neutral_under_intended_light")
    skin = row.get("skin")
    if skin and skin[1] < 0.01:
        checks.append("verify_skin_sample")
    if prior:
        if any(row[k] != prior[k] for k in ("frame", "source")):
            checks.append("align_control")
        else:
            delta = report["delta"] = dict(
                control=prior.get("stage"),
                waveform_pct=[
                    round(b - a, 3) for a, b in zip(prior["waveform"], row["waveform"])
                ],
                black=round(row["black"] - prior["black"], 6),
                clipped=round(row["clipped"] - prior["clipped"], 6),
            )
            if delta["black"] > 0 or delta["clipped"] > 0:
                checks.append("inspect_new_endpoints")
            if rgb and prior.get("rgb") and row.get("neutral") == prior.get("neutral"):
                delta["rgb_pct"] = [round(b - a, 3) for a, b in zip(prior["rgb"], rgb)]
            if skin and prior.get("skin"):
                angle, chroma = prior["skin"]
                delta["skin_chroma"] = round(skin[1] - chroma, 5)
                if min(chroma, skin[1]) >= 0.01:
                    delta["skin_deg"] = turn(angle, skin[0])
                if (
                    abs(delta.get("skin_deg", 0)) > 3
                    or abs(delta["skin_chroma"]) > 0.02
                ):
                    checks.append("review_skin_against_control")
    exposure = row.get("exposure_result")
    if exposure:
        report["exposure"] = exposure["decision"]
        report["reasons"] = exposure.get("reasons", [])
        if "summary" in exposure:
            report["render"] = exposure["summary"]
    return report


def describe_render(result):
    """Summarize full-frame evidence without treating a histogram as a light meter."""
    scopes = result["scopes"]
    hist = scopes["histogram_y"]
    strips = scopes["waveform_y_pct"]
    frame = scopes["regions"]["frame"]
    return dict(
        source=scopes["source"],
        decision=result["decision"],
        edge_bins_pct=[round(100 * hist[i] / sum(hist), 3) for i in (0, -1)],
        brightest_p99_strip=max(range(len(strips)), key=lambda i: strips[i][2]),
        ceiling_rgb=frame["ceiling_rgb"],
        floor_rgb=frame["floor_rgb"],
        occupied_hue_bins=sum(n > 0 for n in frame["hue_counts"]),
        observations=result.get("observations", []),
        reasons=result["reasons"],
    )


def compare(request, before, after):
    """Measure signed changes on a target and inspect every declared protection."""
    route = plan(request.get("goal"))
    direction = request.get("direction")
    target = request.get("target")
    protect = request.get("protect")
    if not route or direction not in ("increase", "decrease"):
        raise ValueError("Choose a curve goal and increase or decrease")
    if route["goal"] == "compress_color" and direction != "decrease":
        raise ValueError("Compression requires decrease")
    if (
        not isinstance(protect, list)
        or not all(isinstance(k, str) and k.strip() for k in [target, *protect])
        or target in protect
    ):
        raise ValueError("Supply a target and a separate protect list")
    checks = []
    changes = {}
    for key in dict.fromkeys(["frame", target, *protect]):
        if any(key not in r["regions"] for r in (before, after)):
            raise ValueError("Missing curve region " + key)
        a, b = [r["scopes"]["regions"][key] for r in (before, after)]
        for endpoint in ("ceiling_rgb", "floor_rgb"):
            if any(y > x for x, y in zip(a[endpoint], b[endpoint])):
                checks.append(key + ":" + endpoint)
        angles = a["angle_deg"], b["angle_deg"]
        delta = changes[key] = dict(
            luma=round(
                after["regions"][key]["median_pct"]
                - before["regions"][key]["median_pct"],
                4,
            ),
            hue=turn(*angles) if None not in angles else None,
            chroma=round(b["mean_vector_radius"] - a["mean_vector_radius"], 5),
        )
        if min(a["samples"], b["samples"]) < 32:
            checks.append(key + ":sparse")
        if key in protect:
            for metric, limit in (("luma", 2), ("hue", 3), ("chroma", 0.02)):
                if abs(delta[metric] or 0) > limit:
                    checks.append(key + ":" + metric)
            if (angles[0] is None) != (angles[1] is None):
                checks.append(key + ":unstable_hue")
    movement = changes[target][route["metric"]]
    if movement is None:
        checks.append("target_unverified")
    elif movement * (1 if direction == "increase" else -1) <= 0:
        checks.append("target_direction")
    for name, r in (("before", before), ("after", after)):
        if r["decision"] != "preserve":
            checks.append(name + ":" + r["decision"])
    hold = any(r["decision"] == "hold" for r in (before, after))
    return dict(
        recipe=route,
        target=target,
        direction=direction,
        target_delta=movement,
        changes=changes,
        checks=checks,
        status="hold" if hold else "review" if checks else "inspect_motion",
    )


def hypotheses(profile):
    """Paired observations suggest relationships to test, never a recovered node graph."""
    ideas = []
    if profile.get("mode") != "paired":
        return ideas
    for key, goal in (
        ("custom", "shape_tone"),
        ("hue_vs_hue_deg", "rotate_hue"),
        ("hue_vs_sat", "color_by_hue"),
        ("hue_vs_lum", "weight_by_hue"),
        ("lum_vs_sat", "color_by_tone"),
        ("sat_vs_sat", "compress_color"),
        ("sat_vs_lum", "weight_by_color"),
    ):
        bins = profile["curves"].get(key, [])
        threshold = 3 if goal == "rotate_hue" else 0.02
        candidates = [
            (i, v)
            for i, v in enumerate(bins)
            if v is not None
            and abs(v) >= threshold
            and (goal != "compress_color" or v < 0)
        ]
        if candidates:
            index, delta = max(candidates, key=lambda item: abs(item[1]))
            ideas.append(
                dict(
                    goal=goal,
                    curve=RECIPES[goal]["curve"],
                    field=key,
                    bin=index,
                    observed_delta=delta,
                )
            )
    return ideas

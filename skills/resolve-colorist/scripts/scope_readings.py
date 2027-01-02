"""Supplemental display-referred measurements. Never used to authorize a grade."""

import numpy as np


def levels(a):
    return np.percentile(a, [1, 50, 99], axis=0).T.round(3).tolist()


def conditional(selector, values, edges):
    bins = np.searchsorted(edges, selector, side="right")
    result = []
    for i in range(len(edges) + 1):
        group = values[bins == i]
        result.append(round(float(np.median(group)), 5) if group.size >= 32 else None)
    return result


def region(rgb):
    # Bound percentile sorts on UHD exports. Sample inside each ROI independently.
    step = max(1, int(np.ceil(np.sqrt(np.prod(rgb.shape[:2]) / 131072))))
    pixels = rgb[::step, ::step].reshape(-1, 3) / 65535
    y = pixels @ np.array([0.2126, 0.7152, 0.0722])
    cb = (pixels[:, 2] - y) / 1.8556
    cr = (pixels[:, 0] - y) / 1.5748
    radius = np.hypot(cb, cr)
    angles = np.degrees(np.arctan2(cr, cb)) % 360
    mean_cb, mean_cr = cb.mean(), cr.mean()
    magnitude = np.hypot(mean_cb, mean_cr)
    return dict(
        stride=step,
        samples=len(y),
        floor_rgb=(rgb == 0).sum(axis=(0, 1)).tolist(),
        ceiling_rgb=(rgb == 65535).sum(axis=(0, 1)).tolist(),
        parade_rgb_pct=levels(pixels * 100),
        angle_deg=round(float(np.degrees(np.arctan2(mean_cr, mean_cb)) % 360), 2) % 360
        if magnitude >= 0.01
        else None,
        mean_vector_radius=round(float(magnitude), 5),
        hue_counts=np.histogram(angles[radius >= 0.01], bins=12, range=(0, 360))[
            0
        ].tolist(),
        chroma_by_y=conditional(y, radius, [0.2, 0.4, 0.6, 0.8]),
        y_by_chroma=conditional(radius, y * 100, [0.05, 0.1, 0.2, 0.3]),
    )


def summarize(rgb, y_pct, boxes):
    height, width = y_pct.shape
    strips = np.array_split(y_pct, min(8, width), axis=1)
    return dict(
        source="render_estimate",
        histogram_y=np.histogram(y_pct.clip(0, 100), bins=10, range=(0, 100))[
            0
        ].tolist(),
        waveform_y_pct=[levels(strip.ravel()) for strip in strips],
        regions={
            name: region(rgb[y : y + h, x : x + w])
            for name, (x, y, w, h) in {"frame": [0, 0, width, height], **boxes}.items()
        },
    )

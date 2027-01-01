"""Portable Tropical base and scene trim. Inputs are bounded Rec.709 display values."""

import numpy as np
from PIL import Image

LUMA = np.array([0.2126, 0.7152, 0.0722])


def smooth(z):
    z = np.clip(z, 0, 1)
    return z * z * (3 - 2 * z)


def palette(rgb):
    # V2 design, independent of any source position or image size.
    p = rgb.reshape(-1, 3)
    y = p @ LUMA
    r, g, b = p.T
    green = smooth((g - b - 0.009) / 0.085) * smooth((g - r + 0.055) / 0.075)
    blue = smooth((b - r - 0.02) / 0.18)
    skin = (
        smooth((r - g - 0.055) / 0.131)
        * smooth((r - b - 0.081) / 0.098)
        * smooth((g - b + 0.02) / 0.06)
    )
    m = np.interp(
        y,
        [0, 0.08, 0.16, 0.25, 0.4, 0.55, 0.7, 0.83, 0.95, 1],
        [0.021, 0.037, 0.066, 0.122, 0.244, 0.396, 0.565, 0.681, 0.835, 0.927],
    )
    m -= green * (0.278 * m + 0.025) * smooth(y / 0.13)
    m += skin * 0.058 * np.sin(np.pi * y)
    m += blue * 0.056 * np.sin(np.pi * y * 1.05)
    sat = 0.96 - 0.112 * skin + 0.12 * blue
    out = m[:, None] + (p - y[:, None]) * sat[:, None]
    out += np.outer(
        (1 - skin) * np.sin(np.pi * y) ** 0.8 * (1 - y), [-0.097, 0.014, 0.057]
    )
    out += np.outer(green * np.sin(np.pi * y), [-0.121, 0.022, 0.093])
    out += np.outer(blue, [-0.02, 0.051, -0.022]) + np.outer(
        blue * smooth((y - 0.43) / 0.32), [0.048, -0.042, -0.004]
    )
    out += np.outer(skin * np.sin(np.pi * y), [0.033, 0.019, 0.006])
    out += np.outer(smooth((y - 0.6) / 0.38), [0.047, 0.024, -0.012])
    out += np.outer(1 - smooth(y / 0.23), [0.003, 0.009, 0.023])
    out += np.outer(
        (1 - skin) * (1 - smooth((y - 0.12) / 0.18)) * smooth(y / 0.10),
        [0.015, 0.024, 0.012],
    )
    # Limit gamut excursions by pulling only the outlying colors toward their luma.
    l = np.clip(out @ LUMA, 0.01, 0.99)
    dist = out - l[:, None]
    scale = np.minimum(
        1,
        np.minimum(
            (0.999 - l) / np.maximum(dist.max(1), 1e-7),
            (l - 0.003) / np.maximum(-dist.min(1), 1e-7),
        ),
    )
    data = l[:, None] + dist * scale[:, None]
    return data.reshape(rgb.shape)


def trim(luma, uv, recipe, scene, mask=None, levels=None):
    """Studio-range Y and subsampled CbCr planes. A soft mask enables local adjustments."""
    style = recipe["scenes"][scene]
    y = luma[::2, ::2].astype("f") - 16
    u, v = uv.astype("f") - 128
    offsets = np.asarray(recipe["offsets"], dtype="f") * style["curve"]
    t = np.interp(np.arange(256) - 16, recipe["knots"], offsets).astype("f")
    leaf = smooth((-v - 3) / 10) * smooth((4 - u) / 12) * smooth((y - 12) / 45)
    cyan = smooth((-v - 1) / 10) * smooth((u + 9) / 14)
    dy, cb, cr = recipe["leaf"]
    du = leaf * cb + cyan * recipe["cyan"]
    dv = leaf * cr
    light = leaf * dy
    if mask is not None:
        subject, ambient = levels
        aim = style["aim"] + 0.16 * (ambient - 65)
        amount = np.clip(0.52 * (aim - subject) + style["bias"], *style["lift"])
        m = mask * style["subject"]
        lift = m * amount * (1 - smooth((y - 102) / 70))
        lift *= 0.28 + 0.72 * smooth((y - 8) / 44)
        lift *= 0.6 + 0.4 * smooth((v + 4) / 11)
        light += lift
        du += m * style["tint"][0]
        dv += m * style["tint"][1]
        if style.get("mixed"):
            cool = smooth((u + 8) / 20)
            du -= m * cool * (5 + 0.30 * np.maximum(u, 0))
            dv += m * cool * 2.5
            du += m * smooth((-u - 16) / 19) * 4
            light += m * cool * 3
    delta = np.asarray(
        Image.fromarray(light.astype("f")).resize(
            luma.shape[::-1], Image.Resampling.BILINEAR
        )
    )
    lut = np.arange(256, dtype="f") + t
    right = np.rint(np.clip(lut[luma] + delta, 16, 235)).astype("uint8")
    chroma = np.rint(np.clip(uv + np.stack([du, dv]), 16, 240)).astype("uint8")
    return right, chroma


def build(folder, recipe, scene):
    """Export two serial global stages. Generate the same knots used by trim()."""
    grid = np.indices((65, 65, 65))[::-1].reshape(3, -1).T / 64
    np.savetxt(
        folder / "01-base.cube",
        palette(grid),
        fmt="%.6f",
        header="LUT_3D_SIZE 65",
        comments="",
    )
    knots = recipe["knots"]
    offsets = recipe["offsets"]
    curve = recipe["scenes"][scene]["curve"]
    terms = []
    for i in range(1, len(knots)):
        lo, hi = knots[i - 1 : i + 1]
        step = (offsets[i] - offsets[i - 1]) * curve
        terms.append(f"({step:.7f}f)*sat((y-({lo:.1f}f))/{hi - lo:.1f}f)")
    luma = " +\n        ".join(terms)
    dy, cb, cr = recipe["leaf"]
    code = f"""// Second node after the V2 base. Global display Rec.709 trim only.
DEFINE_UI_PARAMS(strength, Trim Mix, DCTLUI_SLIDER_FLOAT, 1.0, 0.0, 1.0, 0.01)
__DEVICE__ float sat(float x) {{return _fminf(1.0f,_fmaxf(0.0f,x));}}
__DEVICE__ float ease(float x) {{x=sat(x);return x*x*(3.0f-2.0f*x);}}
__DEVICE__ float3 transform(int w,int h,int x,int row,float r,float g,float b) {{
    if (strength<=0.0f || r<0.0f || g<0.0f || b<0.0f || r>1.0f || g>1.0f || b>1.0f)
        return make_float3(r,g,b);
    float gray=0.2126f*r+0.7152f*g+0.0722f*b;
    float y=219.0f*gray, u=224.0f*(b-gray)/1.8556f, v=224.0f*(r-gray)/1.5748f;
    float leaf=ease((-v-3.0f)/10.0f)*ease((4.0f-u)/12.0f)*ease((y-12.0f)/45.0f);
    float shade=ease((-v-1.0f)/10.0f)*ease((u+9.0f)/14.0f);
    float dy=({luma} + leaf*{dy:.6f}f)/219.0f;
    float db=1.8556f*(leaf*({cb:.6f}f)+shade*{recipe["cyan"]:.6f}f)/224.0f;
    float dr=1.5748f*leaf*({cr:.6f}f)/224.0f;
    float dg=-(0.2126f*dr+0.0722f*db)/0.7152f;
    return make_float3(sat(r+strength*(dy+dr)),sat(g+strength*(dy+dg)),sat(b+strength*(dy+db)));
}}
"""
    (folder / "02-trim.dctl").write_text(code)

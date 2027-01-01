"""Export a scene trim and optional full-person Fusion mask sequence offline."""
import json
from pathlib import Path
from string import Template
import tempfile

# Shader family, environment gamma, subject gamma, feather at 512 px width.
SCENES = {
    'window': ('cabin', .974, 1.008, 7),
    'portrait': ('rain', .909, 1.017, 7),
    'cathedral': ('cathedral', .968, 1.020, 4),
    'walking': ('rain', .914, 1.013, 7),
    'lake': ('lake', .981, 1.012, 4),
    'rain-walk': ('lake', .978, 1.019, 4),
    'museum': ('museum', .954, 1.040, 7),
    'balcony': ('balcony', .916, 1.048, 7),
    'street': ('street', .904, 1.053, 4),
    'cabin': ('cabin', .948, 1.012, 7),
}
# Density, highlight shoulder and neutral warmth.
TRIMS = {
    'cabin': (.58, .013, .004),
    'rain': (.75, .032, .012),
    'cathedral': (1., .034, .008),
    'lake': (1., .023, .004),
    'museum': (.45, .022, .003),
    'balcony': (.76, .046, .010),
    'street': (.95, .035, .014),
}


def shader(family):
    weight, shoulder, warmth = TRIMS[family]
    source = Path(__file__).with_name('depth.template').read_text()
    return Template(source).substitute(
        weight=f'{weight:.3f}f', shoulder=f'{shoulder:.3f}f', warmth=f'{warmth:.3f}f',
        street='1.0f' if family == 'street' else '0.0f',
        lake='1.0f' if family == 'lake' else '0.0f',
        redflag='0.135f' if family == 'balcony' else '0.0f',
        cyan='0.220f' if family == 'museum' else '0.0f')


def build(folder, scene, source=None):
    family, background, subject, feather = SCENES[scene]
    settings = dict(scene=scene, environment_gamma=background, subject_gamma=subject,
                    matte=None, shader=f'tropical-depth-{scene}.dctl')
    if folder.exists() or folder.is_symlink():
        raise FileExistsError('Choose an unused output folder')
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        staging = Path(temp) / 'kit'
        staging.mkdir()
        if source is not None:
            from vision_matte import generate
            settings['matte'] = generate(source, staging / 'masks', feather)
        (staging / settings['shader']).write_text(shader(family))
        (staging / 'fusion.json').write_text(json.dumps(settings, indent=2) + '\n')
        staging.rename(folder)
    return settings


# Lighting aliases keep existing commands valid. Use a specific setting when known.
LIGHT = {'waterfall': 'lake', 'daylight': 'cathedral', 'shade': 'street',
         'night': 'window', 'interior': 'museum'}
BASE = {'window': 'interior', 'portrait': 'shade', 'cathedral': 'daylight',
        'walking': 'shade', 'lake': 'waterfall', 'rain-walk': 'waterfall',
        'museum': 'interior', 'balcony': 'daylight', 'street': 'shade', 'cabin': 'interior'}
WARMTH = dict(zip(SCENES, (.53, .88, 1.06, .93, .84, .87, .65, .75, .88, .50), strict=True))


def warm(rgb, scene):
    """Adapt the warm plate's studio-range chroma correction to display RGB."""
    import numpy as np
    from tropical_v3 import smooth as ease
    r, g, b = np.moveaxis(rgb, -1, 0)
    gray = .2126*r + .7152*g + .0722*b
    y, u, v = gray*219, (b-gray)*224/1.8556, (r-gray)*224/1.5748
    skin = ease((v-1)/10)*ease((3-u)/10)*ease((v+.68*u+4)/8)
    green = ease((-v-2)/11)*ease((6-u)/13)
    vivid = ease((u*u+v*v-400)/1600)
    mid = ease((y-11)/81)*(1-ease((y-165)/55))
    soft = ease((y-3)/52)*(1-ease((y-103)/104))
    gain = WARMTH[scene]*(1-.94*skin)*(1-.70*ease((u-6)/16))*(1-.62*vivid)
    leaf = green*ease((y-24)/79)*WARMTH[scene]
    du = -gain*(9.3*mid+1.3*soft)-leaf*5*(1-ease((y-150)/68))
    dv = gain*(7*mid+1.1*soft)+leaf*1.6
    lift = gain*(5.7*soft+3.9*mid)+leaf*3.4
    bound = np.clip((219-y-1.54*v)/(1+lift+1.54*dv), 0, 1)
    bound = np.minimum(bound, np.clip((y+1.814*u+2)/(1+np.maximum(0, -lift-1.814*du)), 0, 1))
    dr, db = dv*1.5748/224, du*1.8556/224
    dg = -(.2126*dr+.0722*db)/.7152
    return np.clip(rgb + bound[..., None]*(lift[..., None]/219 + np.stack((dr,dg,db), -1)), 0, 1)


def finish(rgb, family):
    """Vectorized offline equivalent of depth.template."""
    import numpy as np
    from tropical_v3 import smooth as ease
    weight, shoulder, warmth = TRIMS[family]
    street = family == 'street'
    r, g, b = np.moveaxis(rgb, -1, 0)
    y = .2126*r + .7152*g + .0722*b
    c = np.ptp(rgb, axis=-1)
    skin = ease((r-g+.008)/.068)*ease((r-b+.018)/.094)*ease((g-b+.068)/.078)
    mid = ease((y-.052)/.25)*(1-ease((y-.60)/.30))
    leaf = ease((g-r+.01)/.095)*ease((g-b)/.10)
    vivid = ease((c-.20)/.35)
    amount = weight*(1-skin)
    density = mid*ease((c-.015)/.145)*amount
    sat = 1+density*(.081-.12*vivid-.105*street*leaf-.052*street)
    shirt = street*ease((y-.53)/.21)*ease((b-g)/.05)*(1-ease((c-.065)/.12))
    sat *= 1-.56*shirt
    calm = (1-ease((c-.024)/.115))*amount
    reflection = (family == 'lake')*calm*ease((y-.22)/.31)*(1-ease((y-.78)/.21))
    shade = calm*ease((y-.04)/.13)*(1-ease((y-.23)/.19))
    tint = warmth*ease((y-.175)/.38)*(1-ease((y-.73)/.245))*(1-ease((c-.045)/.17))*(1-skin)
    acid = street*ease((g-b-.14)/.28)*ease((g-r+.095)/.19)
    red = (family == 'balcony')*.135*ease((r-g-.18)/.21)*ease((b-g+.07)/.09)
    cyan = (family == 'museum')*.22*ease((b-r-.03)/.15)*ease((y-.38)/.28)
    luma = (y-density*(.037+.024*leaf+.013*vivid)-ease((y-.82)/.18)*.012*amount
            -shoulder*ease((y-.645)/.355)-.037*acid)
    delta = sat[..., None]*(rgb-y[..., None])
    delta += np.stack((-.009*shade-.028*reflection, .002*(shade+reflection),
                       .008*shade+.027*reflection), -1)
    delta *= (1-.24*acid+red-cyan)[..., None]
    delta += np.stack((tint, .12*tint, -tint), -1)
    ratio = np.minimum((luma-.002)/np.maximum(.00001, -delta.min(-1)),
                       (.999-luma)/np.maximum(.00001, delta.max(-1)))
    return np.clip(luma[..., None]+np.clip(ratio, 0, 1)[..., None]*delta, 0, 1)


def export(folder, scene):
    import numpy as np
    grid = np.indices((65, 65, 65))[::-1].reshape(3, -1).T / 64
    np.savetxt(folder/'03-warm.cube', warm(grid, scene), fmt='%.6f',
               header='LUT_3D_SIZE 65', comments='')
    family, background, subject, _ = SCENES[scene]
    (folder/'04-depth.dctl').write_text(shader(family))
    settings = dict(environment_gamma=background, subject_gamma=subject,
                    matte=None, isolation='auto', review_required=True)
    (folder/'fusion.json').write_text(json.dumps(settings, indent=2)+'\n')

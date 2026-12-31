"""Local face rescue for normalized Rec.709 RGB before a display look."""
import numpy as np


def balance_hold(mark, issues):
    """Patch statistics can disqualify a surface, never certify its material."""
    return (mark.get('neutral_verified') is not True or
            len({p[0] for p in mark.get('check', [])}) < 2 or
            any(reason in ('unreliable neutral', 'neutral drift', 'neutral cast shift')
                for _, reason in issues))


def _smooth(t):
    t = np.clip(t, 0, 1)
    return t*t*(3-2*t)


def lift(rgb, amount):
    """Equal RGB offsets retain chroma differences. Roll off before peak white."""
    if not 0 <= amount <= .12:
        raise ValueError('Expected a lift from 0 to 0.12')
    y = np.asarray(rgb) @ [.2126, .7152, .0722]
    delta = amount * _smooth(y/.1) * _smooth((.75-y)/.5)
    return rgb + (delta * _smooth((1-np.max(rgb, axis=-1))/.2))[..., None]


def matte(tracks, frame, width, height):
    """Union of feathered [frame, cx, cy, rx, ry, opacity] tracks in output pixels."""
    result = np.zeros((height, width), dtype=np.float32)
    y, x = np.ogrid[:height, :width]
    for track in tracks:
        keys = np.asarray(track, dtype=float)
        if (keys.ndim != 2 or keys.shape[1] != 6 or not np.isfinite(keys).all()
                or np.any(np.diff(keys[:,0]) <= 0) or np.any(keys[:,3:5] <= 0)
                or np.any((keys[:,5] < 0) | (keys[:,5] > 1))):
            raise ValueError('Invalid face track')
        if keys[0,0] <= frame <= keys[-1,0]:
            cx, cy, rx, ry, alpha = [np.interp(frame, keys[:,0], col) for col in keys.T[1:]]
            radius = np.hypot((x-cx)/rx, (y-cy)/ry)
            np.maximum(result, alpha*_smooth((1-radius)/.48), out=result)
    return result

"""Choose isolation from shot evidence within the current Resolve policy."""
from resolve_edition import current


def tropical_route(subject, *, vision=False, authorized=False):
    """Route a shot assessment. Never open Resolve or infer permission from edition."""
    if subject == "empty":
        return "off"
    if subject == "simple" and vision:
        return "Apple Vision"
    if subject not in ("simple", "complex"):
        raise ValueError("Assess subject isolation before choosing a mask")
    if authorized is True and subject == "complex":
        caps = current()
        if (caps.source == "live" and not caps.app_store
                and caps.choose("magic_mask") == "magic_mask"):
            return "Magic Mask"
    return "review"


def apply_native(subject, clip, *, authorized, seeded, vision=False):
    """Use only on a guarded local working version inside a verified edition context."""
    route = tropical_route(subject, vision=vision, authorized=authorized)
    if route == "Magic Mask":
        import roto
        roto.magic(clip, seeded=seeded, complex_edge=True)
    return route


def assess(masks):
    """Conservative screening of downsampled alpha. Components cannot prove identity."""
    import numpy as np
    previous = None
    visible = missing = False
    for mask in masks:
        active = mask >= 128
        area = active.mean()
        if area < .015:
            missing = True
            continue
        if area > .93:
            return 'complex'
        visible = True
        if previous is not None:
            overlap = (previous & active).sum() / (previous | active).sum()
            if overlap < .55:
                return 'complex'
        previous = active
        points = set(zip(*np.nonzero(active)))
        components = 0
        while points:
            pending = [points.pop()]
            count = 0
            while pending:
                y, x = pending.pop()
                count += 1
                for pt in ((y-1,x), (y+1,x), (y,x-1), (y,x+1)):
                    if pt in points:
                        pending.append(pt)
                        points.remove(pt)
            if count >= active.size * .01:
                components += 1
        if components != 1:
            return 'complex'
    if not visible:
        return 'empty'
    return 'complex' if missing else 'simple'

"""Generate a subtle SDR finish with broad warm-hue protection after the group CSTs."""
import argparse
from pathlib import Path

import numpy as np


def smooth(x):
    t = np.clip(x, 0, 1)
    return t*t*(3-2*t)


def pearl(rgb):
    y = rgb @ [.2126,.7152,.0722]
    cb, cr = (rgb[:,2]-y)/1.8556, (rgb[:,0]-y)/1.5748
    angle = np.degrees(np.arctan2(cr, cb))
    distance = np.abs((angle-119+180)%360-180)
    weight = smooth((distance-42)/30)*smooth((np.hypot(cb,cr)-.025)/.055)
    weight *= smooth((y-.12)/.18)*smooth((.96-y)/.20)
    # Cool the darker colors and soften high chroma. Taper at both signal limits.
    tone = (1-y[:,None])*[-.012,.012,.021] + y[:,None]*[.016,.010,-.006]
    delta = tone - .075*(rgb-y[:,None])
    return np.clip(rgb+weight[:,None]*delta, 0, 1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    b,g,r = np.mgrid[0:1:65j,0:1:65j,0:1:65j]
    with args.output.open('x') as file:
        np.savetxt(file, pearl(np.stack([r,g,b],-1).reshape(-1,3)),
                   fmt='%.7f',header='LUT_3D_SIZE 65',comments='')

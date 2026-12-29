"""Compare 30 fps Agent inserts with their approved source renders."""
from pathlib import Path
import sys
import json

import av
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root/'skills/cinematic-sound-designer/scripts')]
from travel_agent import validate
from soundcheck import load, measure


def decode(path):
    frames = []
    with av.open(str(path)) as c:
        stream = c.streams.video[0]
        stream.cctx.thread_count = 6
        if stream.average_rate != 30:
            raise ValueError('Expected 30 fps')
        for i, frame in enumerate(c.decode(stream)):
            if round(frame.time * 30) != i:
                raise ValueError(f'Discontinuous PTS at {i}')
            frames.append(frame.reformat(width=96, height=54, format='rgb24').to_ndarray())
        if not frames or len(frames) != stream.frames:
            raise ValueError('Missing frames')
        return (stream.cctx.width, stream.cctx.height), np.array(frames, dtype=np.int16)


def compare(source, candidate, rows):
    dims, a = decode(source)
    size, b = decode(candidate)
    if size != dims or a.shape != b.shape:
        raise ValueError('Changed duration or dimensions')
    n = len(a)
    validate(n, rows)
    mask = np.zeros(n, dtype=bool)
    for rec, _, count, _ in rows:
        mask[rec:rec+count] = True
    delta = np.abs(a-b).mean(axis=(1, 2, 3))
    x, y = [load(p)[:, :n*1600] for p in (source, candidate)]
    corr = float(np.corrcoef(x.flatten(), y.flatten())[0, 1])
    if not corr > .99999 or np.any(delta[~mask] > 1):
        raise ValueError('Audio or protected picture changed')
    return dict(frames=n, changed=int((delta > 1).sum()), planned=int(mask.sum()),
                outside=float(delta[~mask].max(initial=0)), audio=corr, sound=measure(y, n*1600))


if __name__ == '__main__':
    source, dest, plan = map(Path, sys.argv[1:])
    for name, rows in json.loads(plan.read_text()).items():
        result = compare(source/(name+'-proof.mov'), dest/(name+'.mov'), rows)
        print(name, json.dumps(result), flush=True)

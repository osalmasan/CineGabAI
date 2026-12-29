"""Local stereo A/B. Use the repository's offline travel_python environment."""
import argparse
from fractions import Fraction
import json
import re

import av
import numpy as np

RATE = 48000


def samples(frames, fps):
    rate = Fraction(fps)
    if frames <= 0 or rate <= 0:
        raise ValueError('Positive frame count and rate required')
    return round(frames * RATE / rate)


def load(path):
    with av.open(str(path)) as c:
        if len(c.streams.audio) != 1:
            raise ValueError('Supply one stereo mix at a time')
        stream = c.streams.audio[0]
        if stream.cctx.sample_rate != RATE or stream.cctx.channels != 2:
            raise ValueError('Expected 48 kHz stereo')
        rs = av.AudioResampler(format='fltp', layout='stereo', rate=RATE)
        chunks = [y.to_ndarray() for f in c.decode(stream) for y in rs.resample(f)]
        chunks.extend(y.to_ndarray() for y in rs.resample(None))
        return np.hstack(chunks)


def measure(x, expected):
    if x.shape != (2, expected) or expected < RATE * .4 or not np.isfinite(x).all():
        raise ValueError('Invalid samples, length mismatch or under 400 ms')
    power = np.mean(x.astype(float)**2)
    if not power:
        raise ValueError('Silent mix')
    mono = np.mean(x.mean(axis=0, dtype=float)**2)
    graph = av.filter.Graph()
    src = graph.add_abuffer(sample_rate=RATE, format='fltp', layout='stereo')
    meter = graph.add('ebur128', 'peak=true')
    sink = graph.add('abuffersink')
    src.link_to(meter)
    meter.link_to(sink)
    graph.configure()
    old = av.logging.get_level()
    try:
        av.logging.set_level(av.logging.INFO)
        with av.logging.Capture() as logs:
            for pos in range(0, expected, 4800):
                block = np.ascontiguousarray(x[:, pos:pos+4800], dtype='float32')
                if block.shape[1] < 4800:
                    block = np.pad(block, ((0,0),(0,4800-block.shape[1])))
                frame = av.AudioFrame.from_ndarray(block, format='fltp', layout='stereo')
                frame.pts, frame.sample_rate, frame.time_base = pos, RATE, Fraction(1,RATE)
                src.push(frame)
                try:
                    while True:
                        sink.pull()
                except BlockingIOError:
                    pass
            src.push(None)
            try:
                while True:
                    sink.pull()
            except (EOFError, BlockingIOError):
                pass
    finally:
        av.logging.set_level(old)
    lines = ''.join(row[2] for row in logs if row[1]=='ebur128')
    readings = re.findall(r' I:\s*([\d.-]+) LUFS.*? TPK:\s*([\d.inf-]+)\s+([\d.inf-]+)', lines)
    if not readings or float(readings[-1][0]) <= -70:
        raise ValueError('No usable integrated loudness')
    level, left, right = map(float, readings[-1])
    return dict(lufs=level, peak=max(left,right),
                mono_loss=round(float(-10*np.log10(max(mono/power,1e-12))),2))


def match(a, b):
    target = min(a['lufs'], b['lufs'])
    return [round(target - x['lufs'], 2) for x in (a,b)]


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('frames', type=int)
    cli.add_argument('fps')
    cli.add_argument('mix', nargs=2)
    args = cli.parse_args()
    a, b = [measure(load(p), samples(args.frames,args.fps)) for p in args.mix]
    print(json.dumps(dict(A=a, B=b, audition_gain_db=match(a,b))))

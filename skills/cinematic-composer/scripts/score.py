"""Compile original General MIDI notes in relative frames to 48 kHz sampler events."""
import argparse
from fractions import Fraction
import json
from pathlib import Path


def compile_score(frames, fps, notes):
    rate = Fraction(str(fps))
    if type(frames) is not int or frames <= 0 or rate <= 0 or not notes:
        raise ValueError('Expected a positive lock, cadence and notes')
    step = 48000 / rate
    events = []
    for program, start, end, key, velocity in notes:
        if any(type(x) is not int or x not in range(128) for x in (program,key,velocity)) or not velocity:
            raise ValueError('Expected program/key 0–127 and velocity 1–127')
        a, b = Fraction(str(start)), Fraction(str(end))
        first, last = round(a*step), round(b*step)
        if not 0 <= a < b <= frames or first >= last:
            raise ValueError('Note outside lock or too short')
        events.extend([(first,program,key,velocity),(last,program,key,0)])
    events.sort()
    active = set()
    for pos,program,key,velocity in events:
        if velocity:
            if (program,key) in active:
                raise ValueError(f'Overlapping program {program}, key {key} at sample {pos}')
            active.add((program,key))
        else:
            active.remove((program,key))
    return round(frames*step),events


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('score',type=Path)
    cli.add_argument('output',type=Path)
    args = cli.parse_args()
    data = json.loads(args.score.read_text())
    samples,events = compile_score(data['frames'],data['fps'],data['notes'])
    with args.output.open('x') as f:
        json.dump(dict(samples=samples,events=events),f)

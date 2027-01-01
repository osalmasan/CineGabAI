"""Generate all-person alpha sequences for manual Fusion review on macOS."""
import itertools
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

from learned_preview import pictures


def write_masks(masks, folder, size, feather):
    current = next(masks, None)
    if current is None:
        raise ValueError('No mask frames')
    previous = current
    for index, following in enumerate(itertools.chain(masks, [None])):
        last = following is None
        if last:
            following = current
        blend = .55 * current + .225 * (previous + following)
        alpha = Image.fromarray(blend.round().astype('uint8'))
        alpha = alpha.filter(ImageFilter.GaussianBlur(feather)).resize(size)
        image = Image.new('RGBA', size)
        image.putalpha(alpha)
        image.save(folder / f'm_{index:04d}.png', compress_level=2)
        previous, current = current, following
    return index + 1


def segment(process, frames, rate, size):
    width, height = size
    bgra = np.full((height, width, 4), 255, dtype='uint8')
    for fps, rgb in frames:
        if fps != rate or rgb.shape != (height, width, 3):
            raise ValueError('Use one constant-size, constant-rate shot')
        bgra[:, :, :3] = rgb[:, :, ::-1]
        process.stdin.write(bgra)
        process.stdin.flush()
        header = process.stdout.readline()
        if not header:
            raise RuntimeError('Vision did not return a mask')
        w, h = map(int, header.split())
        raw = process.stdout.read(w * h)
        mask = Image.frombytes('L', (w, h), raw)
        yield np.asarray(mask.resize((512, max(1, round(512 * height / width)))), dtype='f')


def generate(source, folder, feather):
    if sys.platform != 'darwin':
        raise ValueError('Apple Vision requires macOS')
    frames = pictures(source)
    first = next(frames, None)
    if first is None:
        raise ValueError('Supply one local constant-rate video shot')
    rate, rgb = first
    height, width = rgb.shape[:2]
    folder.mkdir()
    cmd = ['swift', str(Path(__file__).with_name('person.swift')), str(width), str(height)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        try:
            masks = segment(process, itertools.chain([first], frames), rate, (width, height))
            count = write_masks(masks, folder, (width, height), feather)
            process.stdin.close()
            if process.wait():
                raise RuntimeError('Vision segmentation failed')
        finally:
            if process.poll() is None:
                process.kill()
    return dict(first='masks/m_0000.png', frames=count, fps=str(rate) if rate else None, width=width,
                height=height, channel='alpha', scope='all people', review_required=True)

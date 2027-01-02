"""Offline, display-referred grade studies and two-node auditions."""
import hashlib
import tempfile

import av
import numpy as np
from PIL import Image

from creative_profile import check_key

LUMA = np.array([.2126, .7152, .0722])
LEVELS = [5, 25, 50, 75, 95]
HUES = ('red', 'yellow', 'green', 'cyan', 'blue', 'magenta')


def read_frames(path):
    if not path.is_file():
        raise ValueError('Expected a local still or movie')
    with path.open('rb') as source, av.open(source, options={'protocol_whitelist': 'pipe'}) as media:
        if not media.streams.video:
            raise ValueError('Missing picture')
        stream = media.streams.video[0]
        if stream.frames == 1 or media.format.name in ('png_pipe', 'jpeg_pipe', 'image2'):
            times = [0]
        elif stream.duration:
            times = [int(stream.duration*(i+.5)/12) for i in range(12)]
        else:
            raise ValueError('Use a seekable clip with known duration or a PNG still')
        frames = {}
        for offset in times:
            pts = (stream.start_time or 0)+offset
            if offset:
                media.seek(pts, stream=stream)
            for frame in media.decode(stream):
                if frame.color_trc in (16, 18) or frame.color_primaries == 9 or frame.colorspace in (9, 10):
                    raise ValueError('Convert HDR or Rec.2020 to display Rec.709 first')
                if len(times) > 1 and frame.pts is None:
                    raise ValueError('Missing video timestamp')
                if len(times) > 1 and frame.pts < pts and frame.pts + (frame.duration or 1) <= pts:
                    continue
                width = min(640, frame.width)
                height = round(width*frame.height/frame.width)
                if min(width, height) < 16 or height > 2048:
                    raise ValueError('Unsupported aspect or frame size')
                rgb = frame.reformat(width=width, height=height, format='rgb24').to_ndarray()
                frames[float((frame.pts or 0)-(stream.start_time or 0))*float(stream.time_base)] = rgb/255.
                break
            else:
                raise ValueError('Could not sample requested timestamp')
        duration = float(stream.duration*stream.time_base) if len(times) > 1 else 0.
        return duration, frames


def hue_weights(rgb):
    # Six continuous sectors around the neutral axis, fading near gray.
    r, g, b = rgb.T
    angle = np.arctan2(np.sqrt(3)*(g-b), 2*r-g-b)*3/np.pi
    return np.maximum(0, 1-abs((angle[:, None]-np.arange(6)+3) % 6-3))


def describe(rgb):
    # Ignore solid black border rows and columns, retain dark picture detail.
    active = rgb.max(axis=2) > .025
    pixels = rgb[active.any(axis=1)][:, active.any(axis=0)].reshape(-1, 3)
    if len(pixels) < 128:
        raise ValueError('Empty picture')
    pixels = pixels[::max(1, len(pixels)//20000)]
    y = pixels @ LUMA
    tone = np.percentile(y, LEVELS)
    if tone[-1]-tone[0] < .06:
        raise ValueError('Insufficient tonal range')
    chroma = np.ptp(pixels, axis=1)
    tint = []
    for low, high in ((0, .33), (.33, .67), (.67, 1.001)):
        mask = (y >= low) & (y < high) & (chroma < .12)
        tint.append(np.median(pixels[mask]-y[mask, None], axis=0) if mask.sum() >= 32 else [np.nan]*3)
    weights = hue_weights(pixels)*(chroma > .06)[:, None]
    sectors = [np.median(chroma[w > .5]) if (w > .5).sum() >= 32 else np.nan for w in weights.T]
    return np.r_[tone, np.ravel(tint), np.percentile(chroma, 80), sectors, weights.mean(axis=0)]


def aggregate(rows):
    return np.ma.median(np.ma.masked_invalid(rows), axis=0).filled(np.nan)


def unpack(values):
    return np.array([np.nan if x is None else x for x in values])


def pack(values):
    return [round(float(x), 6) if np.isfinite(x) else None for x in values]


def curve_evidence(rgb, before=None):
    """Condition on source pixels so edits cannot shift samples between bins."""
    source = rgb if before is None else before
    active = source.max(axis=2) > .025
    crop = np.ix_(active.any(axis=1), active.any(axis=0))

    def sample(frame):
        pixels = frame[crop].reshape(-1, 3)
        return pixels[::max(1, len(pixels)//20000)].astype(float)

    a = sample(source)
    b = a if before is None else sample(rgb)
    y, sat = a @ LUMA, np.ptp(a, axis=1)
    level, color = b @ LUMA, np.ptp(b, axis=1)
    bands = np.minimum(4, (y*5).astype(int))
    strengths = np.searchsorted([.05, .1, .2, .4], sat, side='right')
    hues = np.where(sat > .06, hue_weights(a).argmax(axis=1), -1)

    def medians(selector, values, count=5):
        return [np.median(group) if len(group) >= 32 else np.nan
                for i in range(count) for group in [values[selector == i]]]

    result = {}
    if before is not None:
        def angle(pixels):
            r, g, b = pixels.T
            return np.arctan2(np.sqrt(3)*(g-b), 2*r-g-b)
        rotation = (np.degrees(angle(b)-angle(a))+180) % 360-180
        # Large rotations near the wrap are ambiguous for a small curve trial.
        reliable = (color > .06) & (abs(rotation) < 90)
        result['hue_vs_hue_deg'] = medians(np.where(reliable, hues, -1), rotation, 6)
        level -= y
        color -= sat
    result.update(custom=medians(bands, level), lum_vs_sat=medians(bands, color),
                  hue_vs_sat=medians(hues, color, 6), hue_vs_lum=medians(hues, level, 6),
                  sat_vs_lum=medians(strengths, level))
    if before is not None:
        result['sat_vs_sat'] = medians(strengths, color)
    return result


def measure(path, before=None, curves=None):
    duration, frames = read_frames(path)
    if before:
        length, controls = read_frames(before)
        if abs(duration-length) > .001 or list(frames) != list(controls):
            raise ValueError('Check alignment, duration and sample timestamps')
    rows, deltas, valid = [], [], []
    for t, rgb in frames.items():
        try:
            row = describe(rgb)
            if before:
                control = controls[t]
                base = describe(control)
        except ValueError:
            continue
        if before:
            if control.shape != rgb.shape or np.corrcoef(
                    (control @ LUMA).ravel(), (rgb @ LUMA).ravel())[0, 1] < .90:
                raise ValueError('Check picture alignment in before/after pair')
            deltas.append(row-base)
        if curves is not None:
            curves.append(curve_evidence(rgb, control if before else None))
        rows.append(row)
        valid.append(rgb)
    if not rows:
        raise ValueError('No usable samples with tonal detail')
    return aggregate(rows), aggregate(deltas) if deltas else None, valid


def study(args):
    if args.before and len(args.before) != len(args.references):
        raise ValueError('Supply one before for each reference')
    rows, changes, seen = [], [], set()
    studies = []
    count = 0
    for i, path in enumerate(args.references):
        evidence = []
        row, change, frames = measure(path, args.before[i] if args.before else None, evidence)
        studies.append({key: aggregate([e[key] for e in evidence]) for key in evidence[0]})
        digest = hashlib.sha256()
        for rgb in frames:
            digest.update(rgb.tobytes())
        if digest.digest() in seen:
            raise ValueError('Remove duplicate reference samples')
        seen.add(digest.digest())
        rows.append(row)
        count += len(frames)
        if change is not None:
            changes.append(change)
    center = aggregate(rows)
    spread = np.ptp(np.array(changes or rows)[:, 2])
    return dict(schema='style-v1', mode='paired' if changes else 'appearance',
                references=len(rows), samples=count, median_luma_range=round(float(spread), 5),
                curves={key: pack(aggregate([s[key] for s in studies])) for key in studies[0]},
                tone=pack(center[:5]), tint=pack(center[5:14]), density=pack(center[14:21]),
                palette=dict(zip(HUES, pack(center[21:]))),
                change=pack(aggregate(changes)[:21]) if changes else None)


def recipe(profile, target, mix):
    if not 0 <= mix <= 1:
        raise ValueError('Mix must be between 0 and 1')
    if profile['mode'] == 'paired':
        delta = unpack(profile['change'])
    else:
        delta = unpack(profile['tone']+profile['tint']+profile['density'])-target[:21]
        mix *= .4
    if profile['median_luma_range'] > .18:
        mix *= .5
    delta = np.nan_to_num(delta)*mix
    # Limit slopes between measured knots and pin both endpoints.
    x = np.r_[0., target[:5], 1.]
    shift = np.r_[0., np.clip(delta[:5], -.08, .08), 0.]
    for indices in (range(1, 6), range(5, 0, -1)):
        step = indices.step
        for i in indices:
            j = i-step
            limit = .65*abs(x[i]-x[j])
            shift[i] = np.clip(shift[i], shift[j]-limit, shift[j]+limit)
    tint = np.clip(delta[5:14].reshape(3, 3), -.025, .025)
    gain = np.clip(delta[14:]/np.maximum(.12, np.nan_to_num(target[14:21])), -.25, .25)
    return x, shift, tint, gain


def transform(rgb, params, stage):
    x, shift, tint, gain = params
    pixels = rgb.reshape(-1, 3)
    y = pixels @ LUMA
    if stage == 1:
        result = pixels + np.interp(y, x, shift)[:, None]
    else:
        cast = np.stack([np.interp(y, [0, .16, .5, .84, 1], [0, *channel, 0])
                         for channel in tint.T], axis=1)
        weights = hue_weights(pixels)
        # Reduce changes around reds and yellows. This cannot identify skin.
        guard = 1-.65*weights[:, :2].sum(axis=1)
        saturation = (.6*gain[0]+.4*(weights @ gain[1:]))*guard
        result = pixels + (pixels-y[:, None])*saturation[:, None] + cast*guard[:, None]
    return np.clip(result.reshape(rgb.shape), 0, 1)


def preview(run, args, profile):
    target, _, frames = measure(args.target)
    params = recipe(profile, target, args.mix)
    run.dir.mkdir(parents=True, exist_ok=True)
    folder = tempfile.mkdtemp(prefix='style-', dir=run.dir)
    grid = np.indices((33, 33, 33))[::-1].reshape(3, -1).T/32
    for stage, name in enumerate(('01-tone', '02-color'), 1):
        np.savetxt(f'{folder}/{name}.cube', transform(grid, params, stage),
                   header='LUT_3D_SIZE 33', comments='', fmt='%.7f')
    comparisons = []
    for index in np.linspace(0, len(frames)-1, min(4, len(frames)), dtype=int):
        rgb = frames[index]
        result = transform(transform(rgb, params, 1), params, 2)
        comparisons.append(np.hstack((rgb, result)))
    Image.fromarray(np.rint(np.vstack(comparisons)*255).astype('uint8')).save(f'{folder}/comparison.png')
    return dict(folder=folder, mode=profile['mode'], mix=args.mix, tone_shift=pack(params[1]),
                tint=pack(params[2].ravel()), density_gain=pack(params[3]))


def command(run, args):
    key = 'style-'+args.key
    check_key(key)
    if args.action == 'style-study':
        result = study(args)
        from grading_intelligence import hypotheses
        run.creative.reference(key, result)
        return dict(result, curve_hypotheses=hypotheses(result))
    record = run.creative.read()['looks'].get(key)
    if not record or record['metrics'].get('schema') != 'style-v1':
        raise ValueError('Unknown study')
    if not record['approved'] and record['source'] != run.dir.name:
        raise ValueError('Preview unapproved trials in their original project')
    return preview(run, args, record['metrics'])

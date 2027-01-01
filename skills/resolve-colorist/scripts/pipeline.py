"""Local profile evidence, Resolve script preparation and matched stage proofs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import sys
import numpy as np
import json
import xml.etree.ElementTree as ET
from itertools import islice
from pathlib import Path

import av

from camera_match import compare_chain
from color_groups import group_plan, scenes
from window_check import decode
from face_rescue import balance_hold

ROOT = Path(__file__).resolve().parent
PACK = Path.home()/'.config/cinegabai/color'
STAGES = ('cst', 'balance', 'exposure', 'window', 'skin', 'match', 'look', 'reload')


def field(data, number):
    """Read one unambiguous varint or length-delimited field from a DVTM message."""
    if not isinstance(data, bytes):
        raise ValueError('Expected DVTM message')
    pos = 0
    value = None

    def integer():
        nonlocal pos
        result = 0
        for shift in range(0, 70, 7):
            if pos >= len(data):
                break
            byte = data[pos]
            pos += 1
            result |= (byte & 127) << shift
            if byte < 128:
                return result
        raise ValueError('Malformed DVTM integer')

    while pos < len(data):
        key, wire = divmod(integer(), 8)
        if not key or wire not in (0, 1, 2, 5):
            raise ValueError('Invalid DVTM field')
        if wire == 0:
            item = integer()
        else:
            size = integer() if wire == 2 else {1:8, 5:4}[wire]
            item = data[pos:pos+size]
            pos += size
            if pos > len(data):
                raise ValueError('Truncated DVTM message')
        if key == number:
            if value is not None:
                raise ValueError('Conflicting DVTM fields')
            value = item
    if value is None:
        raise ValueError('Missing DVTM field')
    return value


def nano_mode(packet):
    if b'dvtm_ow001.proto' not in packet:
        raise ValueError('Unknown Nano schema')
    return field(field(field(packet, 2), 4), 1)


def classify(tags, *, sony=None, nano=None, iphone=False, stream_tags=None, pocket=None):
    if sum((sony is not None, nano is not None, iphone, pocket is not None)) != 1:
        raise ValueError('Missing or conflicting camera evidence')
    if sony == ('s-gamut3-cine', 's-log3-cine') and tags == (2,2,2):
        return 'sony-slog3-cine'
    if iphone and tags == (9,18,9) and stream_tags == tags:
        return 'iphone-hlg'
    if tags == (1,1,1):
        if pocket == 'D-Log':
            return 'pocket-dlog'
        if pocket == 'Rec.709':
            return 'pocket-sdr'
        if nano == 19:
            return 'nano-dlog-m'
        if iphone:
            return 'iphone-sdr'
    raise ValueError('Unsupported or contradictory profile. Verify capture settings.')


def verify_encoding(profile, codec, fmt, levels):
    tested = {
        'sony-slog3-cine': ('h264', 'yuv422p10le', 2),
        'pocket-dlog': ('hevc', 'yuv420p10le', 1),
        'pocket-sdr': ('hevc', 'yuv420p10le', 1),
        'nano-dlog-m': ('hevc', 'yuv420p10le', 1),
        'iphone-hlg': ('hevc', 'yuv420p10le', 1),
        'iphone-sdr': ('h264', 'yuv420p', 1),
    }
    if tested.get(profile) != (codec, fmt, levels):
        raise ValueError('Unverified codec, bit depth or range. Review before transforming.')


def video_track(streams):
    tracks = [s for s in streams if not (s.disposition & av.stream.Disposition.attached_pic)]
    if len(tracks) != 1 or tracks[0] is not streams[0]:
        raise ValueError('Require a single primary video before any attached artwork')
    return tracks[0]


def detect(path):
    path = Path(path).resolve(strict=True)
    evidence = {}
    with av.open(str(path)) as c:
        stream = video_track(c.streams.video)
        ctx = stream.codec_context
        stream_tags = (ctx.color_primaries, ctx.color_trc, ctx.colorspace)
        metadata = c.metadata
        model = metadata.get('com.apple.quicktime.model','')
        if model.startswith('iPhone') and metadata.get('com.apple.quicktime.make') == 'Apple':
            evidence['iphone'] = True
        if metadata.get('encoder') == 'DJI OsmoPocket4':
            if metadata.get('com.dji.camera.CameraModel') != 'OP-041':
                raise ValueError('Missing or contradictory Pocket 4 model')
            evidence['pocket'] = metadata.get('com.dji.camera.ColorGammaSxS', '')
        if metadata.get('encoder') == 'DJI Osmo Nano':
            tracks = [s for s in c.streams if s.metadata.get('handler_name') == 'CAM meta']
            if len(tracks) != 1:
                raise ValueError('Missing Nano camera metadata')
            packet = next((p for p in islice(c.demux(tracks[0]), 8) if p.size), None)
            if packet is None:
                raise ValueError('Empty Nano metadata')
            evidence['nano'] = nano_mode(bytes(packet))
        if metadata.get('major_brand') == 'XAVC':
            files = [p for p in path.parent.iterdir()
                     if p.name.casefold() == (path.stem+'M01.XML').casefold()]
            if len(files) != 1:
                raise ValueError('Need unique matching Sony M01.XML')
            root = ET.parse(files[0]).getroot()
            duration = root.find('{*}Duration')
            if duration is None or int(duration.get('value','0')) != stream.frames or not stream.frames:
                raise ValueError('Sony XML duration mismatch')
            values = []
            for key in ('CaptureColorPrimaries','CaptureGammaEquation'):
                matches = {e.get('value') for e in root.iter() if e.get('name') == key}
                if len(matches) != 1:
                    raise ValueError('Ambiguous Sony profile')
                values.append(matches.pop())
            evidence['sony'] = tuple(values)
    with av.open(str(path)) as c:
        f = next(c.decode(video=0), None)
        if f is None:
            raise ValueError('No decodable frame')
        tags = (f.color_primaries, f.color_trc, f.colorspace)
        if stream_tags != tags:
            raise ValueError('Conflicting stream and frame color tags')
        profile = classify(tags, stream_tags=stream_tags, **evidence)
        codec = c.streams.video[0].codec_context.name
        verify_encoding(profile, codec, f.format.name, f.color_range)
        return dict(path=str(path), profile=profile, codec=codec, evidence=evidence, tags=tags,
                    range=f.color_range, format=f.format.name)


def verified_file(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError('Unexpected transform asset: '+str(path))
    return str(path)


def scan_paths(paths):
    # Only local read-only metadata work runs in parallel. Resolve has one writer.
    unique = list(dict.fromkeys(paths))
    with ThreadPoolExecutor(max_workers=6) as pool:
        by_path = dict(zip(unique, pool.map(detect, unique), strict=True))
    return [by_path[path] for path in paths]


def script(inventory=None, name=None, *, manual=False):
    source = '\n'.join((ROOT/file).read_text() for file in ('resolve_grade.py','resolve_cst.py'))
    if inventory is None:
        return source+'\nresult=source_inventory(project)'
    routes = scan_paths([c['path'] for c in inventory['clips']])
    if any(r['profile'].startswith('pocket-') for r in routes):
        raise ValueError('Verify Pocket input mapping separately. No live template available.')
    if any(r['profile'] == 'iphone-hlg' for r in routes):
        raise ValueError('Verify Rec.2100 HLG input and HDR output mapping before live grading')
    assets = {}

    def asset(path, digest):
        if path not in assets:
            assets[path] = verified_file(path, digest)
        return assets[path]

    templates = []
    lut = 'DJI/DJI OSMO Osmo Nano D-Log M to Rec.709 V1.cube'
    for clip, route in zip(inventory['clips'], routes):
        if clip['path'] != route['path']:
            raise ValueError('Mismatched media')
        if route['profile'] == 'sony-slog3-cine':
            templates.append(asset(PACK/'kodak.drx',
                '3e1fc7c71d48922cf2123248319cb54f1dcd633f49fb98e9fcee8ace96e0521d'))
        elif route['profile'] in ('nano-dlog-m','iphone-sdr'):
            templates.append(asset(PACK/'sdr.drx',
                '2b5d04a37fb46e5e8de44a1404e23bb9f0190a87f2ec3cb5b589046a0aa35989'))
            if route['profile'] == 'nano-dlog-m':
                asset(Path('/Library/Application Support/Blackmagic Design/DaVinci Resolve/LUT')/lut,
                    'b18162854ab47702068410c33afa98a8cb6eef159fc5a04ce0e65fad0fd8947e')
        else:
            raise ValueError('No verified transform')
    if len(routes) == 1:
        return source+f'\nresult=normalize(project,{inventory!r},{routes!r},{templates!r},{lut!r},{name!r})'
    groups = group_plan(routes)
    preset = PACK/'camera-groups.drt'
    if not manual and preset.is_file() and inventory.get('preset_safe') is True:
        seed = verified_file(preset, '0474334f3e176860507f71dae27aa94adc613c872f1ce99722ff6aa9045c464f')
        return source+f'\nresult=stage_groups(project,{inventory!r},{routes!r},{templates!r},{lut!r},{name!r},{groups!r},{seed!r})'
    return source+f'\nresult=stage_groups(project,{inventory!r},{routes!r},{templates!r},{lut!r},{name!r},{groups!r})'


def proofs(stages, paths, marks, *, batch=False):
    with ExitStack() as stack:
        # Read ahead per file when alternating between multiple renders on one drive.
        files = [stack.enter_context(open(path, "rb", buffering=4 << 20)) for path in paths]
        containers = [stack.enter_context(av.open(file)) for file in files]
        streams = [c.streams.video[0] for c in containers]
        if not streams[0].average_rate or any(
                s.average_rate != streams[0].average_rate or
                s.codec_context.colorspace != 1 or s.codec_context.color_range != 1
                for s in streams):
            raise ValueError('Require matched video-range Rec.709 renders')
        for stream in streams:
            stream.codec_context.thread_count = 2
        reports = compare_chain([decode(c) for c in containers], marks, stages, batch=batch)
        for report in reports:
            report['issues'].extend(report.get('tonal_holds', []))
            report['issues'].sort(key=lambda row: row[0])
        return reports


def proof(stage, base, grade, marks, *, batch=False):
    return proofs([stage], [base,grade], marks, batch=batch)[0]


def starts(marks):
    frame = 0
    for shot in marks:
        yield frame
        frame += shot['frames']


def add_review(report, marks):
    for item, mark in zip(report['shots'], marks, strict=True):
        if mark.get('scene'):
            item['scene'] = mark['scene']
    report['scenes'] = scenes(report['shots'])
    if report['shots'] and 'exposure' in report['shots'][0]:
        for group in report['scenes']:
            group['anchor'] = next((s['exposure']['anchor'] for s in report['shots']
                                    if group['scene'] and s.get('scene') == group['scene']), None)
    elif report.get('stage') == 'look':
        for group in report['scenes']:
            group['anchor'] = next((s['anchor'] for s in report['shots']
                                    if group['scene'] and s.get('scene') == group['scene']), None)
    rejected = {s['rejected_anchor'] for s in report['shots'] if 'rejected_anchor' in s}
    for group in report['scenes']:
        if group['anchor'] in rejected:
            group['anchor'] = None
    report['review'] = [dict(id=shot['id'], start=start, end=start+shot['frames']-1,
        issues=[issue for issue in report['issues'] if start <= issue[0] < start+shot['frames']])
        for start,shot in zip(starts(marks),marks)]
    for row, mark in zip(report['review'], marks, strict=True):
        if balance_hold(mark, row['issues']):
            row['balance_action'] = 'hold global WB; check lighting anchor and local exposure'


def digest(path):
    with open(path, 'rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def scope_version():
    files = ('pipeline.py', 'face_rescue.py', 'camera_match.py', 'exposure_match.py', 'tonal.py', 'window_check.py', 'color_groups.py')
    return [sys.version, np.__version__, av.__version__, str(sorted(av.library_versions.items())),
            *(digest(ROOT/file) for file in files)]


def review_sequence(stages, paths, marks_path, output, reuse=None):
    """Recompute consecutive changed comparisons. Never reuse by filename or mtime."""
    if output.exists() or len(paths) != len(stages)+1 or not stages:
        raise ValueError('Expected stage renders and a new output directory')
    files = [Path(p) for p in paths] + [marks_path]

    def stamps():
        return [(s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
                for s in map(Path.stat, files)]

    initial = stamps()
    marks = json.loads(marks_path.read_text())
    with ThreadPoolExecutor(max_workers=3) as pool:
        hashes = list(pool.map(digest, files))
    manifest = dict(version=scope_version(), marks=hashes[-1], stages={})
    reports = [None]*len(stages)
    if reuse:
        prior = json.loads((reuse/'manifest.json').read_text())
        if prior.get('version') == manifest['version'] and prior.get('marks') == manifest['marks']:
            for i,stage in enumerate(stages):
                record = prior.get('stages',{}).get(stage,{})
                path = reuse/(stage+'.json')
                if record.get('inputs') != hashes[i:i+2] or not path.is_file():
                    continue
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() == record.get('report'):
                    reports[i] = json.loads(data)
    i = 0
    while i < len(stages):
        if reports[i] is not None:
            i += 1
            continue
        end = i+1
        while end < len(stages) and reports[end] is None:
            end += 1
        fresh = proofs(stages[i:end], paths[i:end+1], marks, batch=True)
        for report in fresh:
            add_review(report, marks)
        reports[i:end] = fresh
        i = end
    if initial != stamps():
        raise ValueError('Render or marks changed during review. Retry after export finishes.')
    output.mkdir()
    for i,report in enumerate(reports):
        stage = report['stage']
        if stage == 'look':
            report.update(reference_sha256=hashes[i], render_sha256=hashes[i+1])
        data = (json.dumps(report)+'\n').encode()
        (output/(stage+'.json')).write_bytes(data)
        manifest['stages'][stage] = dict(inputs=hashes[i:i+2], report=hashlib.sha256(data).hexdigest())
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2))
    return reports


def hlg_preview(source, output, ffmpeg):
    """Inspect HLG as a limited SDR preview. This is not a live input transform."""
    import subprocess

    if detect(source)['profile'] != 'iphone-hlg':
        raise ValueError('Use a verified original iPhone HLG recording')
    if output.exists() or output.suffix.lower() != '.mov':
        raise ValueError('Provide a new MOV preview path')
    vf = ('scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2,'
          'zscale=t=linear:npl=450,format=gbrpf32le,zscale=p=709,'
          'tonemap=mobius:desat=1:peak=3,zscale=t=709:m=709:r=tv,format=yuv420p')
    subprocess.run([ffmpeg, '-v','error','-nostdin','-n','-i',str(source.resolve()),
                    '-map','0:v:0','-map','0:a:0?', '-map_metadata','-1',
                    '-vf',vf,'-c:v','libx264','-crf','14','-c:a','pcm_s16le',
                    '-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0',
                    '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',
                    '-movflags','+write_colr',str(output.resolve())], check=True)
    with av.open(str(output)) as c:
        frame = next(c.decode(video=0))
        if (frame.color_primaries,frame.color_trc,frame.colorspace,frame.color_range) != (1,1,1,1):
            raise ValueError('Invalid SDR preview metadata')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest='cmd')
    commands.add_parser('detect').add_argument('paths', nargs='+')
    preview = commands.add_parser('hlg-preview')
    preview.add_argument('source', type=Path)
    preview.add_argument('output', type=Path)
    preview.add_argument('--ffmpeg', default='ffmpeg')
    commands.add_parser('inspect')
    for command in ('activate', 'snapshot'):
        commands.add_parser(command).add_argument('plan', type=Path)
    finish = commands.add_parser('finish')
    finish.add_argument('plan', type=Path)
    finish.add_argument('snapshot', type=Path)
    finish.add_argument('lut', type=Path)
    trim = commands.add_parser('trim')
    trim.add_argument('plan', type=Path)
    trim.add_argument('snapshot', type=Path)
    trim.add_argument('node', type=int)
    trim.add_argument('values', type=Path)
    apply = commands.add_parser('prepare')
    apply.add_argument('--manual', action='store_true')
    apply.add_argument('inventory', type=Path)
    apply.add_argument('name')
    sequence = commands.add_parser('sequence', help='Verify adjacent saved stages together')
    sequence.add_argument('--reuse', type=Path, help='Prior trusted sequence report directory')
    sequence.add_argument('marks', type=Path)
    sequence.add_argument('output', type=Path)
    sequence.add_argument('source', type=Path)
    for stage in STAGES:
        sequence.add_argument('--'+stage, type=Path)
    check = commands.add_parser('check')
    check.add_argument('--batch', action='store_true')
    check.add_argument('stage', choices=STAGES)
    check.add_argument('base')
    check.add_argument('grade')
    check.add_argument('marks', type=Path)
    args = parser.parse_args()
    if args.cmd == 'sequence':
        stages = [s for s in STAGES if getattr(args,s)]
        if not stages or args.output.exists():
            parser.error('Provide stage renders and a fresh report directory')
        paths = [args.source]+[getattr(args,s) for s in stages]
        reports = review_sequence(stages, paths, args.marks, args.output, args.reuse)
        for report in reports:
            print(report['stage'], len(report['issues']), 'flags')
        raise SystemExit(int(any(report['issues'] for report in reports)))
    if args.cmd == 'check':
        marks = json.loads(args.marks.read_text())
        report = proof(args.stage, args.base, args.grade, marks, batch=args.batch)
        if args.batch:
            add_review(report, marks)
            if args.stage == 'look':
                report['reference_sha256'] = digest(args.base)
                report['render_sha256'] = digest(args.grade)
        print(json.dumps(report))
        raise SystemExit(int(bool(report['issues'])))
    if args.cmd == 'hlg-preview':
        hlg_preview(args.source, args.output, args.ffmpeg)
        raise SystemExit(0)
    if args.cmd == 'detect':
        print(json.dumps(scan_paths(args.paths), indent=2))
    elif args.cmd in ('activate', 'snapshot'):
        method = 'activate_groups' if args.cmd == 'activate' else 'shared_state'
        print((ROOT/'resolve_cst.py').read_text())
        print(f'result={method}(project,{json.loads(args.plan.read_text())!r})')
    elif args.cmd == 'finish':
        root = Path('/Library/Application Support/Blackmagic Design/DaVinci Resolve/LUT')
        lut = args.lut.resolve(strict=True).relative_to(root.resolve()).as_posix()
        verified_file(args.lut, 'ab5e350da62f73a6ac1f1c8aa66ec23b76a407b943a37ee34e66951e7e23aa61')
        plan, state = (json.loads(p.read_text()) for p in (args.plan,args.snapshot))
        print((ROOT/'resolve_cst.py').read_text())
        print(f'result=finish_groups(project,{plan!r},{state!r},{lut!r})')
    elif args.cmd == 'trim':
        print((ROOT/'resolve_grade.py').read_text())
        print((ROOT/'resolve_cst.py').read_text())
        plan, state, values = (json.loads(p.read_text()) for p in (args.plan,args.snapshot,args.values))
        print(f'result=grouped_trim(project,{plan!r},{state!r},{args.node!r},{values!r})')
    elif args.cmd == 'inspect':
        print(script())
    else:
        print(script(json.loads(args.inventory.read_text()), args.name, manual=args.manual))

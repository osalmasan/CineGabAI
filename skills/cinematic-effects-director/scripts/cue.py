"""Read-only planning for normal CFR footage. All ranges are zero-based [in,out)."""
import argparse
from fractions import Fraction
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    slow = sub.add_parser('slow', help='One source frame per record frame. Supply exact rational rates.')
    for k in ('interpreted_fps', 'timeline_fps'):
        slow.add_argument(k, type=Fraction)
    for k in ('source_in', 'source_out', 'source_peak', 'record_peak'):
        slow.add_argument(k, type=int)
    join = sub.add_parser('join', help='Even centered overlap on two normal-speed, same-rate shots')
    for k in ('duration', 'outgoing_tail', 'incoming_head'):
        join.add_argument(k, type=int)
    style = sub.add_parser('style')
    style.add_argument('key')
    a = parser.parse_args()
    if a.command == 'style':
        presets = json.loads((Path(__file__).resolve().parents[1]/'styles/cinematic-presets.json').read_text())
        if a.key not in presets:
            parser.error('choose ' + ', '.join(presets))
        return presets[a.key]
    if a.command == 'join':
        if a.duration <= 0 or a.duration % 2 or min(a.outgoing_tail, a.incoming_head) < 0:
            parser.error('need even positive duration and nonnegative handles')
        half = a.duration // 2
        missing = [max(0, half-x) for x in (a.outgoing_tail, a.incoming_head)]
        return dict(fits=not any(missing), required_each=half,
                    missing_tail=missing[0], missing_head=missing[1])
    if not 0 < a.timeline_fps <= a.interpreted_fps:
        parser.error('expected positive rates and no upsampling')
    if not 0 <= a.source_in <= a.source_peak < a.source_out:
        parser.error('peak outside source range')
    start = a.record_peak - (a.source_peak - a.source_in)
    if start < 0:
        parser.error('not enough record space before peak')
    return dict(record=[start, start+a.source_out-a.source_in], peak=a.record_peak,
                speed_percent=str(100*a.timeline_fps/a.interpreted_fps),
                check='Verify source bounds, interpretation, sync and unique frames in playback.')


if __name__ == '__main__':
    print(json.dumps(main(), ensure_ascii=False, separators=(',', ':')))

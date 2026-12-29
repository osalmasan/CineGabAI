"""Local SDR recipe lookup, shader generation and paired neutral sample assistance."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

HERE=Path(__file__).resolve().parent
presets=json.loads((HERE/'palettes.json').read_text())
PARAMS='contrast toe shoulder sat warm cool water green sky'.split()


def shader(key):
    text=(HERE/'grade.template').read_text()
    values=presets[key]['values']
    if len(values)!=len(PARAMS):
        raise ValueError('Invalid palette')
    for field,value in zip(PARAMS,values):
        text=text.replace('@'+field,f'({value:.6f}f)')
    return text


def match(reference, sample, space):
    """Conservative channel ratios for corresponding neutral regions under like illumination."""
    def hold(why):
        return dict(status='hold',reason=why)
    if space!='rec709-g24':
        return hold('Normalize both sources and verify matching display pipelines')
    if not isinstance(reference,list) or not isinstance(sample,list) or len(reference)!=len(sample) or len(sample)<3:
        return hold('Need three or more paired neutral RGB patches')
    for group in (reference,sample):
        for row in group:
            if not isinstance(row,list) or len(row)!=3 or any(
                    type(x) not in (int,float) or not math.isfinite(x) or not .05<x<.92 for x in row):
                return hold('Avoid clipped, dark or invalid patches')
            if max(row)-min(row)>.12:
                return hold('Use only known near-neutral patches')
        if max(map(median,group))-min(map(median,group))<.2:
            return hold('Use multiple tonal levels')
    ratios=[[a/b for a,b in zip(left,right)] for left,right in zip(reference,sample)]
    gains=list(map(median,zip(*ratios)))
    if any(abs(v-1)>.15 for v in gains) or any(abs(v-g)>.035 for row in ratios for v,g in zip(row,gains)):
        return hold('Inconsistent lighting, levels or transform. Inspect manually')
    return dict(status='preview',gains=[round(v,6) for v in gains],
                check='Code-value multipliers for a temporary preview only. Recheck scopes and people.')


def match_shader(gains):
    """Soft shoulder for boosted SDR channels, continuous at the knee."""
    rgb=', '.join(f'matchChannel(p_{channel}, {gain:.6f}f)' for channel,gain in zip('RGB',gains))
    return """__DEVICE__ float matchChannel(float x, float gain)
{
    float y=x*gain;
    if (gain <= 1.0f || y <= 0.98f) return y;
    float excess=y-0.98f;
    return 0.98f+0.02f*excess/(0.02f+excess);
}
__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B)
{
    return make_float3(""" + rgb + """);
}
"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(required=True,dest='mode')
    modes.add_parser('list')
    modes.add_parser('show').add_argument('key',choices=presets)
    build=modes.add_parser('build')
    build.add_argument('key',choices=[*presets,'all'])
    build.add_argument('new_folder',type=Path)
    correction=modes.add_parser('match')
    correction.add_argument('pairs',type=Path)
    correction.add_argument('--preview',type=Path)
    args=parser.parse_args()
    if args.mode=='list':
        return {key:value['name'] for key,value in presets.items()}
    if args.mode=='show':
        recipe=presets[args.key]
        return dict(recipe,values=dict(zip(PARAMS,recipe['values'])))
    if args.mode=='match':
        data=json.loads(args.pairs.read_text())
        result=match(data['reference'],data['sample'],data.get('space'))
        if args.preview and result['status']=='preview':
            if args.preview.suffix!='.dctl' or args.preview.exists():
                parser.error('choose an unused .dctl preview path')
            with args.preview.open('x') as file:
                file.write(match_shader(result['gains']))
        return result
    keys=list(presets) if args.key=='all' else [args.key]
    sources={key:shader(key) for key in keys}
    args.new_folder.mkdir()
    for key in keys:
        with (args.new_folder/(key+'.dctl')).open('x') as file:
            file.write(sources[key])
    return dict(folder=str(args.new_folder),built=keys)


if __name__=='__main__':
    print(json.dumps(main(),separators=(',',':')))

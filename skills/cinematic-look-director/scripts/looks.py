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
    import learned_library as library
    # Keep the original internal shader IDs stable for existing Python callers.
    builtin = {('tropical-paradise' if k == 'tropical' else k): k for k in presets}
    learned = library.discover(library.LIBRARY, builtin)
    def public_key(value):
        key = value.lower().replace(' ', '-')
        return 'tropical' if key == 'tropical-v3' else key
    modes.add_parser('list')
    modes.add_parser('suggest').add_argument('brief')
    modes.add_parser('show').add_argument('key',type=public_key,choices=[*builtin, *learned])
    build=modes.add_parser('build')
    build.add_argument('key',type=public_key,choices=[*builtin,*learned,'all'])
    build.add_argument('new_folder',type=Path)
    build.add_argument('--scene', help='Required for a learned export')
    preview=modes.add_parser('preview',help='Offline comparison of one balanced shot')
    preview.add_argument('key',type=public_key,choices=learned)
    preview.add_argument('source',type=Path)
    preview.add_argument('new_folder',type=Path)
    preview.add_argument('--scene',required=True)
    preview.add_argument('--rec709',action='store_true',required=True,
                         help='Confirm bounded SDR Rec.709 gamma 2.4 input')
    preview.add_argument('--input-stage',choices=('balanced','v2-skin'),default='balanced')
    preview.add_argument('--mix',type=float,default=1.)
    preview.add_argument('--matte',type=Path,help='Optional aligned grayscale subject weights')
    import tropical_depth
    depth=modes.add_parser('depth',help='Prepare a Tropical finish for Fusion offline')
    depth.add_argument('key',choices=['tropical'])
    depth.add_argument('new_folder',type=Path)
    depth.add_argument('--scene',choices=tropical_depth.SCENES,required=True)
    depth.add_argument('--rec709',action='store_true',required=True,
                       help='Confirm a warm Rec.709 gamma 2.4 base before density trims')
    depth.add_argument('--vision',type=Path,help='One local CFR shot for Apple Vision')
    for command in (build, preview):
        command.add_argument('--previous', action='store_true', help='Use the previous Tropical recipe')
    preview.add_argument('--no-isolation',action='store_true',help='Skip automatic person isolation')
    correction=modes.add_parser('match')
    correction.add_argument('pairs',type=Path)
    correction.add_argument('--preview',type=Path)
    args=parser.parse_args()
    if args.mode=='depth':
        try:
            return tropical_depth.build(args.new_folder,args.scene,args.vision)
        except (ImportError,ValueError,OSError,RuntimeError) as error:
            parser.error(str(error))
    if args.mode=='preview' and args.matte and args.no_isolation:
        parser.error('Choose either an external matte or no isolation')
    if args.mode=='build' and args.previous and args.key!='tropical':
        parser.error('--previous applies to Tropical only')
    if args.mode=='list':
        return {k:presets[v]['name'] for k,v in builtin.items()} | {
            k:v['name'] for k,v in learned.items()}
    if args.mode=='suggest':
        return library.suggest(args.brief, learned)
    if args.mode=='show':
        if args.key in learned:
            info = library.load(args.key, learned)
            return {k:v for k,v in info.items() if k not in ('engine','aliases')}
        recipe=presets[builtin[args.key]]
        return dict(recipe,values=dict(zip(PARAMS,recipe['values'])))
    if args.mode in ('preview','build') and args.key in learned:
        try:
            import learned_preview
            return learned_preview.run(args,library.load(args.key,learned))
        except ImportError as error:
            parser.error(f'{error}. Prepare offline media tools per docs/setup.md')
        except (ValueError, OSError, KeyError, EOFError) as error:
            parser.error(str(error))
    if args.mode=='build' and args.scene:
        parser.error('--scene only applies to a learned style')
    if args.mode=='match':
        data=json.loads(args.pairs.read_text())
        result=match(data['reference'],data['sample'],data.get('space'))
        if args.preview and result['status']=='preview':
            if args.preview.suffix!='.dctl' or args.preview.exists():
                parser.error('choose an unused .dctl preview path')
            with args.preview.open('x') as file:
                file.write(match_shader(result['gains']))
        return result
    keys=list(builtin) if args.key=='all' else [args.key]
    sources={key:shader(builtin[key]) for key in keys}
    args.new_folder.mkdir()
    for key in keys:
        with (args.new_folder/(key+'.dctl')).open('x') as file:
            file.write(sources[key])
    return dict(folder=str(args.new_folder),built=keys)


if __name__=='__main__':
    print(json.dumps(main(),separators=(',',':')))

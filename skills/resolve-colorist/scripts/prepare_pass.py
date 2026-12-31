"""Print a self-contained Resolve MCP script. No arguments means inspection only."""
import argparse
import json
from pathlib import Path

from resolve_grade import correction


def prepare(inventory=None, edits=None):
    source=Path(__file__).with_name('resolve_grade.py').read_text()
    if inventory is None and edits is None:
        return source+'\nresult=inspect_grade(project)\n'
    targets=[]
    for clip,edit in zip(inventory['clips'],edits,strict=True):
        if edit=={'item':clip['item'],'protect':True}:
            targets.append(None)
            continue
        i=edit['node']
        if (edit['item']!=clip['item'] or type(i)!=int or not 1<=i<=len(clip['nodes'])
                or edit['label']!=clip['nodes'][i-1]['label']):
            raise ValueError('Target mismatch')
        gain=edit['gain']
        correction(i,gain)
        targets.append((i,edit['label'],gain))
    return source+f'\nresult=apply_pass(project,{inventory!r},{targets!r})\n'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files',type=Path,nargs='*',help='Inventory and approved edits JSON')
    args=parser.parse_args()
    if len(args.files) not in (0,2):
        parser.error('Supply both inventory and edits or neither')
    print(prepare(*(json.loads(p.read_text()) for p in args.files)))

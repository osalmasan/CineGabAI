"""Replay journal phases and compare skills text loaded per turn, offline."""
from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root/'skills/cinematic-travel-director/scripts')]
from travel_agent import PHASES
from travel import tokens


def compare(journal):
    sizes = {p.parent.name: tokens(p.read_text()) for p in (root/'skills').glob('*/SKILL.md')}
    phases = [row['phase'] for row in journal['log']]
    selected = [name for phase in phases for name in PHASES[phase][0].split()]
    return dict(turns=len(phases), unique=len(set(selected)), once=sum(sizes.values()),
                routed=sum(sizes[name] for name in selected),
                repeated=len(phases)*sum(sizes.values()))


if __name__ == '__main__':
    print(json.dumps(compare(json.loads(Path(sys.argv[1]).read_text()))))

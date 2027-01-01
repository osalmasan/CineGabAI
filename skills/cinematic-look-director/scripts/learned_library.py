"""Read only small manifests at discovery. Style packages never select executable code."""
import json
from pathlib import Path
import re

LIBRARY = Path(__file__).resolve().parents[1]/'learned'
BUILTIN_CUES = {
    'tropical-paradise': 'beach turquoise paradise shore islands',
    'teal-orange': 'teal orange contrast',
    'golden': 'sunset golden summer honey',
    'luxury': 'hotel luxury editorial architecture',
    'film': 'nostalgia film vintage',
    'moody': 'moody dramatic mountain forest',
    'mediterranean': 'coast cobalt mediterranean',
    'pastel': 'dreamy pastel spring blossoms',
    'night': 'neon urban night city',
}


def discover(root, reserved):
    result = {}
    for path in sorted(root.glob('*/manifest.json')):
        key = path.parent.name
        if (key in reserved or key == "all" or not re.fullmatch('[a-z][a-z0-9-]{0,47}', key)
                or path.parent.is_symlink() or path.is_symlink()):
            raise ValueError(f'Invalid or reserved look key: {key}')
        meta = json.loads(path.read_text())
        if (meta['version'] != 1 or not isinstance(meta['name'], str)
                or not isinstance(meta.get('aliases', []), list)
                or not all(isinstance(a, str) and a.strip() for a in meta.get('aliases', []))
                or not isinstance(meta['cues'], list) or not all(isinstance(c, str) for c in meta['cues'])):
            raise ValueError(f'Invalid manifest: {key}')
        result[key] = meta
    return result


def suggest(brief, learned):
    normalized = ' ' + ' '.join(re.findall('[a-z0-9]+', brief.lower())) + ' '
    if re.search(r'\bbuilt ?ins?(?: looks?| styles?| grades?)? only\b', normalized):
        learned = {}
    excluded = set()
    named = []
    if ' tropical paradise ' in normalized:
        if re.search(r' (?:skip|exclude|avoid|without|no) tropical paradise ', normalized):
            excluded.add('tropical-paradise')
        else:
            named.append('tropical-paradise')
        normalized = normalized.replace(' tropical paradise ', ' paradise ')
    words = set(normalized.split())
    tags = {k: v.split() for k, v in BUILTIN_CUES.items()}
    tags.update({k: v['cues'] for k, v in learned.items()})
    hits = {k: sorted(words.intersection(v)) for k, v in tags.items()}
    for key, meta in learned.items():
        for alias in [key, *meta.get('aliases', [])]:
            phrase = ' '.join(re.findall('[a-z0-9]+', alias.lower()))
            if phrase and f' {phrase} ' in normalized:
                if re.search(r' (?:skip|exclude|avoid|without|no) ' + phrase + ' ', normalized):
                    excluded.add(key)
                    break
                if key not in hits[key]:
                    hits[key].append(key)
                named.append(key)
                break
    ranked = named + sorted((k for k in hits if hits[k] and k not in excluded), key=lambda k: -len(hits[k]))
    options = list(dict.fromkeys([*ranked, 'film', 'pastel']))[:2] + ['natural']
    return dict(options=options, matches={k: hits.get(k, []) for k in options},
                automatic_application=False)


def load(key, catalog):
    meta = catalog[key]
    folder = LIBRARY/key
    if meta['engine'] != 'tropical-v3':
        raise ValueError('Unsupported learned look engine')
    recipe = json.loads((folder/'recipe.json').read_text())
    if recipe['space'] != 'rec709-g24' or recipe['base'] != 'tropical-v2':
        raise ValueError('Unsupported input transform')
    return dict(**meta, key=key, default=False, recipe=recipe,
                study=json.loads((folder/'profile.json').read_text()),
                instructions=str((folder/'style.md').relative_to(LIBRARY.parent)))

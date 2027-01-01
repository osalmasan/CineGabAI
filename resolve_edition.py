"""Desktop Resolve host evidence and project policy. No live access on import."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from pathlib import Path
import os
import plistlib
import re
import tempfile

MODES = ('auto', 'free', 'studio', 'portable')
PRODUCTS = {'DaVinci Resolve': 'free', 'DaVinci Resolve Studio': 'studio'}
# Resolve 21 desktop. A registered tool can still require a Studio license.
REGISTRY = {
    'magic_mask': 'MagicMask', 'point': 'Tracker', 'polygon': 'PolylineMask',
    'surface': 'SurfaceTracker', 'camera3d': 'Dimension.CameraTracker',
    'planar': 'Dimension.PlanarTracker', 'scramble': 'TextScramble',
    'speed_ramp': 'TimeStretcher', 'text': 'TextPlus', 'zoom_push': 'Transform',
    'transform_blur': 'Transform', 'hyper_slide': 'ofx.com.blackmagicdesign.resolvefx.Transform',
}
STUDIO = {
    'magic_mask': 'polygon', 'intellitrack': 'point', 'surface': 'planar',
    'camera3d': 'planar', 'speed_warp': 'speed_ramp', 'temporal_nr': 'manual',
    'resolvefx_motion_blur': 'transform_blur',
}
FALLBACK = dict(STUDIO, planar='point', point='polygon', scramble='text', hyper_slide='zoom_push')
FEATURES = sorted(set(REGISTRY) | set(STUDIO) | {'window'})
_active = ContextVar('resolve_edition', default=None)


@dataclass(frozen=True)
class Edition:
    mode: str = 'auto'
    host: str = 'unknown'
    version: str = ''
    source: str = 'unknown'
    missing: tuple = ()
    app_store: bool = False

    def __post_init__(self):
        if self.mode not in MODES or self.host not in ('free', 'studio', 'unknown'):
            raise ValueError('Invalid Resolve mode or host edition')

    @property
    def studio(self):
        return self.host == 'studio' and self.mode in ('auto','studio')

    def choose(self, feature):
        if feature not in FEATURES:
            raise ValueError(f'Unknown Resolve feature {feature}')
        while feature != 'manual':
            restricted = (feature in STUDIO and not self.studio
                          or feature == 'camera3d' and self.app_store)
            if not restricted and feature not in self.missing:
                return feature
            feature = FALLBACK.get(feature, 'manual')
        return feature

    def packet(self):
        return dict(mode=self.mode, host=self.host, version=self.version, source=self.source,
                    target='studio' if self.studio else 'free',
                    automation=('manual / offline' if self.host != 'studio' or self.app_store
                                else 'connected' if self.source == 'live' else 'verify bridge'),
                    missing=list(self.missing),
                    fallbacks={k:self.choose(k) for k in FEATURES if self.choose(k) != k})

    @contextmanager
    def active(self):
        token = _active.set(self)
        try:
            yield self
        finally:
            _active.reset(token)

    def inspect_comp(self, text):
        """Flag known dependencies in a Fusion text export, never execute it."""
        found = {k for k, node in REGISTRY.items()
                 if re.search(r'=\s*' + re.escape(node) + r'\s*\{', text)}
        if re.search(r'\bIsAI\s*=\s*true\b', text):
            found.add('intellitrack')
        return {k:self.choose(k) for k in sorted(found) if self.choose(k) != k}

    def inspect_timeline(self, timeline):
        """Inspect active Color nodes and Fusion text exports, including hidden AI tracker flags."""
        blocked = {}
        labels = {'AI Magic Mask':'magic_mask', 'Magic Mask':'magic_mask',
                  'Surface Tracker':'surface', 'Temporal NR':'temporal_nr',
                  'Motion Blur':'resolvefx_motion_blur', 'IntelliTrack':'intellitrack'}
        with tempfile.TemporaryDirectory(prefix='cinegabai-audit-') as folder:
            for track in range(1, timeline.GetTrackCount('video')+1):
                for index, item in enumerate(timeline.GetItemListInTrack('video',track) or []):
                    graph = item.GetNodeGraph()
                    if graph:
                        for node in range(1, graph.GetNumNodes()+1):
                            for name in graph.GetToolsInNode(node) or []:
                                feature = labels.get(name.removeprefix('OFX: '))
                                if feature and self.choose(feature) != feature:
                                    blocked[feature] = self.choose(feature)
                    for number in range(1, item.GetFusionCompCount()+1):
                        path = Path(folder)/f'{track}-{index}-{number}.comp'
                        if not item.ExportFusionComp(str(path), number) or not path.is_file():
                            raise RuntimeError('Cannot inspect Fusion composition')
                        blocked.update(self.inspect_comp(path.read_text(encoding='utf8')))
        return blocked


def installed(folders=None):
    """Read macOS bundle metadata. Multiple editions cannot identify the active host."""
    if folders is None:
        folders = [Path('/Applications'), Path('/Applications/DaVinci Resolve'),
                   Path.home()/'Applications']
    hosts = []
    for folder in folders:
        for title in PRODUCTS:
            contents = folder/(title+'.app')/'Contents'
            try:
                info = plistlib.loads((contents/'Info.plist').read_bytes())
            except (OSError, ValueError, plistlib.InvalidFileException):
                continue
            product = info.get('CFBundleDisplayName') or info.get('CFBundleName')
            if product in PRODUCTS:
                hosts.append(Edition(host=PRODUCTS[product], source='bundle',
                                     version=info.get('CFBundleShortVersionString',''),
                                     app_store=(contents/'_MASReceipt/receipt').is_file()))
    return hosts[0] if len(hosts) == 1 else Edition()


def probe(resolve):
    """Read product and Fusion registrations without touching a project."""
    fusion = resolve.Fusion()
    registered = {}
    for key, node in REGISTRY.items():
        try:
            registered[key] = bool(fusion and fusion.FindReg(node))
        except (AttributeError, TypeError, RuntimeError):
            registered[key] = False
    return dict(product=resolve.GetProductName(), version=resolve.GetVersionString(),
                registered=registered)


def from_probe(mode, data):
    registered = data['registered']
    missing = [k for k in REGISTRY if registered.get(k) is not True]
    if 'point' in missing:
        missing.append('intellitrack')
    return Edition(mode, PRODUCTS.get(data['product'],'unknown'), data['version'], 'live',
                   tuple(missing))


def detect(mode=None, resolve=None):
    if mode is None:
        mode = os.getenv('CINEGABAI_EDITION', 'auto').lower()
    if resolve is None:
        return replace(installed(), mode=mode)
    return from_probe(mode, probe(resolve))


def current():
    return _active.get() or detect()

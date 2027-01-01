"""Local setup and plan-only onboarding. No model calls."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

import setup_profiles as setup
import resolve_edition as editions
from travel_agent import PHASES, ROOT, Run

VERSION = '1.6.0'
SERVER = 'davinci_resolve'
SKILLS = ROOT/'skills'
SCRIPTS = SKILLS/'cinematic-travel-director/scripts'
CLIENTS = ('codex', 'claude', 'claude-code', 'cursor', 'vscode', 'manual', 'local')
LABELS = ('Codex', 'Claude Desktop', 'Claude Code', 'Cursor', 'VS Code', 'Other AI / manual', 'Local only')
LOOKS = {
    'Closer': 'Open on the laugh. Stay on hands and faces before showing where we are.',
    'Heat': 'Cut from the slap of a rope to the rush of spray. Save the wide shot for the beat.',
    'Afterlight': 'Start on the empty pier. Let the laugh arrive before the people do.',
}
SAMPLE = """Fictional shot notes, no footage required
A  00:00–00:05  A rope hits the deck. A passenger laughs off camera.
B  00:05–00:11  Two friends lean over the bow as spray hits the lens.
C  00:11–00:19  The last boat leaves a wide, empty pier at dusk."""


def ask(question, default=''):
    return input(question + (f' [{default}]' if default else '') + ' ').strip() or default


def yes(question):
    return ask(question + ' [y/N]').lower() in ('yes', 'y')


def select(labels, default):
    for i, label in enumerate(labels, 1):
        print(f'  {i}  {label}')
    while True:
        choice = ask('Choose', str(default))
        if choice in map(str, range(1, len(labels)+1)):
            return int(choice)-1
        print('Enter one of the numbers above.')


def skill_paths():
    names = {name for roles, _ in PHASES.values() for name in roles.split()}
    names.update(('cinematic-reference-scout','cinematic-typography-director','cinematic-hyperframes'))
    if len(names) != 21 or 'cinematic-fusion-director' not in PHASES['edit'][0].split():
        raise ValueError('Expected 21 skills including Fusion in the edit phase')
    for name in sorted(names):
        path = SKILLS/name
        if not (path/'SKILL.md').read_text().startswith(f'---\nname: {name}\ndescription: Use when '):
            raise ValueError(f'Check {path}/SKILL.md')
        yield path


def missing_links(skills):
    missing = []
    for path in skills:
        candidates = [Path.home()/base/'skills'/path.name for base in ('.agents', '.codex')]
        existing = [p for p in candidates if p.is_symlink() or p.exists()]
        for p in existing:
            if not p.exists() or not p.samefile(path):
                raise ValueError(f'Conflicting skill at {p}. Inspect it before retrying. No links replaced.')
        if not existing:
            missing.append((candidates[0], path))
    return missing


def link_skills(skills):
    links = missing_links(skills)
    for dest, source in links:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(source, target_is_directory=True)
    print(f'{len(links)} links created. Restart Codex and open {ROOT}.')


def mcp_path():
    if os.getenv('CINEGABAI_MCP'):
        return Path(os.environ['CINEGABAI_MCP']).expanduser().absolute()
    for app in ('DaVinci Resolve Studio', 'DaVinci Resolve'):
        for folder in (Path('/Applications'), Path('/Applications/DaVinci Resolve')):
            path = folder/(app + '.app')/'Contents/Applications/ResolveMCP'
            if path.is_file():
                return path


def config_path(client):
    if client == 'codex':
        return Path(os.environ.get('CODEX_HOME', Path.home()/'.codex'))/'config.toml'
    if client == 'claude':
        return Path.home()/'Library/Application Support/Claude/claude_desktop_config.json'
    if client == 'cursor':
        return Path.home()/'.cursor/mcp.json'


def backup(path):
    if path.is_symlink():
        raise ValueError(f'Refusing to edit a symlink. Configure {path} manually.')
    if path.exists():
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name+'.', suffix='.bak', delete=False) as f:
            f.write(path.read_bytes())
            print('Private backup', f.name)


def read_settings(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError(f'Duplicate keys in {path}. Merge manually.')
        return obj
    data = json.loads(path.read_bytes(), object_pairs_hook=unique) if path.exists() else {}
    if not isinstance(data, dict) or not isinstance(data.get('mcpServers', {}), dict):
        raise ValueError(f'Expected a JSON object with mcpServers in {path}')
    return data


def merge_server(path, executable):
    data = read_settings(path)
    servers = data.setdefault('mcpServers', {})
    if SERVER in servers:
        if servers[SERVER] != dict(command=executable, args=[]):
            raise ValueError(f'Existing {SERVER} in {path}. Review manually. File unchanged.')
        return
    servers[SERVER] = dict(command=executable, args=[])
    path.parent.mkdir(parents=True, exist_ok=True)
    backup(path)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2)
        f.write('\n')
    os.replace(f.name, path)


def configure(client, executable):
    path = config_path(client)
    if client == 'codex':
        if not shutil.which('codex'):
            raise ValueError('Install Codex CLI or register the server in your client manually.')
        settings = tomllib.loads(path.read_text()) if path.exists() else {}
        servers = settings.get('mcp_servers', {})
        if not isinstance(servers,dict):
            raise ValueError('Review mcp_servers in your Codex config before proceeding.')
        if SERVER not in servers:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            backup(path)
            subprocess.run(['codex','mcp','add',SERVER,'--',executable], check=True, cwd=ROOT)
        record = json.loads(subprocess.check_output(['codex','mcp','get',SERVER,'--json'], cwd=ROOT))
        if not record['enabled'] or record['transport'].get('command') != executable or record['transport'].get('args'):
            raise ValueError('Inspect codex mcp get davinci_resolve. Existing entry differs or is disabled.')
    else:
        merge_server(path, executable)
    print('Registered. Restart your client and verify the project before editing.')


def live(executable, *, mode=None):
    from resolve_guard import live_access
    with live_access("Read Resolve status"):
        return _live(executable, mode=mode)


def _live(executable, *, mode=None):
    # Fixed local MCP requests only. No arbitrary scripts or project writes.
    with subprocess.Popen([executable], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as server:
        def call(i, method, **params):
            request = dict(jsonrpc='2.0', method=method, params=params)
            if i:
                request['id'] = i
            print(json.dumps(request), file=server.stdin, flush=True)
            if not i:
                return
            for line in server.stdout:
                if not line.startswith('{'):
                    continue
                reply = json.loads(line)
                if reply.get('id') == i:
                    if 'error' in reply:
                        raise ValueError('MCP rejected ' + method)
                    return reply['result']
            raise ValueError('ResolveMCP closed the connection.')
        try:
            import signal
            def timeout(*_):
                raise TimeoutError('ResolveMCP timed out. Open Resolve and retry.')
            signal.signal(signal.SIGALRM, timeout)
            signal.alarm(15)
            call(1,'initialize',protocolVersion='2025-03-26',capabilities={},
                 clientInfo=dict(name='CineGabAI',version=VERSION))
            call(None,'notifications/initialized')
            tools = call(2,'tools/list')['tools']
            if not {'get_resolve_status','run_script'} <= {t['name'] for t in tools}:
                raise ValueError('Missing Resolve status or scripting tool.')
            def invoke(i, name, **args):
                result = call(i,'tools/call',name=name,arguments=args)
                if result.get('isError'):
                    raise ValueError('Resolve refused the read. Open a project and timeline.')
                data = json.loads(result['content'][0]['text'])
                return data.get('result',data)
            status = invoke(3,'get_resolve_status')
            if not status.get('running'):
                raise ValueError('Start Resolve and open a timeline.')
            data = invoke(4,'run_script',script=(
                "fusion = resolve.Fusion()\nregistered = {}\n"
                f"for key, node in {editions.REGISTRY!r}.items():\n"
                "    try:\n        registered[key] = bool(fusion and fusion.FindReg(node))\n"
                "    except (AttributeError, TypeError, RuntimeError):\n        registered[key] = False\n"
                "result = dict(product=resolve.GetProductName(), "
                "version=resolve.GetVersionString(), registered=registered)"))
            caps = editions.from_probe(mode or editions.detect().mode, data)
            if mode is not None:
                return caps
            print('Live edition', caps.host, '· missing tools', list(caps.missing))
            info = invoke(5,'run_script',script=(
                "t = project.GetCurrentTimeline()\n"
                "result = dict(project=project.GetName(), timeline=t.GetName(), "
                "fps=t.GetSetting('timelineFrameRate'), playhead=t.GetCurrentTimecode())"))
            print(f"Live Resolve {status['version']} · {len(tools)} tools · {info['project']} / "
                  f"{info['timeline']} · {info['fps']} fps · {info['playhead']}")
        finally:
            signal.alarm(0)
            server.kill()


def analysis_cmd():
    deps = tomllib.loads('\n'.join(line[2:] for line in
        (SCRIPTS/'travel.py').read_text().split('# ///')[1].splitlines()[1:]))['dependencies']
    return ['uv','run','--python','3.12',*(arg for dep in deps for arg in ('--with',dep)),
            'python','-c',"import av,numpy,PIL,tiktoken"]


def prepare():
    if not shutil.which('uv'):
        raise ValueError('Install uv and rerun ./install.sh for optional media analysis.')
    subprocess.run(['uv','run','--python','3.12',SCRIPTS/'travel.py','setup'],cwd=ROOT,check=True)
    subprocess.run(analysis_cmd(), cwd=ROOT,check=True)


def doctor(client='local', check_live=False):
    skills = list(skill_paths())
    print(f'Python {sys.version.split()[0]} · {len(skills)}/21 skill files and routes verified')
    setup.diagnostics()
    caps = editions.detect()
    print('Resolve edition', caps.host, caps.version, '· target', caps.packet()['target'],
          '· automation', caps.packet()['automation'])
    for tool in ('git','uv','brew','node','npm','swiftc','ffmpeg','ffprobe','codex'):
        print(f'{tool:8} {shutil.which(tool) or "optional, see README prerequisites"}')
    if shutil.which('uv'):
        cmd = analysis_cmd()
        cmd.insert(2,'--offline')
        cmd[-1] += '; import travel; travel.encoding()'
        try:
            ok = subprocess.run(cmd,cwd=SCRIPTS,stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,timeout=15).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        print('Offline analysis ready' if ok else 'Optional analysis unavailable. Run ./install.sh and prepare media tools.')
    executable = mcp_path()
    available = executable and executable.is_file() and os.access(executable,os.X_OK)
    print('ResolveMCP',executable if available else 'unavailable. Plan offline or set CINEGABAI_MCP.')
    if check_live:
        if not available:
            raise ValueError('Cannot test live access without ResolveMCP.')
        live(executable)
    if client == 'codex':
        links = missing_links(skills)
        if links:
            raise ValueError(f'{len(links)} missing skill links. Run ./install.sh and select Codex.')
        print('21/21 Codex links verified')
    path = config_path(client)
    if path:
        if client == 'codex':
            config = tomllib.loads(path.read_text()).get('mcp_servers', {}) if path.exists() else {}
        else:
            config = read_settings(path).get('mcpServers', {})
        entry = config.get(SERVER)
        if entry is None:
            print('Optional client MCP entry absent. See README for registration.')
        elif not isinstance(entry,dict) or not entry.get('enabled',True) or entry.get('disabled') or entry.get('command') != str(executable) or entry.get('args'):
            raise ValueError(f'Check {SERVER} in {path}. Disabled or different executable.')
        else:
            print('Client configuration matches. Verify tool access inside the client.')
    setup.smoke(SAMPLE)
    print('Local planning ready. Try ./cinegabai demo or ./cinegabai first')


def demo():
    print(SAMPLE)
    for name, idea in LOOKS.items():
        print(f'\n{name} — {idea}')
    print('\nTry ./cinegabai first to save a plan. Leave the footage folder blank to practice.')


def first():
    print('First film · plan only · no model calls or Resolve changes')
    slug = ask('Project ID (letters, digits, hyphens or underscores)', 'coast01')
    run = Run(Path.home()/'Movies/TravelAgent', slug)
    if run.dir.exists():
        raise ValueError(f'Project exists. Resume with ./cinegabai {slug} next or choose another ID.')
    source = ask('Footage folder (Enter for fictional shot notes)')
    if source:
        path = Path(source).expanduser().resolve()
        if not path.is_dir():
            raise ValueError('Footage folder does not exist. Use the folder path without quotes.')
        source = f'Footage folder: {path}. Inspect the footage before choosing shots.'
    else:
        source = SAMPLE
    seconds = ask('Target seconds', '45' if source != SAMPLE else '15')
    if not seconds.isascii() or not seconds.isdecimal() or not 1 <= int(seconds) <= 3600:
        raise ValueError('Enter 1 to 3600 whole seconds.')
    print('Pick a starting direction')
    direction = list(LOOKS)[select([f'{n} — {v}' for n,v in LOOKS.items()],1)]
    protect = ask('A sound, detail or moment to protect', 'Keep the strongest location sound')
    brief = (f'{seconds} seconds, {direction}. {protect}\n{source}\n'
             'Propose three openings with timecodes and sound cues. Recommend one and explain the payoff. '
             'Keep the agent off the film. Plan only.')
    print('\n'+brief+'\n\nSave locally in',run.dir)
    if not yes('Create this project?'):
        print('Cancelled. No project created.')
        return
    run.start(brief, 'plan')
    note = run.dir/'start-here.md'
    prompt = f'CineGabAI, resume {slug}. Read the journal, then guide me through discovery. Plan only.'
    note.write_text(f'# {slug}\n\n{brief}\n\n## Codex\n\n{prompt}\n\n'
                    '## Other clients\n\nReview the brief above for private data before sharing. '
                    'Provide skills/cinematic-travel-director/SKILL.md and the relevant shot notes. '
                    'Ask for the three openings. Never imply access to unseen footage.\n')
    print(f'\nSaved {note}\nNext packet: ./cinegabai {slug} next\nIn Codex: {prompt}\n'
          'Other clients: open start-here.md for your handoff.')


def install(profile=None, client=None):
    skills = list(skill_paths())
    if not client:
        print('Select your client. Local only works without an AI account.')
        client = CLIENTS[select(LABELS,7)]
    linked = False
    if client == 'codex' and yes('Link 21 skills in ~/.agents/skills without replacing existing names?'):
        link_skills(skills)
        linked = True
    host = setup.machine()
    host.show()
    if not profile:
        print("1  Essential · planning and queue, no extra downloads")
        print("2  Full Cinematic · offer each optional tool")
        print("3  Custom · select components individually")
        while True:
            choice = ask("Profile", "1").lower()
            if choice in ("1","2","3","n","no"):
                profile = {"2":"full","3":"custom"}.get(choice,"essential")
                break
    print("Selected", profile)
    setup.provision(profile, host, yes, prepare)
    executable = mcp_path()
    if executable and executable.is_file() and os.access(executable,os.X_OK):
        path = config_path(client)
        if path and (client!='codex' or shutil.which('codex')):
            print('Resolve tools can modify projects. Close the client before changing settings.')
            if yes(f'Register {executable} in {path} (back up existing settings)?'):
                configure(client,str(executable))
        elif client != 'local':
            print('Manual MCP setup if supported: stdio, command',executable,'with no arguments.')
    doctor('local' if client == 'codex' and not linked else client)
    print('Next step ·', setup.NEXT[client])
    if yes('Start a guided first project?'):
        first()


def main():
    os.umask(0o077)
    if sys.argv[1:2] == ['looks'] and (len(sys.argv)==2 or sys.argv[2] in
            {'list','show','suggest','preview','build','depth','match','--help','-h'}):
        script = SKILLS/'cinematic-look-director/scripts/looks.py'
        args = sys.argv[2:] or ['--help']
        if (args[0] in ('preview', 'build') or (args[0]=='depth' and '--vision' in args)) and shutil.which('uv'):
            cmd = analysis_cmd()[:-2]
            os.execvp('uv', [*cmd[:2], '--offline', '--no-project', *cmd[2:],
                             '-B', str(script), *args])
        os.execv(sys.executable, [sys.executable, '-B', str(script), *args])
    if sys.argv[1:2] == ['queue']:
        from orchestrator import main as queue_main
        return queue_main(sys.argv[2:])
    if sys.argv[1:2] == ['sound']:
        home = Path(os.getenv('CINEGABAI_AUDIO_HOME', Path.home()/'.local/share/cinegabai-audio/current'))
        py = home/'.venv/bin/python'
        if not py.exists() and sys.argv[2:3] == ['zero'] and shutil.which('uv'):
            cmd = analysis_cmd()[:-2]
            os.execvp('uv', [*cmd[:2], '--offline', '--quiet', '--no-project', *cmd[2:],
                            '-B', str(ROOT/'sound_layer.py'), *sys.argv[2:]])
        if not py.exists():
            sys.exit('Set up the optional local sound tools first. See docs/library-sfx.md')
        os.execv(py, [str(py), '-B', str(ROOT/'sound_layer.py'), *sys.argv[2:]])
    titles = sys.argv[1:2]==['type'] and (len(sys.argv)==2 or sys.argv[2] in
            {'fonts','plan','study','check','scramble','--help','-h'})
    fusion = sys.argv[1:2]==['fusion'] and (len(sys.argv)==2 or sys.argv[2] in
            {'--help','-h','triptych','mosaic','silhouette','smear','burst','carry','inset','prelap',
             'landing','frozen-cutout','subject-flicker','speed-ramp','tile-wipe','strip-reveal'})
    effects = sys.argv[1:2]==['fx'] and (len(sys.argv)==2 or sys.argv[2] in
            {'list','study','select','build','mix','overlay','check','--help','-h'})
    broll = sys.argv[1:2]==['broll']
    if broll and sys.argv[3:4]!=['proof'] and '--sound' not in sys.argv:
        os.execv(sys.executable,[sys.executable,'-B',str(ROOT/'broll.py'),*sys.argv[2:]])
    journal_media = len(sys.argv) > 2 and sys.argv[2] in ('style-study', 'style-preview', 'production')
    if journal_media or fusion or broll or effects or titles or sys.argv[1:2]==['ref'] and (len(sys.argv)==2 or sys.argv[2] in
            {'learn','scout','add','show','list','match','--library','--help','-h'}):
        if not shutil.which('uv'):
            sys.exit('Install uv and enable offline analysis with ./install.sh')
        cmd = analysis_cmd()[:-2]
        separate = ['--no-project'] if any((d/'pyproject.toml').exists()
            for d in (Path.cwd(), *Path.cwd().parents)) else []
        script = ('cinegabai.py' if journal_media else 'fusion_director.py' if fusion else
                  'broll.py' if broll else 'fx.py' if effects else
                  'typography.py' if titles else 'reference.py')
        os.execvp('uv', [*cmd[:2], '--offline', *separate, *cmd[2:],
                         str(ROOT/script), *sys.argv[1 if journal_media else 2:]])
    if (len(sys.argv) > 2 and not sys.argv[1].startswith('-')
            and not sys.argv[2].startswith('-')):
        os.execv(sys.executable,[sys.executable,str(ROOT/'cinegabai.py'),*sys.argv[1:]])
    parser = argparse.ArgumentParser(prog='./cinegabai',description='Use PROJECT next to resume a journal.')
    parser.add_argument('--version', action='version',version='CineGabAI '+VERSION)
    commands = parser.add_subparsers(dest='action',required=True)
    memory = commands.add_parser('memory', help='Check Resolve memory, swap and SSD headroom')
    memory.add_argument('--watch', action='store_true', help='Sample every five seconds until pressure')
    check = commands.add_parser('doctor',help='Check installation and optional live connection')
    check.add_argument('--live',action='store_true')
    check.add_argument('--client', choices=CLIENTS,default='local')
    check.add_argument('--verify-model',action='store_true',help='Hash local MLX model files offline')
    commands.add_parser('smoke',help='Exercise sample planning and queue in a temporary folder')
    commands.add_parser('queue',help='Prioritize tasks and coordinate offline workers')
    commands.add_parser('sound',help='Check local libraries, spot cues and review SFX')
    commands.add_parser('fx',help='Build HyperFrames masks, mix transitions and check cuts')
    commands.add_parser('type',help='Study typography, plan Text+ titles and check proofs')
    commands.add_parser('fusion',help='Build editable native Fusion settings')
    commands.add_parser('broll',help='Search local footage and prepare Resolve auditions')
    commands.add_parser('ref',help='Reference scout, local library and shot matching')
    wizard = commands.add_parser('install',help='Interactive setup')
    wizard.add_argument('--profile',choices=setup.PROFILES)
    wizard.add_argument('--client',choices=CLIENTS)
    commands.add_parser('first',help='Plan a first film')
    commands.add_parser('demo',help='Try three treatments without footage')
    args = parser.parse_args()
    if args.action == 'memory':
        from memory_watchdog import status
        try:
            status(args.watch)
        except KeyboardInterrupt:
            return
    elif args.action=='doctor':
        doctor(args.client,args.live)
        if args.verify_model:
            import qwen_model
            qwen_model.verify(qwen_model.HOME/'model')
            print('Local Qwen checkpoint verified')
    elif args.action=='install':
        install(args.profile,args.client)
    elif args.action=='smoke':
        list(skill_paths())
        setup.smoke(SAMPLE)
    else:
        {'demo':demo,'first':first}[args.action]()


if __name__=='__main__':
    try:
        main()
    except (EOFError,KeyboardInterrupt):
        sys.exit('Setup interrupted. Run ./cinegabai doctor to check progress.')
    except (ValueError,OSError,subprocess.SubprocessError,KeyError,IndexError) as error:
        sys.exit(f'CineGabAI: {error}')

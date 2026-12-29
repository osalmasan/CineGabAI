"""Measure changes between reported counters for the current local Codex thread."""
import json
import os
from pathlib import Path
import sys
from uuid import UUID

FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'total_tokens')


def usage(path):
    latest = None
    with path.open('rb') as stream:
        for line in stream:
            if b'"token_count"' not in line or not line.endswith(b'\n'):
                continue
            record = json.loads(line)
            event = record.get('payload', {})
            if record.get('type') != 'event_msg' or event.get('type') != 'token_count':
                continue
            data = (event.get('info') or {}).get('total_token_usage')
            if data and all(type(data.get(k)) is int for k in FIELDS):
                latest = {k: data[k] for k in FIELDS}
    if latest is None:
        raise ValueError('No complete usage counters yet')
    return latest


def checkpoint(path, log, label):
    now = usage(path)
    delta = None
    if log.exists() and log.stat().st_size:
        last = json.loads(log.read_text().splitlines()[-1])['counters']
        delta = {k: now[k]-last[k] for k in FIELDS}
        delta['uncached_input_tokens'] = delta['input_tokens'] - delta['cached_input_tokens']
        if min(delta.values()) < 0:
            raise ValueError('Counter reset or inconsistent data. Start a new measurement directory.')
    row = dict(through=label, counters=now, delta=delta)
    with log.open('a') as file:
        file.write(json.dumps(row)+'\n')
    return row


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('meter.py PRIVATE_DIRECTORY CHECKPOINT_LABEL')
    os.umask(0o077)
    try:
        thread = str(UUID(os.environ['CODEX_THREAD_ID']))
        sessions = Path(os.environ.get('CODEX_HOME', Path.home()/'.codex'))/'sessions'
        paths = list(sessions.glob('*/*/*/rollout-*-'+thread+'.jsonl'))
        if len(paths) != 1:
            raise ValueError('No unique local rollout for this thread')
        directory = Path(sys.argv[1])
        directory.mkdir(parents=True, exist_ok=True)
        print(json.dumps(checkpoint(paths[0], directory/(thread+'.jsonl'), sys.argv[2])))
    except (ValueError, OSError, KeyError) as error:
        sys.exit(f'No measurement: {error}')

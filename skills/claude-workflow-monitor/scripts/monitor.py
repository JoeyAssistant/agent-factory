#!/usr/bin/env python3
"""Read-only Claude transcript capture. Never executes captured commands."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time


EXTENSIONS = {'.md', '.yaml', '.yml', '.json', '.py', '.js', '.mjs', '.cjs', '.ts', '.sh'}
SCRIPT_EXTENSIONS = {'.py', '.js', '.mjs', '.cjs', '.ts', '.sh'}
MAX_FILE = 1_000_000


def now():
    return datetime.now(timezone.utc).isoformat()


def redact(value):
    value = re.sub(r'(?i)(Bearer\s+)[A-Za-z0-9._~+/-]+', r'\1<redacted>', value)
    value = re.sub(
        r'''(?i)(["']?(?:authorization|access_token|refresh_token|api_key|token|secret|password|passwd|pat)["']?\s*[:=]\s*["']?)([^\s"',;}]+)''',
        r'\1<redacted>', value,
    )
    return re.sub(r'(https?://)[^\s/@:]+:[^\s/@]+@', r'\1<redacted>@', value)


def write_json(path, data):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def flatten(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(b.get('text', '') for b in content if isinstance(b, dict) and b.get('type') == 'text')
    return ''


class Capture:
    def __init__(self, args):
        self.project = args.project.expanduser().resolve()
        self.session = args.session.expanduser().resolve()
        self.feature = args.feature.expanduser().resolve()
        self.output = args.output.expanduser().resolve()
        if not self.project.is_dir() or not self.session.is_file() or not self.feature.is_dir():
            raise ValueError('project、session 与 feature 必须存在')
        for source in (self.project, self.session.parent):
            if self.output == source or source in self.output.parents:
                raise ValueError('output 必须位于被监控项目和 transcript 目录之外')
        self.output.mkdir(parents=True, exist_ok=True)
        self.state_path = self.output / 'state.json'
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        self.state.setdefault('offsets', {})
        self.state.setdefault('files', {})
        self.state.setdefault('candidates', [])
        self.tracked = [self.feature]
        self.tracked += [self.project / '.claude/agents' / (role + '.md') for role in ('agent-pm', 'developer', 'qa', 'qa-static')]
        self.tracked += [p.expanduser().resolve() for p in args.track]
        config = {'project': str(self.project), 'session': str(self.session), 'feature': str(self.feature), 'tracked': [str(p) for p in self.tracked]}
        manifest_path = self.output / 'manifest.json'
        if manifest_path.exists():
            previous = json.loads(manifest_path.read_text())
            if previous['config'] != config:
                raise ValueError('输出目录已用于其他来源或配置，请使用新目录')
        else:
            write_json(manifest_path, {'started_at': now(), 'config': config})
        self.events_path = self.output / 'events.jsonl'
        self.events_path.touch(exist_ok=True)

    def emit(self, event, console=True):
        event.setdefault('observed_at', now())
        with self.events_path.open('a') as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + '\n')
        if console:
            brief = {k: event[k] for k in ('time', 'observed_at', 'actor', 'kind', 'tool', 'source', 'line') if k in event}
            brief['detail'] = str(event.get('text', event.get('input', event.get('snapshot', ''))))[:800]
            print(json.dumps(brief, ensure_ascii=False), flush=True)

    def candidate(self, event, tool, inputs):
        path = str(inputs.get('file_path', ''))
        command = str(inputs.get('command', ''))
        is_script = Path(path).suffix in SCRIPT_EXTENSIONS
        inline = tool == 'Bash' and bool(re.search(r'<<|\b(?:python3?|node)\s+-[ce]\b|/tmp/[^\s]+\.(?:py|js|sh)', command))
        if not is_script and not inline:
            return
        serialized = redact(json.dumps({'tool': tool, 'input': inputs}, ensure_ascii=False, indent=2))
        digest = hashlib.sha256(serialized.encode()).hexdigest()
        saved = self.output / 'scripts' / (digest[:16] + '-tool-input.json')
        saved.parent.mkdir(exist_ok=True)
        saved.write_text(serialized + '\n')
        record = {**event, 'kind': 'script_candidate', 'snapshot': str(saved)}
        with (self.output / 'script-candidates.jsonl').open('a') as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')
        self.emit(record, console=False)
        paths = [path] if Path(path).is_absolute() else []
        paths += re.findall(r'''/tmp/[^\s"'<>;&|()]+\.(?:py|js|mjs|cjs|ts|sh)\b''', command)
        for name in paths:
            p = Path(name).resolve()
            if self.project in p.parents or Path('/tmp') in p.parents:
                if str(p) not in self.state['candidates']:
                    self.state['candidates'].append(str(p))

    def transcript(self, path):
        key = str(path)
        cursor = self.state['offsets'].setdefault(key, {'offset': 0, 'line': 0})
        stat = path.stat()
        identity = [stat.st_dev, stat.st_ino]
        if stat.st_size < cursor['offset'] or cursor.get('identity', identity) != identity:
            self.emit({'kind': 'source_reset', 'source': key, 'text': '来源缩短或替换；从头采集，分析时核对重复与缺失'})
            cursor.update(offset=0, line=0)
        cursor['identity'] = identity
        actor = 'PM' if path == self.session else path.stem
        with path.open('rb') as stream:
            stream.seek(cursor['offset'])
            while True:
                start = stream.tell()
                line = stream.readline()
                if not line or not line.endswith(b'\n'):
                    cursor['offset'] = start
                    break
                cursor['line'] += 1
                cursor['offset'] = stream.tell()
                base = {'source': key, 'line': cursor['line'], 'actor': actor}
                try:
                    row = json.loads(line)
                except (ValueError, UnicodeError):
                    self.emit({**base, 'kind': 'invalid_json', 'text': '完整行无法解析，保留原始来源检查'})
                    continue
                message = row.get('message', {})
                if not isinstance(message, dict):
                    continue
                base.update(time=row.get('timestamp'), message_id=message.get('id'))
                blocks = message.get('content', [])
                if isinstance(blocks, str):
                    blocks = [{'type': 'text', 'text': blocks}]
                if not isinstance(blocks, list):
                    continue
                for block in blocks:
                    if not isinstance(block, dict):
                        continue
                    kind = block.get('type')
                    if kind == 'tool_use':
                        inputs = block.get('input', {})
                        event = {**base, 'kind': 'tool', 'tool': block.get('name'), 'tool_id': block.get('id'), 'input': redact(json.dumps(inputs, ensure_ascii=False))}
                        self.emit(event)
                        if isinstance(inputs, dict):
                            self.candidate(event, block.get('name'), inputs)
                    elif kind == 'tool_result':
                        text = redact(flatten(block.get('content', '')))
                        event = {**base, 'kind': 'tool_result', 'tool_id': block.get('tool_use_id'), 'is_error': bool(block.get('is_error')), 'text': text[:64000], 'truncated': len(text) > 64000}
                        self.emit(event, console=event['is_error'])
                    elif kind == 'text' and row.get('type') in ('assistant', 'user'):
                        text = redact(block.get('text', ''))
                        self.emit({**base, 'kind': row['type'], 'text': text})

    def snapshot(self, path):
        if path.is_symlink() or not path.is_file() or path.suffix not in EXTENSIONS:
            return
        if any(part in ('transcripts', '__pycache__', 'node_modules', '.git') for part in path.parts):
            return
        if path.stat().st_size > MAX_FILE:
            return
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if self.state['files'].get(str(path)) == digest:
            return
        initial = str(path) not in self.state['files']
        self.state['files'][str(path)] = digest
        destination = self.output / 'snapshots' / digest[:16] / path.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(redact(raw.decode(errors='replace')))
        self.emit({'kind': 'baseline' if initial else 'file_change', 'source': str(path), 'sha256': digest, 'snapshot': str(destination)})

    def poll(self):
        children = self.session.with_suffix('') / 'subagents'
        sources = {self.session, *children.glob('*.jsonl'), *map(Path, self.state['offsets'])}
        missing = self.state.setdefault('missing_sources', [])
        for path in sorted(sources):
            try:
                self.transcript(path)
            except FileNotFoundError:
                if str(path) not in missing:
                    self.emit({'kind': 'source_missing', 'source': str(path), 'text': '来源不可读，检查会话是否转移或已清理'})
                    missing.append(str(path))
            else:
                if str(path) in missing:
                    self.emit({'kind': 'source_available', 'source': str(path), 'text': '来源恢复，继续增量采集'})
                    missing.remove(str(path))
        for root in [*self.tracked, *map(Path, self.state['candidates'])]:
            paths = root.rglob('*') if root.is_dir() else [root]
            for path in paths:
                try:
                    self.snapshot(path)
                except FileNotFoundError:
                    pass  # A temporary file can disappear between discovery and reading.
        for name in list(self.state['files']):
            if not Path(name).exists():
                self.emit({'kind': 'file_removed', 'source': name, 'previous_sha256': self.state['files'].pop(name)})
        self.state['last_poll_at'] = now()
        write_json(self.state_path, self.state)


def summarize(output):
    source = output / 'events.jsonl'
    actors = {}
    seen = set()
    candidates = 0
    for line in source.open():
        row = json.loads(line)
        actor = row.get('actor')
        if actor:
            stats = actors.setdefault(actor, {'first_timestamp': None, 'last_timestamp': None, 'tool_calls': Counter()})
            stamp = row.get('time')
            if stamp:
                stats['first_timestamp'] = min(stats['first_timestamp'] or stamp, stamp)
                stats['last_timestamp'] = max(stats['last_timestamp'] or stamp, stamp)
            if row['kind'] == 'tool':
                key = (row['source'], row.get('tool_id') or row['line'])
                if key not in seen:
                    stats['tool_calls'][row['tool']] += 1
                    seen.add(key)
        candidates += row['kind'] == 'script_candidate'
    for stats in actors.values():
        start, end = stats['first_timestamp'], stats['last_timestamp']
        stats['observed_span_s'] = (datetime.fromisoformat(end.replace('Z', '+00:00')) - datetime.fromisoformat(start.replace('Z', '+00:00'))).total_seconds() if start and end else None
        stats['tool_calls'] = dict(stats['tool_calls'])
    result = {'generated_at': now(), 'actors': actors, 'script_candidates': candidates, 'note': '观测跨度包含等待；调用数量不是耗时。角色需结合 Agent 调度记录确认。'}
    write_json(output / 'summary.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    watch = commands.add_parser('watch', help='Capture the specified PM and its child transcripts')
    for name in ('project', 'session', 'feature', 'output'):
        watch.add_argument('--' + name, required=True, type=Path)
    watch.add_argument('--track', action='append', type=Path, default=[])
    watch.add_argument('--interval', type=float, default=3)
    watch.add_argument('--once', action='store_true')
    report = commands.add_parser('summarize', help='Summarize observed timestamps and tool counts')
    report.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.mode == 'summarize':
        print(json.dumps(summarize(args.output.expanduser().resolve()), ensure_ascii=False, indent=2))
        return
    if args.interval <= 0:
        parser.error('--interval 必须大于 0')
    capture = Capture(args)
    print('Capturing to ' + str(capture.output), flush=True)
    try:
        while True:
            capture.poll()
            if args.once:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print('Capture stopped', flush=True)
    finally:
        write_json(capture.state_path, capture.state)
        summarize(capture.output)


if __name__ == '__main__':
    main()

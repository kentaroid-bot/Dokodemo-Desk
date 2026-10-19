#!/usr/bin/env python3
"""A portable desk ID record. No credentials, networking or access grants."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import uuid

WORKSPACE = Path(__file__).resolve().parents[1]


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def checked_text(value, label, maximum=200):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(label + 'は空欄・制御文字を含まない文字列にしてください。')
    return value.strip()


def checked_id(value):
    try:
        parsed = uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise ValueError('IDは標準形式のUUIDv4にしてください。') from None
    if parsed.version != 4 or str(parsed) != value:
        raise ValueError('IDは標準形式のUUIDv4にしてください。')
    return value


def checked_time(value):
    try:
        result = datetime.fromisoformat(value)
        if result.tzinfo is None:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError('日時にはタイムゾーンが必要です。') from None
    return value


def validate(record):
    if not isinstance(record, dict) or record.get('schema_version') != 1 or record.get('kind') != 'desk':
        raise ValueError('対応していない識別情報です。原本を確認してください。')
    checked_id(record.get('id'))
    checked_text(record.get('name'), '名前', 80)
    checked_time(record.get('created_at'))
    checked_time(record.get('updated_at'))
    lineage = record.get('lineage')
    if not isinstance(lineage, list):
        raise ValueError('引き継ぎ履歴がありません。原本を確認してください。')
    seen = {record['id']}
    for item in lineage:
        if not isinstance(item, dict):
            raise ValueError('引き継ぎ履歴が不正です。')
        old_id = checked_id(item.get('id'))
        if old_id in seen or item.get('relation') not in ('transfer', 'fork'):
            raise ValueError('引き継ぎ履歴のIDまたは関係が不正です。')
        seen.add(old_id)
        checked_text(item.get('name'), '旧名称', 80)
        checked_text(item.get('note'), '理由')
        checked_time(item.get('created_at'))
        checked_time(item.get('ended_at'))
    return record


def paths(workspace):
    folder = Path(workspace).absolute()
    if folder.is_symlink():
        raise ValueError('workspace自体のリンクは操作できません。実体を指定してください。')
    folder = folder.resolve()
    if not folder.is_dir():
        raise ValueError('既存のworkspaceフォルダを指定してください。')
    target = folder / 'identity.json'
    if target.is_symlink():
        raise ValueError('identity.jsonのリンクは操作できません。')
    return folder, target


def read(workspace=WORKSPACE):
    _, target = paths(workspace)
    with target.open(encoding='utf-8') as stream:
        return validate(json.load(stream))


@contextmanager
def locked(folder):
    lock = folder / '.identity.lock'
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError('IDの更新中、または前回のロックが残っています。実行状況を確認してください。') from None
    try:
        yield
    finally:
        lock.rmdir()


def write_atomic(target, record):
    validate(record)
    fd, name = tempfile.mkstemp(prefix='.identity-', suffix='.tmp', dir=target.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, target)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def init(workspace=WORKSPACE, name='私たちの仕事場'):
    name = checked_text(name, '名前', 80)
    folder, target = paths(workspace)
    with locked(folder):
        if target.exists():
            return read(folder)  # Never rotate or rename as a side effect of init.
        now = timestamp()
        record = dict(schema_version=1, kind='desk', id=str(uuid.uuid4()), name=name,
                      created_at=now, updated_at=now, lineage=[])
        write_atomic(target, record)
        return record


def update(workspace, expected_id, name=None, relation=None, note=None):
    checked_id(expected_id)
    if relation is not None and relation not in ('transfer', 'fork'):
        raise ValueError('再発行理由はtransferまたはforkです。')
    if name is not None:
        name = checked_text(name, '名前', 80)
    if relation:
        note = checked_text(note, '理由')
    folder, target = paths(workspace)
    with locked(folder):
        record = read(folder)
        if record['id'] != expected_id:
            raise ValueError('現在のIDが想定と異なります。再読して対象を確認してください。')
        now = timestamp()
        if relation:
            prior = {key: record[key] for key in ('id', 'name', 'created_at')}
            prior.update(ended_at=now, relation=relation, note=note)
            record['lineage'].append(prior)
            record.update(id=str(uuid.uuid4()), created_at=now)
        if name is not None:
            record['name'] = name
        record['updated_at'] = now
        write_atomic(target, record)
        return record


def main():
    parser = argparse.ArgumentParser(description='仕事場のIDを発行・確認・引き継ぎます。認証や接続は変更しません。')
    parser.add_argument('--workspace', type=Path, default=WORKSPACE, help='識別情報を置く既存のworkspaceフォルダ')
    sub = parser.add_subparsers(dest='command', required=True)
    initial = sub.add_parser('init', help='未設定なら発行。既存IDは保持')
    initial.add_argument('--name', required=True)
    sub.add_parser('show', help='原本を検証して表示')
    rename = sub.add_parser('rename', help='IDを保持して識別情報の表示名を変更')
    rename.add_argument('--name', required=True)
    rename.add_argument('--expected-id', required=True)
    reissue = sub.add_parser('reissue', help='移管または独立コピー用にIDを再発行')
    reissue.add_argument('--expected-id', required=True)
    reissue.add_argument('--reason', choices=('transfer', 'fork'), required=True)
    reissue.add_argument('--note', required=True)
    reissue.add_argument('--name')
    args = parser.parse_args()
    try:
        if args.command == 'init':
            record = init(args.workspace, args.name)
        elif args.command == 'show':
            record = read(args.workspace)
        else:
            record = update(args.workspace, args.expected_id, args.name,
                            getattr(args, 'reason', None), getattr(args, 'note', None))
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

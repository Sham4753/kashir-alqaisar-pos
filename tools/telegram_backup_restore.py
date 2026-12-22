#!/usr/bin/env python3
"""Standalone CAESAR Telegram backup restore helper.

Usage: python telegram_backup_restore.py BACKUP.caesar.enc RECOVERY_CODE OUTPUT_DIR
It never needs the original Vault and refuses to write through an existing file.
"""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from telegram_backup import assemble_parts, decrypt_backup


def resolve_backup_path(value):
    """Resolve a complete encrypted file, a first part, or a parts directory."""
    path = Path(value)
    if path.is_file() and '.part' not in path.name:
        return str(path), False
    if path.is_file() and path.name.rsplit('.part', 1)[-1].isdigit():
        prefix = path.name.rsplit('.part', 1)[0]
        assembled = assemble_parts(path.parent, prefix)
        if not assembled:
            raise ValueError(f'لم يتم العثور على أجزاء النسخة: {prefix}')
        return assembled, True
    if path.is_dir():
        candidates = sorted(p for p in path.iterdir() if p.is_file() and '.part' not in p.name)
        if candidates:
            return str(candidates[0]), False
        first_parts = sorted(path.glob('*.part[0-9][0-9][0-9]'))
        if first_parts:
            prefix = first_parts[0].name.rsplit('.part', 1)[0]
            assembled = assemble_parts(path, prefix)
            if assembled:
                return assembled, True
    raise ValueError(f'ملف النسخة غير موجود أو غير صالح: {value}')


def main():
    parser = argparse.ArgumentParser(description='Restore a CAESAR envelope backup')
    parser.add_argument('backup')
    parser.add_argument('recovery_code')
    parser.add_argument('output_dir')
    args = parser.parse_args()
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    backup_path, temporary = resolve_backup_path(args.backup)
    try:
        files = decrypt_backup(backup_path, args.recovery_code)
        for name, data in files.items():
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise SystemExit(f'Refusing to overwrite existing file: {target}')
            target.write_bytes(data)
        print(json.dumps({'ok': True, 'files': sorted(files), 'sha256': {
            name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}, ensure_ascii=False))
    finally:
        if temporary:
            try:
                Path(backup_path).unlink()
            except OSError:
                pass

if __name__ == '__main__':
    main()

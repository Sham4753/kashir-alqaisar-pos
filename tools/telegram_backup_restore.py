#!/usr/bin/env python3
"""Standalone CAESAR Telegram backup restore helper.

Usage: python telegram_backup_restore.py BACKUP.caesar.enc RECOVERY_CODE OUTPUT_DIR
It never needs the original Vault and refuses to write through an existing file.
"""
from __future__ import annotations
import argparse, hashlib, json, sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from telegram_backup import (assemble_parts, decrypt_backup, is_encrypted_backup,
                              read_plain_zip)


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
    parser.add_argument('recovery_code', nargs='?', default='')
    parser.add_argument('output_dir', nargs='?')
    parser.add_argument('--check', action='store_true', help='فك النسخة والتحقق من SQLite دون كتابة ملفات')
    args = parser.parse_args()
    temporary = False
    backup_path = args.backup
    try:
        backup_path, temporary = resolve_backup_path(args.backup)
        encrypted = is_encrypted_backup(backup_path)
        # Convenient plain-ZIP form: BACKUP.zip OUTPUT_DIR. Encrypted backups
        # retain the historical BACKUP RECOVERY_CODE OUTPUT_DIR form.
        output_arg = args.output_dir
        recovery_code = args.recovery_code
        if not encrypted and not output_arg and recovery_code and not args.check:
            output_arg, recovery_code = recovery_code, ''
        if not args.check and not output_arg:
            raise ValueError('يلزم تحديد مجلد الإخراج ما لم تستخدم --check')
        output = Path(output_arg) if output_arg else None
        if output:
            output.mkdir(parents=True, exist_ok=True)
        files = (decrypt_backup(backup_path, recovery_code) if encrypted
                 else read_plain_zip(backup_path))
        if args.check:
            sqlite_payload = files.get('caesar.sqlite3')
            if sqlite_payload is None:
                raise ValueError('ملف SQLite غير موجود داخل النسخة')
            import os, tempfile
            fd, sqlite_temp_path = tempfile.mkstemp(suffix='.sqlite3')
            try:
                with os.fdopen(fd, 'wb') as handle:
                    handle.write(sqlite_payload)
                connection = sqlite3.connect(sqlite_temp_path)
                try:
                    result = connection.execute('PRAGMA integrity_check').fetchone()[0]
                finally:
                    connection.close()
            finally:
                try:
                    os.unlink(sqlite_temp_path)
                except OSError:
                    pass
            if result != 'ok':
                raise ValueError('فشل فحص سلامة قاعدة SQLite')
            print(json.dumps({'ok': True, 'check': 'integrity_check', 'result': result}, ensure_ascii=False))
            return
        for name, data in files.items():
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise SystemExit(f'Refusing to overwrite existing file: {target}')
            target.write_bytes(data)
        print(json.dumps({'ok': True, 'files': sorted(files), 'sha256': {
            name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}, ensure_ascii=False))
    except Exception:
        print('رمز الاسترجاع غير صحيح أو الملف تالف', file=sys.stderr)
        raise SystemExit(2)
    finally:
        if temporary:
            try:
                Path(backup_path).unlink()
            except OSError:
                pass

if __name__ == '__main__':
    main()

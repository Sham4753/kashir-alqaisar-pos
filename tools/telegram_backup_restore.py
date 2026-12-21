#!/usr/bin/env python3
"""Standalone CAESAR Telegram backup restore helper.

Usage: python telegram_backup_restore.py BACKUP.caesar.enc RECOVERY_CODE OUTPUT_DIR
It never needs the original Vault and refuses to write through an existing file.
"""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from telegram_backup import decrypt_backup


def main():
    parser = argparse.ArgumentParser(description='Restore a CAESAR envelope backup')
    parser.add_argument('backup')
    parser.add_argument('recovery_code')
    parser.add_argument('output_dir')
    args = parser.parse_args()
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    files = decrypt_backup(args.backup, args.recovery_code)
    for name, data in files.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise SystemExit(f'Refusing to overwrite existing file: {target}')
        target.write_bytes(data)
    print(json.dumps({'ok': True, 'files': sorted(files), 'sha256': {
        name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}, ensure_ascii=False))

if __name__ == '__main__':
    main()

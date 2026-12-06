#!/usr/bin/env python3
"""Validate public-only licensing assets for source, OneFolder and update builds."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from license_crypto import load_trusted_public_keys  # noqa: E402

ASSET_NAMES = ('license_public_key.pem', 'license_public_keys.pem')


def validate_assets(app_dir):
    app_dir = Path(app_dir)
    if any(not (app_dir / name).is_file() for name in ASSET_NAMES):
        raise ValueError('LICENSE_PUBLIC_KEY_MISSING: both legacy anchor and public keyring are required')
    keys = load_trusted_public_keys(app_dir / ASSET_NAMES[0], app_dir / ASSET_NAMES[1])
    if not keys:
        raise ValueError('LICENSE_PUBLIC_KEY_INVALID: expected a strict Ed25519 public-only keyring and legacy anchor')
    return keys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app_dir', type=Path)
    args = parser.parse_args()
    try:
        keys = validate_assets(args.app_dir)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(f'Ed25519 public keyring validated: {len(keys)} trusted key(s)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

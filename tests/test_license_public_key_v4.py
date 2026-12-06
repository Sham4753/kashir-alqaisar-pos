import base64
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
sys.path.insert(0, str(APP_DIR))

from license_crypto import (  # noqa: E402
    license_message,
    license_number_for,
    load_public_key,
    load_trusted_public_keys,
    public_key_id,
    verify_license_signature,
)
import license_crypto

PUBLIC_KEY_FILE = APP_DIR / "license_public_key.pem"
V4_PEM = (
    b"-----BEGIN PUBLIC KEY-----\n"
    b"MCowBQYDK2VwAyEA1G/qRtuKV39uC9z9cuAXoxQ+Iv8ck5u8Qv2gjJ+XqAA=\n"
    b"-----END PUBLIC KEY-----\n"
)
V4_BASE64_LINE = "MCowBQYDK2VwAyEA1G/qRtuKV39uC9z9cuAXoxQ+Iv8ck5u8Qv2gjJ+XqAA="


class LicensePublicKeyV4Tests(unittest.TestCase):
    def test_v4_key_is_retained_in_shipped_trusted_list(self):
        self.assertIsInstance(load_public_key(PUBLIC_KEY_FILE), Ed25519PublicKey)
        v4_key = serialization.load_pem_public_key(V4_PEM)
        keys = load_trusted_public_keys(PUBLIC_KEY_FILE, APP_DIR / 'license_public_keys.pem')
        self.assertIn(public_key_id(v4_key), keys)
        for key in keys.values():
            self.assertIsInstance(key, Ed25519PublicKey)

    def test_temporary_signing_key_is_accepted_and_other_signer_is_rejected(self):
        machine_id = "TEST-MACHINE-KEY-V4"
        license_id = license_number_for(machine_id)
        private_key = Ed25519PrivateKey.generate()
        other_private_key = Ed25519PrivateKey.generate()
        public_pem = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        signature = base64.urlsafe_b64encode(
            private_key.sign(license_message(machine_id, license_id))
        ).decode("ascii").rstrip("=")
        other_signature = base64.urlsafe_b64encode(
            other_private_key.sign(license_message(machine_id, license_id))
        ).decode("ascii").rstrip("=")

        with tempfile.TemporaryDirectory() as temporary_directory:
            public_key_file = Path(temporary_directory) / "temporary-public.pem"
            public_key_file.write_bytes(public_pem)
            with patch.object(license_crypto, 'PUBLIC_KEY_PATH', public_key_file), patch.object(license_crypto, 'PUBLIC_KEYRING_PATH', public_key_file):
                self.assertTrue(verify_license_signature(machine_id, license_id, signature))
                self.assertFalse(verify_license_signature(machine_id, license_id, other_signature))

    def test_supplied_customer_license_is_accepted_by_v4_key(self):
        self.assertTrue(
            verify_license_signature(
                "38BC1BA65478A537B945399B",
                "CAESAR-A0BDC1DE292E",
                "XcHWNlPGQ7QPLuhN8YyRKuJwUadGM9g2kN4lCk1W-OBy3gkmcqKRFtfNuSsMFTGLRTJVrrfzfK7NC5dWbc5DBg",
            )
        )


if __name__ == "__main__":
    unittest.main()

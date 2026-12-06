import base64
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
sys.path.insert(0, str(APP_DIR))

from license_crypto import (  # noqa: E402
    license_message,
    license_number_for,
    load_public_key,
    verify_license_signature,
)

PUBLIC_KEY_FILE = APP_DIR / "license_public_key.pem"
V4_PEM = (
    b"-----BEGIN PUBLIC KEY-----\n"
    b"MCowBQYDK2VwAyEA1G/qRtuKV39uC9z9cuAXoxQ+Iv8ck5u8Qv2gjJ+XqAA=\n"
    b"-----END PUBLIC KEY-----\n"
)
V4_BASE64_LINE = "MCowBQYDK2VwAyEA1G/qRtuKV39uC9z9cuAXoxQ+Iv8ck5u8Qv2gjJ+XqAA="


class LicensePublicKeyV4Tests(unittest.TestCase):
    def test_v4_pem_is_exact_and_loads_as_ed25519(self):
        pem = PUBLIC_KEY_FILE.read_bytes()
        normalized_pem = pem.replace(b"\r\n", b"\n")
        self.assertEqual(normalized_pem, V4_PEM)
        self.assertNotIn(b"\r", normalized_pem)
        self.assertEqual(pem.decode("ascii").splitlines()[1], V4_BASE64_LINE)
        self.assertTrue(pem.endswith(b"\n"))
        self.assertIsInstance(load_public_key(PUBLIC_KEY_FILE), Ed25519PublicKey)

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
            self.assertTrue(
                verify_license_signature(
                    machine_id, license_id, signature, public_key_file=public_key_file
                )
            )
            self.assertFalse(
                verify_license_signature(
                    machine_id, license_id, other_signature, public_key_file=public_key_file
                )
            )

    def test_supplied_customer_license_is_accepted_by_v4_key(self):
        self.assertTrue(
            verify_license_signature(
                "38BC1BA65478A537B945399B",
                "CAESAR-A0BDC1DE292E",
                "XcHWNlPGQ7QPLuhN8YyRKuJwUadGM9g2kN4lCk1W-OBy3gkmcqKRFtfNuSsMFTGLRTJVrrfzfK7NC5dWbc5DBg",
                public_key_file=PUBLIC_KEY_FILE,
            )
        )


if __name__ == "__main__":
    unittest.main()

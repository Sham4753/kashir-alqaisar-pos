"""All private test keys are ephemeral and never touch the repository or a real Vault."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
sys.path.insert(0, str(ROOT))
import license_crypto as crypto
import generate_license as issuer


def public_pem(private):
    return private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


class LicenseKeyringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.old, self.new, self.rogue = (Ed25519PrivateKey.generate() for _ in range(3))
        self.anchor, self.ring = root / 'anchor.pem', root / 'ring.pem'
        self.anchor.write_bytes(public_pem(self.old))
        self.ring.write_bytes(public_pem(self.old))
        self.machine = 'SYNTHETIC-DEVICE-ONE'
        for name, path in [('PUBLIC_KEY_PATH', self.anchor), ('PUBLIC_KEYRING_PATH', self.ring)]:
            patcher = patch.object(crypto, name, path)
            patcher.start()
            self.addCleanup(patcher.stop)

    def issue(self, key=None, machine=None, legacy=False):
        return issuer.generate(machine or self.machine, key or self.old, legacy=legacy)

    def error(self, license_pair, machine=None):
        return crypto.license_error(machine or self.machine, *license_pair)

    def rotate(self):
        self.ring.write_bytes(public_pem(self.old) + public_pem(self.new))

    def test_additive_rotation_preserves_v2_and_no_key_id_licenses(self):
        old_legacy, old_v2 = self.issue(legacy=True), self.issue()
        self.assertEqual(len(old_legacy[1]), 86)
        self.assertIsNone(self.error(old_legacy))
        self.assertIsNone(self.error(old_v2))
        self.assertEqual(self.error(self.issue(self.new)), crypto.LICENSE_UNTRUSTED_KEY)
        self.rotate()
        for pair in (old_legacy, old_v2, self.issue(self.new), self.issue(self.new, legacy=True)):
            with self.subTest(format=pair[1].split('.')[0]):
                self.assertIsNone(self.error(pair))
        self.assertEqual(len(crypto.load_trusted_public_keys()), 2)

    def test_changing_preferred_anchor_does_not_drop_old_key_from_ring(self):
        old = self.issue(legacy=True)
        self.rotate()
        self.anchor.write_bytes(public_pem(self.new))
        self.assertIsNone(self.error(old))
        self.assertIsNone(self.error(self.issue(self.new)))

    def test_legacy_canonical_bytes_are_unchanged(self):
        self.assertEqual(crypto.license_message('test-machine', 'caesar-test'), b'{"license_id":"CAESAR-TEST","machine_id":"TEST-MACHINE","product":"CAESAR POS"}')

    def test_key_id_is_inside_canonical_signed_message(self):
        pair = self.issue()
        _, key_id, machine, signature = pair[1].split('.')
        message = crypto.license_message(machine, pair[0], key_id)
        document = json.loads(message)
        self.assertEqual(document['key_id'], crypto.public_key_id(self.old.public_key()))
        self.assertEqual(document['version'], 2)
        self.old.public_key().verify(base64.urlsafe_b64decode(signature + '=='), message)

    def test_key_id_machine_signature_and_license_id_tampering_are_rejected(self):
        self.rotate()
        number, token = self.issue()
        parts = token.split('.')
        other_id = crypto.public_key_id(self.new.public_key())
        candidates = [
            '.'.join([parts[0], other_id, parts[2], parts[3]]),
            '.'.join([parts[0], parts[1], 'OTHER-DEVICE', parts[3]]),
            '.'.join([*parts[:3], ('A' if parts[3][0] != 'A' else 'B') + parts[3][1:]]),
            parts[3],  # Cannot downgrade v2 to legacy by stripping its envelope.
        ]
        for token in candidates:
            with self.subTest(tamper=token[:10]):
                self.assertEqual(self.error((number, token)), crypto.LICENSE_INVALID)
        self.assertEqual(self.error(('CAESAR-000000000000', self.issue()[1])), crypto.LICENSE_INVALID)

    def test_known_key_cannot_omit_key_id_from_signed_message(self):
        number, legacy = self.issue(legacy=True)
        forged = f'v2.{crypto.public_key_id(self.old.public_key())}.{self.machine}.{legacy}'
        self.assertEqual(self.error((number, forged)), crypto.LICENSE_INVALID)

    def test_unknown_signer_and_legacy_invalid_signer_have_distinct_codes(self):
        self.assertEqual(self.error(self.issue(self.rogue)), crypto.LICENSE_UNTRUSTED_KEY)
        self.assertEqual(self.error(self.issue(self.rogue, legacy=True)), crypto.LICENSE_INVALID)

    def test_other_machine_is_classified_only_after_v2_authentication(self):
        other_pair = self.issue(machine='SYNTHETIC-DEVICE-TWO')
        self.assertEqual(self.error(other_pair), crypto.LICENSE_MACHINE_MISMATCH)
        token = other_pair[1].replace('SYNTHETIC-DEVICE-TWO', 'TAMPERED-DEVICE')
        self.assertEqual(self.error((other_pair[0], token)), crypto.LICENSE_INVALID)

    def test_legacy_other_machine_id_mismatch_is_rejected(self):
        self.assertEqual(self.error(self.issue(machine='SYNTHETIC-DEVICE-TWO', legacy=True)), crypto.LICENSE_MACHINE_MISMATCH)

    def test_missing_and_corrupt_trust_assets_fail_closed(self):
        pair = self.issue()
        for path in (self.anchor, self.ring):
            original = path.read_bytes()
            path.unlink()
            self.assertEqual(self.error(pair), crypto.LICENSE_TRUST_UNAVAILABLE)
            path.write_bytes(b'not a public key')
            self.assertEqual(self.error(pair), crypto.LICENSE_TRUST_UNAVAILABLE)
            path.write_bytes(original)

    def test_private_or_garbage_appended_to_allowlisted_pem_is_rejected(self):
        private = self.rogue.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        for path in (self.anchor, self.ring):
            original = path.read_bytes()
            for suffix in (private, b'garbage'):
                path.write_bytes(original + suffix)
                self.assertFalse(crypto.load_trusted_public_keys())
            path.write_bytes(original)

    def test_rsa_and_duplicate_entries_are_rejected(self):
        rsa = generate_private_key(public_exponent=65537, key_size=2048).public_key()
        for contents in (rsa.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo), public_pem(self.old) * 2):
            self.ring.write_bytes(contents)
            self.assertFalse(crypto.load_trusted_public_keys())

    def test_environment_cannot_replace_trust_or_add_a_license_supplied_key(self):
        rogue_file = Path(self.temp.name) / 'rogue.pem'
        rogue_file.write_bytes(public_pem(self.rogue))
        with patch.dict(os.environ, {'CAESAR_LICENSE_PUBLIC_KEY_PATH': str(rogue_file), 'CAESAR_LICENSE_PUBLIC_KEYRING_PATH': str(rogue_file), 'CAESAR_LICENSE_PUBLIC_KEYS': public_pem(self.rogue).decode()}):
            self.assertEqual(self.error(self.issue(self.rogue)), crypto.LICENSE_UNTRUSTED_KEY)
            self.assertIsNone(self.error(self.issue()))
        number, token = self.issue(self.rogue)
        self.assertEqual(self.error((number, token + '.' + public_pem(self.rogue).decode())), crypto.LICENSE_INVALID)

    def test_malformed_and_noncanonical_tokens_fail_closed(self):
        number, token = self.issue()
        signature = token.split('.')[-1]
        # Last base64 character encodes only two useful bits for a 64-byte signature.
        alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
        noncanonical = signature[:-1] + alphabet[alphabet.index(signature[-1]) + 1]
        for bad in ('', 'a' * 513, token + '.', token.replace('v2.', 'v9.'), token + '=', token.rsplit('.', 1)[0] + '.' + noncanonical, token.replace(self.machine, self.machine.lower())):
            self.assertEqual(self.error((number, bad)), crypto.LICENSE_INVALID)

    def test_cli_refuses_untrusted_signer_without_printing_a_license(self):
        with patch.object(issuer, 'load_private_key', return_value=self.rogue), patch('builtins.print') as output:
            with self.assertRaisesRegex(SystemExit, 'LICENSE_UNTRUSTED_KEY'):
                issuer.main(['--private-key', str(Path(self.temp.name) / 'selected.pem'), '--machine-id', self.machine, '--no-pause'])
            output.assert_not_called()

    def test_cli_emits_v2_and_explicit_legacy_without_password_or_private_path(self):
        for flags, expected in (([], 'v2.'), (['--legacy'], 'License Key: ')):
            with patch.object(issuer, 'load_private_key', return_value=self.old), patch('builtins.print') as output:
                self.assertEqual(issuer.main(['--private-key', str(Path(self.temp.name) / 'selected.pem'), '--machine-id', self.machine, '--no-pause', *flags]), 0)
                text = output.call_args.args[0]
                self.assertIn(expected, text)
                self.assertNotIn('selected.pem', text)
                self.assertNotIn('PRIVATE KEY', text)


if __name__ == '__main__':
    unittest.main()

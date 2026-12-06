"""Activation tests use only the existing synthetic temporary-Vault fixture."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_security_and_print as fixtures  # Sets temporary CAESAR_VAULT_DIR BEFORE importing server.
import license_crypto as crypto
import generate_license as issuer
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

server = fixtures.server


class LicenseActivationTests(unittest.TestCase):
    license_private_key = fixtures.TEST_LICENSE_PRIVATE_KEY
    sign_license = classmethod(fixtures.SecurityAndPrintTests.sign_license.__func__)
    setUp = fixtures.SecurityAndPrintTests.setUp
    tearDown = fixtures.SecurityAndPrintTests.tearDown

    def test_status_and_reactivation_distinguish_invalid_machine_and_untrusted_key(self):
        valid = issuer.generate(server.local_machine_id(), self.license_private_key)
        wrong_machine = issuer.generate('SYNTHETIC-OTHER-DEVICE', self.license_private_key)
        untrusted = issuer.generate(server.local_machine_id(), Ed25519PrivateKey.generate())
        invalid = (valid[0], 'not-a-license')
        for pair, code in ((invalid, crypto.LICENSE_INVALID), (wrong_machine, crypto.LICENSE_MACHINE_MISMATCH), (untrusted, crypto.LICENSE_UNTRUSTED_KEY)):
            with self.subTest(code=code):
                before = copy.deepcopy(server.load())
                response = self.client.post('/api/license/reactivate', json={'license_id': pair[0], 'license_key': pair[1]})
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.get_json()['error_code'], code)
                self.assertTrue(response.get_json()['error'])
                self.assertEqual(server.load(), before)
                data = server.load()
                data['settings']['commercial'].update(license_id=pair[0], license_key=pair[1])
                server.save(data)
                status = self.client.get('/api/setup/status').get_json()
                self.assertFalse(status['license_valid'])
                self.assertEqual(status['license_error_code'], code)
                self.assertNotIn('license_key', status)

    def test_trust_unavailable_is_reported_without_mutating_data(self):
        number, key = issuer.generate(server.local_machine_id(), self.license_private_key)
        before = copy.deepcopy(server.load())
        with patch.object(crypto, 'PUBLIC_KEYRING_PATH', Path(self.temp.name) / 'missing.pem'):
            response = self.client.post('/api/license/reactivate', json={'license_id': number, 'license_key': key})
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.get_json()['error_code'], crypto.LICENSE_TRUST_UNAVAILABLE)
            self.assertEqual(self.client.get('/api/setup/status').get_json()['license_error_code'], crypto.LICENSE_TRUST_UNAVAILABLE)
        self.assertEqual(server.load(), before)

    def test_additive_rotation_keeps_existing_install_and_updates_license_fields_only(self):
        data = server.load()
        data['orders'] = [{'id': 'ORD-SYNTHETIC', 'total': 42}]
        server.save(data)
        before = copy.deepcopy(server.load())
        new = Ed25519PrivateKey.generate()
        public = lambda key: key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        with tempfile.TemporaryDirectory() as directory:
            ring = Path(directory) / 'public-list.pem'
            ring.write_bytes(public(self.license_private_key) + public(new))
            with patch.object(crypto, 'PUBLIC_KEYRING_PATH', ring):
                self.assertTrue(self.client.get('/api/setup/status').get_json()['license_valid'])
                number, key = issuer.generate(server.local_machine_id(), new)
                response = self.client.post('/api/license/reactivate', json={'license_id': number, 'license_key': key})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.get_json()['data_preserved'])
                after = server.load()
                self.assertTrue(server.installation_license_valid(after))
                for field in before:
                    if field not in ('settings', 'audit_log'):
                        self.assertEqual(before[field], after[field])
                self.assertEqual(after['audit_log'][:len(before['audit_log'])], before['audit_log'])
                self.assertEqual(after['audit_log'][-1]['path'], '/api/license/reactivate')
                self.assertEqual(after['audit_log'][-1]['status'], 200)
                for field in before['settings']:
                    if field != 'commercial':
                        self.assertEqual(before['settings'][field], after['settings'][field])
                for field in ('owner_name', 'created_at', 'instance_id'):
                    self.assertEqual(before['settings']['commercial'].get(field), after['settings']['commercial'].get(field))
                self.assertEqual(after['settings']['commercial']['license_key'], key)

    def test_initial_setup_error_codes_and_success_with_v2(self):
        data = server.load()
        data['settings']['restaurant'] = {}
        data['settings']['users'] = []
        data['settings']['commercial'] = {}
        server.save(data)
        payload = {'restaurant_name': 'Synthetic fixture', 'manager_username': 'test-manager', 'manager_password': 'temporary-test-password'}
        valid = issuer.generate(server.local_machine_id(), self.license_private_key)
        pairs = [
            ((valid[0], 'invalid'), crypto.LICENSE_INVALID),
            (issuer.generate('SYNTHETIC-OTHER', self.license_private_key), crypto.LICENSE_MACHINE_MISMATCH),
            (issuer.generate(server.local_machine_id(), Ed25519PrivateKey.generate()), crypto.LICENSE_UNTRUSTED_KEY),
        ]
        before = copy.deepcopy(server.load())
        for pair, code in pairs:
            response = self.client.post('/api/setup/initialize', json={**payload, 'license_id': pair[0], 'license_key': pair[1]})
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.get_json()['error_code'], code)
            self.assertEqual(server.load(), before)
        response = self.client.post('/api/setup/initialize', json={**payload, 'license_id': valid[0], 'license_key': valid[1]})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(server.installation_license_valid(server.load()))


if __name__ == '__main__':
    unittest.main()

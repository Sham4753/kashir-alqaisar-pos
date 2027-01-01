import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import server
from app.telegram_backup import decrypt_backup, initialize_envelope, store_token


class TelegramImageDedupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.old = {name: getattr(server, name) for name in ('VAULT_DIR', 'BACKUP_DIR', 'IMAGES_DIR', 'IMAGE_THUMBS_DIR')}
        server.VAULT_DIR = str(root)
        server.BACKUP_DIR = str(root / 'backups')
        server.IMAGES_DIR = str(root / 'images')
        server.IMAGE_THUMBS_DIR = str(root / 'images' / 'thumbs')
        for path in (server.BACKUP_DIR, server.IMAGES_DIR, server.IMAGE_THUMBS_DIR):
            Path(path).mkdir(parents=True, exist_ok=True)
        self.metadata = initialize_envelope()
        self.data = {'settings': {'telegram_backup': {
            'enabled': True, 'public_key': self.metadata['public_key'],
            'kdf_salt': self.metadata['kdf_salt'], 'encrypt_backups': True,
            'recipients': [{'chat_id': '123'}]
        }}}
        store_token(server.VAULT_DIR, '123:synthetic-token')

    def tearDown(self):
        for name, value in self.old.items():
            setattr(server, name, value)
        self.temp.cleanup()

    def _run_backup(self):
        names = server._telegram_unsent_images()
        path = server._telegram_backup_file(self.data, names)
        sent = []
        with patch.object(server, 'telegram_send_document', side_effect=lambda token, chat, part, caption: sent.append(part)):
            server._telegram_send_backup(self.data, path, names)
        files = decrypt_backup(path, self.metadata['recovery_code'])
        return names, sent, files

    def test_only_new_images_are_sent_and_registry_is_not_in_data(self):
        first = 'a' * 64 + '.webp'
        second = 'b' * 64 + '.webp'
        Path(server.IMAGES_DIR, first).write_bytes(b'first-image')
        names, sent, files = self._run_backup()
        self.assertEqual(names, [first])
        self.assertTrue(sent)
        self.assertIn('images/' + first, files)
        registry = json.loads(Path(server._telegram_sent_images_path()).read_text())
        self.assertEqual(registry['sha256'], [first])
        self.assertNotIn('telegram_sent_images', files['data.json'].decode())

        names, sent, files = self._run_backup()
        self.assertEqual(names, [])
        self.assertNotIn('images/' + first, files)

        Path(server.IMAGES_DIR, second).write_bytes(b'second-image')
        names, sent, files = self._run_backup()
        self.assertEqual(names, [second])
        self.assertIn('images/' + second, files)
        self.assertNotIn('images/' + first, files)


if __name__ == '__main__':
    unittest.main()

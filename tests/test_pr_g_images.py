import base64
import json
import sqlite3
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import test_security_and_print as fixture_module

server = fixture_module.server


class ProductImageMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.paths = {name: getattr(server, name) for name in (
            'VAULT_DIR', 'DATA_FILE', 'DATABASE_FILE', 'BACKUP_DIR', 'FLASH_BACKUP',
            'COLD_ARCHIVE_DIR', 'IMAGES_DIR', 'IMAGE_THUMBS_DIR')}
        server.VAULT_DIR = str(root)
        server.DATA_FILE = str(root / 'data.json')
        server.DATABASE_FILE = str(root / 'caesar.sqlite3')
        server.BACKUP_DIR = str(root / 'backups')
        server.FLASH_BACKUP = str(root / 'data_backup.json')
        server.COLD_ARCHIVE_DIR = str(root / 'archive_cold')
        server.IMAGES_DIR = str(root / 'images')
        server.IMAGE_THUMBS_DIR = str(root / 'images' / 'thumbs')
        for path in (server.BACKUP_DIR, server.COLD_ARCHIVE_DIR, server.IMAGE_THUMBS_DIR):
            Path(path).mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        for name, value in self.paths.items():
            setattr(server, name, value)
        self.temp.cleanup()

    @staticmethod
    def data_url(color='red'):
        image = Image.new('RGB', (12, 8), color)
        output = BytesIO()
        image.save(output, format='WEBP')
        return 'data:image/webp;base64,' + base64.b64encode(output.getvalue()).decode('ascii')

    def make_state(self, include_corrupt=True):
        products = [
            {'id': 1, 'name': 'صورة سليمة', 'price': 10, 'image': self.data_url()},
            {'id': 2, 'name': 'بلا صورة', 'price': 11},
        ]
        if include_corrupt:
            products.append({'id': 3, 'name': 'صورة تالفة', 'price': 12,
                             'image': 'data:image/webp;base64,not-valid'})
        return {
            'menu': {'اختبار': products}, 'orders': [], 'orders_archive': [], 'settings': {
                'restaurant': {'name': 'اختبار الصور', 'brand_logo_data': 'data:image/png;base64,logo-is-allowed'},
            },
        }

    def initialize(self, state):
        Path(server.DATA_FILE).write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
        server.init_database()

    def sqlite_state(self):
        conn = sqlite3.connect(server.DATABASE_FILE)
        try:
            row = conn.execute('SELECT payload FROM app_state WHERE id=1').fetchone()
            return json.loads(row[0])
        finally:
            conn.close()

    def test_migrates_only_valid_product_images_and_is_noop_on_restart(self):
        self.initialize(self.make_state())
        self.assertEqual(server.migrate_product_images(), 1)
        first_backups = sorted(Path(server.BACKUP_DIR).glob('pre_image_migration_*.json'))
        self.assertEqual(len(first_backups), 1)

        data = json.loads(Path(server.DATA_FILE).read_text(encoding='utf-8'))
        sqlite_data = self.sqlite_state()
        for snapshot in (data, sqlite_data):
            products = {p['id']: p for p in snapshot['menu']['اختبار']}
            self.assertTrue(products[1]['image_url'].startswith('/images/'))
            self.assertNotIn('image_url', products[2])
            self.assertEqual(products[3]['image'], 'data:image/webp;base64,not-valid')
            self.assertIn('brand_logo_data', snapshot['settings']['restaurant'])
        self.assertTrue(Path(server.IMAGES_DIR, products[1]['image_url'].rsplit('/', 1)[-1]).is_file())

        with patch.object(server, 'save', wraps=server.save) as save_mock:
            self.assertEqual(server.migrate_product_images(), 0)
            save_mock.assert_not_called()
        self.assertEqual(first_backups, sorted(Path(server.BACKUP_DIR).glob('pre_image_migration_*.json')))

    def test_format_two_state_from_main_can_be_restored_then_migrated(self):
        old_state = self.make_state(include_corrupt=False)
        bundle = {'format_version': 2, 'created_at': '2026-01-01T00:00:00',
                  'state': old_state, 'archive_cold': {}, 'images': {}}
        normalized, error = server.validate_backup_bundle(bundle)
        self.assertIsNone(error)
        self.assertEqual(normalized['format_version'], 2)
        self.initialize({'menu': {}, 'orders': [], 'orders_archive': [], 'settings': {}})
        server.save(normalized['state'])
        self.assertEqual(server.migrate_product_images(), 1)
        restored = json.loads(Path(server.DATA_FILE).read_text(encoding='utf-8'))
        self.assertNotIn('image', restored['menu']['اختبار'][0])
        self.assertTrue(restored['menu']['اختبار'][0]['image_url'])


if __name__ == '__main__':
    unittest.main()

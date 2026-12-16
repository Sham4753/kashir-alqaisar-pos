import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class PRGBoundaries(unittest.TestCase):
    def test_contract_and_server_image_invariants(self):
        spec = json.loads((ROOT / 'tests/feature_contracts/pr-g.json').read_text(encoding='utf-8'))
        self.assertEqual(spec['feature'], 'pr-g')
        source = (ROOT / 'app/server.py').read_text(encoding='utf-8')
        for token in ('IMAGE_MAX_DIMENSION = 800', 'image_thumb_url', 'migrate_product_images',
                      'conditional=True, etag=True', "Cache-Control'] = 'public, max-age=31536000, immutable'",
                      "'images': _image_manifest", '_backup_executor = None'):
            self.assertIn(token, source)
        self.assertNotIn('base64', source[source.find("def add_product"):source.find("def delete_product")])

    def test_frontend_uses_thumbnails_lazy_loading_and_card_sizes(self):
        pos = (ROOT / 'app/index.html').read_text(encoding='utf-8')
        css = (ROOT / 'app/pos-modern.css').read_text(encoding='utf-8')
        qr = (ROOT / 'app/qr_menu.html').read_text(encoding='utf-8')
        images = (ROOT / 'app/product-images.js').read_text(encoding='utf-8')
        self.assertIn('image_thumb_url || product.image_url || product.image', images)
        self.assertIn("image.loading = 'lazy'", images)
        self.assertIn("image.decoding = 'async'", images)
        self.assertIn('CAESARProductImages.createVisual(product,document', pos)
        self.assertIn('data-card-size="small"', pos)
        self.assertIn('data-card-size="medium"', pos)
        self.assertIn('data-card-size="large"', pos)
        self.assertIn('aspect-ratio:4 / 3', css)
        self.assertIn('product-images.js', pos)
        self.assertIn('CAESARProductImages.sourceFor(product)', qr)
        self.assertIn('product-images.js', qr)

    def test_no_runtime_vault_or_secret_files_are_tracked(self):
        names = '\n'.join(str(p) for p in ROOT.rglob('*') if p.is_file() and '.git' not in p.parts)
        self.assertNotRegex(names, r'(^|/)(data_vault|CAESAR_Vault|\.session_secret)(/|$)')

if __name__ == '__main__':
    unittest.main()

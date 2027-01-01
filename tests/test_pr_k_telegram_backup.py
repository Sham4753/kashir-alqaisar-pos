import unittest
from pathlib import Path
from html.parser import HTMLParser


class _DivBalance(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.minimum_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag == 'div':
            self.depth += 1

    def handle_endtag(self, tag):
        if tag == 'div':
            self.depth -= 1
            self.minimum_depth = min(self.minimum_depth, self.depth)


class TelegramSettingsMarkupTests(unittest.TestCase):
    def test_telegram_panel_has_balanced_div_tags_and_safe_disclosure(self):
        html = (Path(__file__).resolve().parents[1] / 'app' / 'settings.html').read_text(encoding='utf-8')
        start = html.index('<section class="panel" id="telegram">')
        end = html.index('</section>', start) + len('</section>')
        panel = html[start:end]
        parser = _DivBalance()
        parser.feed(panel)
        self.assertEqual(panel.count('<div'), 14)
        self.assertEqual(panel.count('</div>'), 14)
        self.assertEqual(parser.depth, 0)
        self.assertGreaterEqual(parser.minimum_depth, 0)
        self.assertIn('النسخة تحتوي بيانات المطعم بما فيها الزبائن', panel)
        self.assertNotIn('لا يرسل أسماء أو هواتف الزبائن', panel)


if __name__ == '__main__':
    unittest.main()

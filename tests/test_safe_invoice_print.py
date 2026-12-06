"""PR-A: safe invoice-list printing and summary-only end-of-day actions."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SafeInvoicePrintTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js is required for frontend behavior checks')
    def test_manager_confirmation_summary_dates_and_failure_behavior(self):
        result = subprocess.run(
            ['node', 'tests/verify_safe_invoice_print.mjs'], cwd=ROOT,
            text=True, encoding='utf-8', capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_buttons_start_hidden_disabled_and_are_unambiguous(self):
        source = (ROOT / 'app/orders_list.html').read_text(encoding='utf-8')
        for button_id, label in (
            ('invoiceListPrintButton', 'طباعة قائمة الفواتير (A4)'),
            ('dailySummaryPrintButton', 'طباعة ملخص اليوم (80mm)'),
        ):
            start = source.index('<button id="' + button_id + '"')
            tag = source[start:source.index('</button>', start)]
            self.assertIn('hidden disabled', tag)
            self.assertIn(label, tag)
        self.assertEqual(source.count('window.print()'), 1)
        self.assertIn('@page { size: A4;', source)
        self.assertIn('body:not(.manager-invoice-print)', source)
        self.assertIn('#ordersList { max-height: none', source)

    def test_reports_and_shift_never_print_the_invoice_table_or_browser_page(self):
        for page in ('analytics.html', 'shift.html'):
            source = (ROOT / 'app' / page).read_text(encoding='utf-8')
            with self.subTest(page=page):
                self.assertNotIn('window.print', source)
                self.assertNotIn('printReport()', source)
                self.assertNotIn('printOrders()', source)
                self.assertIn('/api/printer/daily-report/print', source)


if __name__ == '__main__':
    unittest.main()

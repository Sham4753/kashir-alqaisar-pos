import os
import tempfile
import threading
import unittest
from pathlib import Path

from app.telegram_backup import RetryQueue, decrypt_backup, encrypt_backup, initialize_envelope, split_file
from tools.telegram_backup_restore import resolve_backup_path


class TelegramEnvelopeTests(unittest.TestCase):
    def test_round_trip_wrong_code_and_tamper_fail_without_secrets_in_file(self):
        with tempfile.TemporaryDirectory() as directory:
            metadata = initialize_envelope()
            path = os.path.join(directory, 'backup.caesar.enc')
            encrypt_backup({'data.json': b'{"synthetic":true}', 'caesar.sqlite3': b'fixture'}, path,
                           metadata['public_key'], metadata['kdf_salt'])
            encrypted = Path(path).read_bytes()
            self.assertNotIn(metadata['recovery_code'].encode(), encrypted)
            self.assertEqual(decrypt_backup(path, metadata['recovery_code'])['data.json'], b'{"synthetic":true}')
            with self.assertRaises(Exception):
                decrypt_backup(path, 'WRONG-RECOVERY-CODE')
            Path(path).write_bytes(encrypted[:-1] + bytes([encrypted[-1] ^ 1]))
            with self.assertRaises(Exception):
                decrypt_backup(path, metadata['recovery_code'])

    def test_split_and_reassemble(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'large.enc'
            source.write_bytes(b'x' * 101)
            parts = split_file(str(source), directory, max_bytes=32)
            self.assertEqual(b''.join(Path(part).read_bytes() for part in parts), source.read_bytes())
            self.assertGreater(len(parts), 1)

    def test_retry_queue_retries_after_synthetic_failure(self):
        attempts = []
        completed = threading.Event()

        def sender(_job):
            attempts.append(1)
            if len(attempts) == 1:
                raise RuntimeError('synthetic Telegram failure')
            completed.set()

        retry_queue = RetryQueue(sender, max_attempts=2)
        retry_queue.submit({'date': '2026-12-22'})
        self.assertTrue(completed.wait(35))
        self.assertEqual(len(attempts), 2)

    def test_retry_queue_bounds_continuous_failure_to_one_job(self):
        attempts = []
        exhausted = threading.Event()
        exhausted_jobs = []

        def sender(job):
            attempts.append(job['date'])
            raise RuntimeError('synthetic persistent Telegram outage')

        def on_exhausted(job):
            exhausted_jobs.append(job['date'])
            exhausted.set()

        retry_queue = RetryQueue(sender, max_attempts=4, on_exhausted=on_exhausted,
                                  retry_delay=lambda _attempt: 0)
        job = {'date': '2026-12-22'}
        self.assertTrue(retry_queue.submit(job))
        self.assertFalse(retry_queue.submit({'date': '2026-12-22'}))
        self.assertTrue(exhausted.wait(5))
        retry_queue.items.join()
        self.assertEqual(len(attempts), 4)
        self.assertEqual(exhausted_jobs, ['2026-12-22'])
        self.assertLessEqual(retry_queue.items.qsize(), 1)

    def test_restore_resolves_split_backup_from_first_part(self):
        with tempfile.TemporaryDirectory() as directory:
            metadata = initialize_envelope()
            source = Path(directory) / 'backup.caesar.enc'
            encrypt_backup({'data.json': b'{"synthetic":true}', 'blob.bin': b'x' * 101}, str(source),
                           metadata['public_key'], metadata['kdf_salt'])
            first_part = split_file(str(source), directory, max_bytes=32)[0]
            assembled, temporary = resolve_backup_path(first_part)
            try:
                self.assertTrue(temporary)
                self.assertEqual(decrypt_backup(assembled, metadata['recovery_code'])['data.json'], b'{"synthetic":true}')
            finally:
                Path(assembled).unlink(missing_ok=True)


if __name__ == '__main__':
    unittest.main()

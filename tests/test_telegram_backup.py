import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from app.telegram_backup import RetryQueue, decrypt_backup, encrypt_backup, initialize_envelope, split_file
from tools.telegram_backup_restore import resolve_backup_path


class TelegramEnvelopeTests(unittest.TestCase):
    def test_recovery_code_normalizes_case_spaces_dashes_and_direction_marks(self):
        with tempfile.TemporaryDirectory() as directory:
            metadata = initialize_envelope()
            path = os.path.join(directory, 'backup.caesar.enc')
            encrypt_backup({'data.json': b'fixture'}, path, metadata['public_key'], metadata['kdf_salt'])
            code = metadata['recovery_code']
            decorated = '-'.join(code[i:i + 4] for i in range(0, len(code), 4)).lower()
            decorated = '\u200f' + decorated[:8] + '\u200e' + decorated[8:] + '\u202a'
            self.assertEqual(decrypt_backup(path, decorated)['data.json'], b'fixture')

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

    def test_restore_check_validates_sqlite_without_writing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            metadata = initialize_envelope()
            sqlite_path = Path(directory) / 'source.sqlite3'
            connection = sqlite3.connect(sqlite_path)
            connection.execute('create table probe(value text)')
            connection.execute("insert into probe values ('fixture')")
            connection.commit(); connection.close()
            backup = Path(directory) / 'backup.caesar.enc'
            encrypt_backup({'caesar.sqlite3': sqlite_path.read_bytes()}, str(backup), metadata['public_key'], metadata['kdf_salt'])
            output = Path(directory) / 'output'
            result = subprocess.run([sys.executable, 'tools/telegram_backup_restore.py', str(backup), metadata['recovery_code'], '--check'],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('integrity_check', result.stdout)
            self.assertFalse(output.exists())

    def test_restore_wrong_code_is_arabic_without_traceback(self):
        with tempfile.TemporaryDirectory() as directory:
            metadata = initialize_envelope()
            backup = Path(directory) / 'backup.caesar.enc'
            encrypt_backup({'data.json': b'fixture'}, str(backup), metadata['public_key'], metadata['kdf_salt'])
            result = subprocess.run([sys.executable, 'tools/telegram_backup_restore.py', str(backup), 'WRONG-CODE', str(Path(directory) / 'output')],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn('رمز الاسترجاع غير صحيح أو الملف تالف', result.stderr)
            self.assertNotIn('Traceback', result.stderr)


if __name__ == '__main__':
    unittest.main()

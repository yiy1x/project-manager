import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rollout_io import decoded_archive, logical_path, open_rollout, resolve_rollout, signature


class RolloutIOTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "record.jsonl"
        self.archive = self.path.with_suffix(".jsonl.zst")
        self.addCleanup(decoded_archive.cache_clear)

    def test_plain_file_wins_and_missing_file_never_guesses_another_archive(self):
        self.path.write_bytes(b"plain\n")
        self.archive.write_bytes(b"not chosen")
        self.assertEqual(resolve_rollout(self.path), self.path)
        with open_rollout(resolve_rollout(self.path)) as stream:
            self.assertEqual(stream.read(), b"plain\n")
        self.path.unlink()
        self.assertEqual(resolve_rollout(self.path), self.archive)
        self.assertEqual(logical_path(self.archive), str(self.path))
        self.archive.rename(self.archive.with_name("other.jsonl.zst"))
        with self.assertRaises(FileNotFoundError):
            resolve_rollout(self.path)

    def test_missing_decoder_fails_closed_without_modifying_archive(self):
        self.archive.write_bytes(b"test")
        with patch("rollout_io.shutil.which", return_value=None), self.assertRaisesRegex(ValueError, "zstd"):
            with open_rollout(self.archive):
                pass
        self.assertEqual(self.archive.read_bytes(), b"test")
        self.assertFalse(self.path.exists())

    def test_compressed_input_limit_is_checked_before_launch(self):
        self.archive.write_bytes(b"1234")
        with patch("rollout_io.MAX_ARCHIVE_BYTES", 3), patch("rollout_io.subprocess.Popen") as process, self.assertRaisesRegex(ValueError, "上限"):
            with open_rollout(self.archive):
                pass
        process.assert_not_called()

    @unittest.skipUnless(shutil.which("zstd"), "compressed rollout support needs zstd")
    def test_valid_archive_is_cached_and_file_changes_invalidate_content(self):
        self.archive.write_bytes(subprocess.check_output([shutil.which("zstd"), "-q", "-c"], input=b"first\n"))
        for attempt in range(2):
            with open_rollout(self.archive) as stream:
                self.assertEqual(stream.read(), b"first\n")
        self.assertGreaterEqual(decoded_archive.cache_info().hits, 1)
        self.archive.write_bytes(subprocess.check_output([shutil.which("zstd"), "-q", "-c"], input=b"second changed\n"))
        with open_rollout(self.archive) as stream:
            self.assertEqual(stream.read(), b"second changed\n")

    @unittest.skipUnless(shutil.which("zstd"), "compressed rollout support needs zstd")
    def test_corrupt_truncated_and_oversized_output_fail_closed(self):
        content = subprocess.check_output([shutil.which("zstd"), "-q", "-c"], input=b"large" * 100)
        for invalid in (b"not zstd", content[:-1]):
            self.archive.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, "损坏|失败"):
                with open_rollout(self.archive):
                    pass
        self.archive.write_bytes(content)
        with patch("rollout_io.MAX_DECODED_BYTES", 50), self.assertRaisesRegex(ValueError, "上限"):
            with open_rollout(self.archive):
                pass
        self.assertFalse(self.path.exists())
        self.assertEqual(self.archive.read_bytes(), content)

    def test_timeout_kills_decoder_and_does_not_cache_partial_data(self):
        self.archive.write_bytes(b"test")
        spawn = subprocess.Popen
        def delayed_decoder(*arguments, **options):
            return spawn([sys.executable, "-c", "import time; time.sleep(10)"], **options)
        with patch("rollout_io.shutil.which", return_value="fake-zstd"), patch("rollout_io.subprocess.Popen", side_effect=delayed_decoder), patch("rollout_io.DECODE_TIMEOUT", 0.05), self.assertRaisesRegex(ValueError, "超时"):
            with open_rollout(self.archive):
                pass
        self.assertEqual(decoded_archive.cache_info().currsize, 0)

    def test_changed_archive_signature_is_rejected(self):
        self.archive.write_bytes(b"before")
        previous = signature(self.archive)
        self.archive.write_bytes(b"after changed")
        with self.assertRaisesRegex(ValueError, "变化"):
            decoded_archive(self.archive, previous)


if __name__ == "__main__":
    unittest.main()

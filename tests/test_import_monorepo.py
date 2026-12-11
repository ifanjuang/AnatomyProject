"""Regression: Windows-style archive conversion must never alter imported blobs."""
import io
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from tools.import_monorepo import read_git_blobs, blobsha


class RawGitImportTests(unittest.TestCase):
    def test_exact_blob_bytes_despite_archive_filters(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def git(*args, **kw):
                return subprocess.check_output(["git", "-C", d, *args], **kw)
            git("init", "-q")
            git("config", "user.email", "test@example.invalid")
            git("config", "user.name", "Test")
            git("config", "core.autocrlf", "true")
            data = {
                "file.yml": b"name: test\nsecond: line\n",
                "substitute.txt": b"$Format:%H$\n",
                "binary.bin": b"\x00\r\n\xff\n",
                "empty": b"",
                "raw.txt": b"first\r\nsecond\r\n",
            }
            (root / ".gitattributes").write_bytes(
                b"file.yml text eol=crlf\nsubstitute.txt export-subst\nraw.txt -text\nbinary.bin -text\n"
            )
            for name, b in data.items():
                (root / name).write_bytes(b)
            git("add", "--all")
            git("commit", "-qm", "fixture")
            entries = {
                name: ("100644", git("rev-parse", "HEAD:" + name).decode().strip())
                for name in data
            }
            result = read_git_blobs(root, entries)
            self.assertEqual(result, data)
            for name, (_, sha) in entries.items():
                self.assertEqual(blobsha(result[name]), sha)
            with zipfile.ZipFile(io.BytesIO(git("archive", "--format=zip", "HEAD"))) as archive:
                self.assertNotEqual(archive.read("substitute.txt"), data["substitute.txt"])
                self.assertNotEqual(archive.read("file.yml"), data["file.yml"])
            self.assertEqual(read_git_blobs(root, {}), {})
            with self.assertRaises(ValueError):
                read_git_blobs(root, {"missing": ("100644", "0" * 40)})


if __name__ == "__main__":
    unittest.main()

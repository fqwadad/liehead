import json
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path

from app.services.backup import BackupError, create_backup, get_backup_path, list_backups


class BackupTests(unittest.TestCase):
    def _sample_data(self, folder: str):
        data_dir = Path(folder) / "中文项目" / "data"
        data_dir.mkdir(parents=True)
        database = data_dir / "liehead.db"
        with closing(sqlite3.connect(database)) as connection:
            with connection:
                connection.execute("CREATE TABLE attachments (id INTEGER PRIMARY KEY, stored_path TEXT)")
                connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, title TEXT)")
                connection.execute("INSERT INTO jobs (title) VALUES ('后端工程师')")
                connection.execute(
                    "INSERT INTO attachments (stored_path) VALUES (?)",
                    ("candidates/1/resumes/resume.txt",),
                )
        resume = data_dir / "candidates" / "1" / "resumes" / "resume.txt"
        resume.parent.mkdir(parents=True)
        resume.write_text("候选人简历", encoding="utf-8")
        return data_dir, resume

    def test_backup_contains_database_snapshot_and_resume(self):
        with tempfile.TemporaryDirectory() as folder:
            data_dir, _ = self._sample_data(folder)
            screenshot = data_dir / "candidates" / "1" / "screenshots" / "chat.png"
            screenshot.parent.mkdir(parents=True)
            screenshot.write_bytes(b"test screenshot")
            with closing(sqlite3.connect(data_dir / "liehead.db")) as connection:
                with connection:
                    connection.execute(
                        "INSERT INTO attachments (stored_path) VALUES (?)",
                        ("candidates/1/screenshots/chat.png",),
                    )
            backup_dir = data_dir / "backups"
            info = create_backup(data_dir, backup_dir)
            self.assertEqual([item.filename for item in list_backups(backup_dir)], [info.filename])
            archive_path = get_backup_path(info.filename, backup_dir)
            with zipfile.ZipFile(archive_path) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.read("data/candidates/1/resumes/resume.txt"), "候选人简历".encode())
                self.assertEqual(archive.read("data/candidates/1/screenshots/chat.png"), b"test screenshot")
                self.assertEqual(json.loads(archive.read("manifest.json"))["attachment_count"], 2)
                extracted_db = Path(folder) / "restored-for-test.db"
                extracted_db.write_bytes(archive.read("data/liehead.db"))
            with closing(sqlite3.connect(extracted_db)) as connection:
                self.assertEqual(connection.execute("SELECT title FROM jobs").fetchone(), ("后端工程师",))

    def test_missing_resume_does_not_leave_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            data_dir, resume = self._sample_data(folder)
            resume.unlink()
            backup_dir = data_dir / "backups"
            with self.assertRaisesRegex(BackupError, "附件文件丢失"):
                create_backup(data_dir, backup_dir)
            self.assertEqual(list_backups(backup_dir), [])

    def test_download_path_rejects_traversal(self):
        with self.assertRaises(BackupError):
            get_backup_path("../liehead.db")


if __name__ == "__main__":
    unittest.main()

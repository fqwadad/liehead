import unittest
from pathlib import Path

from app.database import select_data_dir


class DataPathTests(unittest.TestCase):
    def test_default_keeps_project_data(self):
        project = Path("D:/sample/liehead")
        self.assertEqual(select_data_dir(project, None), project / "data")
        self.assertEqual(select_data_dir(project, "  "), project / "data")

    def test_absolute_override_is_used(self):
        target = Path("D:/LieHead-User-Data")
        self.assertEqual(select_data_dir(Path("D:/sample/liehead"), str(target)), target.resolve())

    def test_relative_override_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "绝对路径"):
            select_data_dir(Path("D:/sample/liehead"), "data/another")

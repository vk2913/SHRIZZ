import os
import tempfile
import unittest

from shrizz.library import LibraryManager


class TestLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = LibraryManager(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_merge_m3u_and_traversal_guard(self):
        folder = "Mix"
        self.lib.merge_m3u(folder, ["A.mp3", "B.mp3"])
        self.lib.merge_m3u(folder, ["B.mp3", "C.mp3"])
        with open(os.path.join(self.tmp.name, folder, "Mix.m3u"), encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines(), ["A.mp3", "B.mp3", "C.mp3"])
        self.assertIsNone(self.lib.track_path("../Mix", "A.mp3"))
        self.assertIsNone(self.lib.track_path(folder, "../../etc/passwd.mp3"))


if __name__ == "__main__":
    unittest.main()

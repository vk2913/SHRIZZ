import os
import tempfile
import unittest

from shrizz.dedup import DedupIndex, extract_spotify_id, extract_youtube_id, normalize_key


class TestDedup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.music_dir = os.path.join(self.tmp.name, "Music")
        os.makedirs(self.music_dir, exist_ok=True)
        self.idx = DedupIndex(db_path=os.path.join(self.tmp.name, "index.db"), root_dir=self.music_dir, enable_spotlight=False)

    def tearDown(self):
        self.idx.close()
        self.tmp.cleanup()

    def test_normalize_and_ids(self):
        self.assertEqual(normalize_key("Anyma - Pictures Of You (Official Audio) [320kbps]"), "anyma pictures of you")
        self.assertEqual(extract_youtube_id("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(extract_spotify_id("https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC"), "4uLU6hMCjMI75M1A2tKUQC")

    def test_self_healing_when_deleted(self):
        folder = os.path.join(self.music_dir, "House")
        os.makedirs(folder, exist_ok=True)
        mp3 = os.path.join(folder, "Adam Beyer - Your Mind.mp3")
        with open(mp3, "wb") as f:
            f.write(b"ID3test")
        self.assertEqual(self.idx.sync_root(), 1)
        self.assertEqual(self.idx.find_existing("Adam Beyer - Your Mind"), os.path.realpath(mp3))
        os.remove(mp3)
        self.assertIsNone(self.idx.find_existing("Adam Beyer - Your Mind"))


if __name__ == "__main__":
    unittest.main()

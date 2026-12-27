import json
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from shrizz.dedup import DedupIndex
from shrizz.downloader import DownloadManager
from shrizz.library import LibraryManager


class FakeDownloadManager(DownloadManager):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.yt_calls = []

    def cands(self, q: str):
        return [{"vid": "vid12345678", "label": "Anyma - Pictures Of You", "dur": "3:45", "kind": "audio"}]

    def run_yt(self, it, stage_dir, safe, thumb):
        self.yt_calls.append(it.get("direct_url") or it.get("vid"))
        with open(os.path.join(stage_dir, safe + ".mp3"), "wb") as f:
            f.write(b"ID3" + b"\x00" * 2048)
        return 0, ""


class TestDownloader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.music = os.path.join(self.tmp.name, "Music")
        os.makedirs(self.music, exist_ok=True)
        self.dedup = DedupIndex(db_path=os.path.join(self.tmp.name, "idx.db"), root_dir=self.music, enable_spotlight=False)
        self.lib = LibraryManager(self.music)
        self.dm = FakeDownloadManager(self.dedup, self.lib, root_dir=self.music, workers=2)

    def tearDown(self):
        self.dedup.close()
        self.tmp.cleanup()

    def test_duplicate_populates_dup_path_and_blocks_download(self):
        out1 = os.path.join(self.music, "Folder1")
        os.makedirs(out1, exist_ok=True)
        files = []
        it1 = {"query": "Anyma Pictures Of You", "found": "", "status": "waiting", "pct": 0}
        self.dm.process_item(it1, out1, "Folder1", files, set())
        self.assertEqual(it1["status"], "done")
        self.assertEqual(it1["saved_file"], "Anyma - Pictures Of You.mp3")

        out2 = os.path.join(self.music, "Folder2")
        os.makedirs(out2, exist_ok=True)
        it2 = {"query": "Anyma Pictures Of You", "found": "", "status": "waiting", "pct": 0}
        self.dm.process_item(it2, out2, "Folder2", [], set())
        self.assertEqual(it2["status"], "duplicate")
        self.assertTrue(it2["dup_path"].endswith("Anyma - Pictures Of You.mp3"))
        self.assertEqual(len(self.dm.yt_calls), 1)

    def test_instagram_11char_id_and_share_google(self):
        ig_json = json.dumps({
            "id": "DhNjHiOzs6Q",
            "title": "Video by afterallmusic.in",
            "uploader": "afterallmusic.in",
            "extractor_key": "Instagram",
            "webpage_url": "https://www.instagram.com/reel/DhNjHiOzs6Q/",
        })
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout=ig_json, stderr="")):
            res = self.dm._expand_one({"query": "https://www.instagram.com/reel/DhNjHiOzs6Q/", "link": True, "status": "waiting"})
        self.assertNotIn("vid", res[0])
        self.assertEqual(res[0]["direct_url"], "https://www.instagram.com/reel/DhNjHiOzs6Q/")

        google_url = "https://www.google.com/search?q=Elderbrook+Cola&ibp=video"
        with patch.object(self.dm, "_is_public_url", return_value=True), patch.object(
            self.dm, "_resolve_redirect", return_value=(google_url, "<title>Cola (Club Mix)</title>")
        ):
            res2 = self.dm._expand_one({"query": "https://share.google/njH9Iq7Ybh2IAl5KP", "link": True, "status": "waiting"})
        self.assertEqual(res2[0]["query"], "Elderbrook Cola")


if __name__ == "__main__":
    unittest.main()

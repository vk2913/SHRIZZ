"""macOS Menu-Bar controller for SHRIZZ (uses rumps when available, else runs server directly)."""
import os
import subprocess
import threading
import webbrowser

from shrizz.config import APP_DIR, PORT, ROOT
from shrizz.server import make_handler, run_server
from shrizz.sessions import SessionManager


def start_background_server():
    sessions = SessionManager(public_mode=False)
    handler = make_handler(sessions, lan_mode=True)
    t = threading.Thread(target=run_server, args=(PORT, True, handler), daemon=True)
    t.start()


def main():
    try:
        import rumps
    except ImportError:
        from app import main as cli_main
        cli_main()
        return

    start_background_server()
    webbrowser.open(f"http://localhost:{PORT}")

    class ShrizzMenuApp(rumps.App):
        def __init__(self):
            super().__init__("SHRIZZ", title="♫ SHRIZZ")
            self.menu = [
                rumps.MenuItem("Open SHRIZZ UI", callback=self.open_ui),
                rumps.MenuItem("Open Music Folder", callback=self.open_music),
                None,
                rumps.MenuItem("Launch Public Share Link", callback=self.launch_share),
            ]

        def open_ui(self, _):
            webbrowser.open(f"http://localhost:{PORT}")

        def open_music(self, _):
            subprocess.Popen(["open", ROOT])

        def launch_share(self, _):
            script = os.path.join(APP_DIR, "share-online.command")
            subprocess.Popen(["open", "-a", "Terminal", script])

    ShrizzMenuApp().run()


if __name__ == "__main__":
    main()

"""SHRIZZ — Public & Mac Universal 320K Song Fetcher entrypoint."""
import os
import re
import shutil
import socket
import subprocess
import webbrowser

from shrizz.config import KEY, LAN, PORT, PUBLIC_MODE
from shrizz.server import make_handler, run_server
from shrizz.sessions import SessionManager


def tailscale_ip() -> str | None:
    try:
        out = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return None
    m = re.search(r"inet (100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+)", out)
    return m.group(1) if m else None


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "YOUR-COMPUTER-IP"
    finally:
        s.close()


def _share_url_provider():
    env_url = os.environ.get("SHRIZZ_SHARE_URL") or ""
    if env_url:
        return env_url
    if PUBLIC_MODE:
        return ""
    if LAN:
        h = os.environ.get("SONGAPP_HOST") or lan_ip()
        return f"http://{h}:{PORT}/?key={KEY}"
    return f"http://localhost:{PORT}/"


def main() -> None:
    sessions = SessionManager(public_mode=PUBLIC_MODE)

    mode_label = "PUBLIC CLOUD MODE" if PUBLIC_MODE else ("PHONE/LAN MODE" if LAN else "MAC STUDIO MODE")
    print(f"SHRIZZ — Universal 320K ({mode_label})")
    print(f"Open http://localhost:{PORT}  (press Ctrl+C to stop)")

    if LAN and not PUBLIC_MODE:
        h = os.environ.get("SONGAPP_HOST") or lan_ip()
        print("\nPHONE / SHARE MODE")
        print(f"  1) test on phone first: http://{h}:{PORT}/ping   (should say: SHRIZZ ok)")
        print(f"  2) then open:           http://{h}:{PORT}/?key={KEY}")
        ts = tailscale_ip()
        if ts:
            print(f"  anywhere (Tailscale):   http://{ts}:{PORT}/?key={KEY}")
        try:
            fw = subprocess.run(
                ["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"],
                capture_output=True,
                text=True,
                timeout=3,
            ).stdout
            if "enabled" in fw.lower():
                print("  NOTE: macOS Firewall is ON. If the phone can't connect, run fix-firewall.command once.")
        except Exception:
            pass
        print()

    if not shutil.which("ffmpeg"):
        print("WARNING: ffmpeg not found. Run: brew install ffmpeg")
    if not (shutil.which("deno") or shutil.which("node")):
        print("WARNING: no JavaScript runtime found. Many downloads fail without one. Run: brew install deno")

    if not PUBLIC_MODE and os.environ.get("SONGAPP_NO_BROWSER") != "1":
        try:
            webbrowser.open(f"http://localhost:{PORT}")
        except Exception:
            pass

    handler = make_handler(sessions, share_url_provider=_share_url_provider)
    run_server(PORT, LAN, handler)


if __name__ == "__main__":
    main()

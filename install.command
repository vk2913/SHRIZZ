#!/bin/bash
cd "$(dirname "$0")"
[ -x /opt/homebrew/bin/brew ] && eval "$(/opt/homebrew/bin/brew shellenv)"
if ! command -v brew >/dev/null; then
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi
brew install python@3.12 ffmpeg deno
rm -rf venv
"$(brew --prefix python@3.12)/bin/python3.12" -m venv venv || python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install ytmusicapi "yt-dlp[default]" spotdl rumps
./build-app.command --no-pause
echo ""
echo "SHRIZZ is ready! Double-click SHRIZZ.app or start.command"
read -p "Press Enter to close"

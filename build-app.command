#!/bin/bash
# Builds a self-contained, AirDrop-ready SHRIZZ.app bundle
set -e
cd "$(dirname "$0")"
SRC_DIR="$(pwd)"
BUNDLE="${SRC_DIR}/SHRIZZ.app"
APP_RES="${BUNDLE}/Contents/Resources/app"

rm -rf "$BUNDLE"
mkdir -p "${BUNDLE}/Contents/MacOS" "${APP_RES}"

cp app.py menubar.py requirements.txt share-online.command fix-firewall.command "${APP_RES}/"
cp -R shrizz static "${APP_RES}/"
find "${APP_RES}" -name "__pycache__" -o -name "*.pyc" -o -name ".DS_Store" | xargs rm -rf 2>/dev/null || true
chmod +x "${APP_RES}/"*.command

cat > "${BUNDLE}/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>SHRIZZ</string>
  <key>CFBundleDisplayName</key><string>SHRIZZ 320K</string>
  <key>CFBundleIdentifier</key><string>com.shrizz.songfetcher</string>
  <key>CFBundleVersion</key><string>5.0.0</string>
  <key>CFBundleShortVersionString</key><string>5.0.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>SHRIZZ</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
EOF

cat > "${BUNDLE}/Contents/MacOS/SHRIZZ" <<'LAUNCHER'
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
[ -x /opt/homebrew/bin/brew ] && eval "$(/opt/homebrew/bin/brew shellenv)"

MACOS_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_RES="$(cd "${MACOS_DIR}/../Resources/app" && pwd)"
BUNDLE_PARENT="$(cd "${MACOS_DIR}/../../.." && pwd)"
SUPPORT_DIR="${HOME}/Library/Application Support/SHRIZZ"
VENV_PY=""

if [ -x "${BUNDLE_PARENT}/venv/bin/python3" ]; then
  VENV_PY="${BUNDLE_PARENT}/venv/bin/python3"
elif [ -x "${SUPPORT_DIR}/venv/bin/python3" ]; then
  VENV_PY="${SUPPORT_DIR}/venv/bin/python3"
fi

if [ -z "$VENV_PY" ]; then
  SETUP_SH="/tmp/shrizz_first_run.command"
  cat > "$SETUP_SH" <<SETUP
#!/bin/bash
echo "Setting up SHRIZZ 320K (first-time setup on this Mac)..."
[ -x /opt/homebrew/bin/brew ] && eval "\$(/opt/homebrew/bin/brew shellenv)"
if ! command -v brew >/dev/null; then
  echo "Installing Homebrew..."
  /bin/bash -c "\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  [ -x /opt/homebrew/bin/brew ] && eval "\$(/opt/homebrew/bin/brew shellenv)"
fi
brew install python@3.12 ffmpeg deno
mkdir -p "${SUPPORT_DIR}"
"\$(brew --prefix python@3.12)/bin/python3.12" -m venv "${SUPPORT_DIR}/venv" || python3 -m venv "${SUPPORT_DIR}/venv"
"${SUPPORT_DIR}/venv/bin/pip" install --upgrade pip
"${SUPPORT_DIR}/venv/bin/pip" install ytmusicapi "yt-dlp[default]" spotdl rumps
echo "Setup complete! Launching SHRIZZ..."
cd "${APP_RES}"
nohup "${SUPPORT_DIR}/venv/bin/python3" "${APP_RES}/menubar.py" >/tmp/shrizz_app.log 2>&1 &
sleep 1
SETUP
  chmod +x "$SETUP_SH"
  open -a Terminal "$SETUP_SH"
  exit 0
fi

cd "${APP_RES}"
exec "${VENV_PY}" "${APP_RES}/menubar.py"
LAUNCHER

chmod +x "${BUNDLE}/Contents/MacOS/SHRIZZ"
codesign --force --deep --sign - "${BUNDLE}" >/dev/null 2>&1 || true

echo "Built self-contained ${BUNDLE} ($(du -sh "$BUNDLE" | awk '{print $1}'))"
if [ "${1:-}" != "--no-pause" ]; then
  read -p "Press Enter to close"
fi

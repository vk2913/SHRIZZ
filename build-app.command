#!/bin/bash
# Builds double-clickable SHRIZZ.app menu-bar bundle inside this folder
cd "$(dirname "$0")"
APP_DIR="$(pwd)"
BUNDLE="${APP_DIR}/SHRIZZ.app"
rm -rf "$BUNDLE"
mkdir -p "${BUNDLE}/Contents/MacOS" "${BUNDLE}/Contents/Resources"

cat > "${BUNDLE}/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>SHRIZZ</string>
  <key>CFBundleDisplayName</key><string>SHRIZZ 320K</string>
  <key>CFBundleIdentifier</key><string>com.shrizz.songfetcher</string>
  <key>CFBundleVersion</key><string>5.0.0</string>
  <key>CFBundleExecutable</key><string>SHRIZZ</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
EOF

cat > "${BUNDLE}/Contents/MacOS/SHRIZZ" <<EOF
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:\$PATH"
cd "${APP_DIR}"
if [ ! -d "${APP_DIR}/venv" ]; then
  osascript -e 'display dialog "Run install.command first to set up SHRIZZ." buttons {"OK"}'
  exit 1
fi
exec "${APP_DIR}/venv/bin/python3" "${APP_DIR}/menubar.py"
EOF

chmod +x "${BUNDLE}/Contents/MacOS/SHRIZZ"
echo "Built ${BUNDLE}"
if [ "${1:-}" != "--no-pause" ]; then
  read -p "Press Enter to close"
fi

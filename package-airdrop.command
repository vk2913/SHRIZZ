#!/bin/bash
# Builds SHRIZZ-AirDrop.zip (single small file, zero symlinks — transfers reliably over AirDrop)
set -e
cd "$(dirname "$0")"
./build-app.command --no-pause
rm -f SHRIZZ-AirDrop.zip
ditto -c -k --sequesterRsrc --keepParent SHRIZZ.app SHRIZZ-AirDrop.zip
echo "Ready to AirDrop: $(pwd)/SHRIZZ-AirDrop.zip ($(du -sh SHRIZZ-AirDrop.zip | awk '{print $1}'))"
if [ "${1:-}" != "--no-pause" ]; then
  read -p "Press Enter to close"
fi

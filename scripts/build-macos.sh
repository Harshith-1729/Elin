#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
python3 -m pip install --upgrade pyinstaller
python3 -m PyInstaller \
  --noconfirm \
  --windowed \
  --name "Elin Studio" \
  --paths src \
  --icon "assets/ElinStudio.icns" \
  --add-data "assets/DMMono-Regular.ttf:assets" \
  --add-data "assets/Manrope.ttf:assets" \
  --add-data "assets/ElinLogo.png:assets" \
  --collect-submodules elin \
  src/elin/studio.py

echo "Built: $(pwd)/dist/Elin Studio.app"

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "請在 Mac 上執行此腳本。無法從 Windows 交叉編譯 macOS 程式。"
  exit 1
fi

if [[ "${CI:-}" == "true" ]]; then
  PY="${PYTHON:-python3}"
else
  if ! command -v python3 >/dev/null 2>&1; then
    echo "找不到 Python 3。請先安裝：https://www.python.org/downloads/macos/ 或執行 brew install python"
    exit 1
  fi
  if [[ ! -x .venv/bin/python ]]; then
    python3 -m venv .venv
  fi
  PY=".venv/bin/python"
  "$PY" -m pip install -q --upgrade pip
  "$PY" -m pip install -q -r requirements.txt
fi

make_icns() {
  if [[ -f app.icns ]]; then
    return 0
  fi
  if [[ ! -f app-icon.png ]] || ! command -v sips >/dev/null 2>&1 || ! command -v iconutil >/dev/null 2>&1; then
    return 0
  fi
  local iconset
  iconset="$(mktemp -d)/app.iconset"
  mkdir -p "$iconset"
  local size
  for size in 16 32 128 256 512; do
    sips -z "$size" "$size" app-icon.png --out "$iconset/icon_${size}x${size}.png" >/dev/null
    sips -z "$((size * 2))" "$((size * 2))" app-icon.png --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
  done
  iconutil -c icns "$iconset" -o app.icns
}

make_icns

"$PY" - <<'PY'
from pathlib import Path

version = "1.0.0"
text = Path("app.py").read_text(encoding="utf-8")
for line in text.splitlines():
    if line.startswith("APP_VERSION"):
        version = line.split("=", 1)[1].strip().strip('"').strip("'")
        break

icon = "app.icns" if Path("app.icns").exists() else ("app.ico" if Path("app.ico").exists() else None)
icon_repr = repr(icon) if icon else "None"
Path("macos.spec").write_text(
    f"""# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('app.ico', '.'), ('app-icon.png', '.')]
binaries = []
hiddenimports = ['PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets']
tmp_ret = collect_all('yt_dlp')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='VictorYoutubeDownloader',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon={icon_repr},
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='VictorYoutubeDownloader',
)
app = BUNDLE(
    coll,
    name='VictorYoutubeDownloader.app',
    icon={icon_repr},
    bundle_identifier='com.victor.youtubedownloader',
    info_plist={{
        'CFBundleName': 'Victor Youtube Downloader',
        'CFBundleDisplayName': 'Victor Youtube 下載器',
        'CFBundleShortVersionString': '{version}',
        'CFBundleVersion': '{version}',
        'NSHighResolutionCapable': True,
        'LSMinimumSystemVersion': '12.0',
    }},
)
""",
    encoding="utf-8",
)
PY

"$PY" -m PyInstaller --noconfirm --clean macos.spec

APP="dist/VictorYoutubeDownloader.app"
if [[ ! -d "$APP" ]]; then
  echo "找不到 $APP"
  find dist -maxdepth 3 -print
  exit 1
fi

echo
echo "Mac app output:"
echo "$(pwd)/$APP"

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ -d "VictorYoutubeDownloader.app" ]]; then
  open "VictorYoutubeDownloader.app"
  exit 0
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "找不到 Python 3。請先安裝：https://www.python.org/downloads/macos/ 或執行 brew install python"
  exit 1
fi

if [[ ! -x .venv/bin/python ]]; then
  echo "正在建立虛擬環境..."
  python3 -m venv .venv
fi

echo "正在確認相依套件..."
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt
exec .venv/bin/python app.py "$@"

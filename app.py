#!/usr/bin/env python3
"""YouTube downloader with a Qt desktop UI."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

IS_MACOS = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"


def app_data_dir() -> Path:
    if IS_MACOS:
        base = Path.home() / "Library" / "Application Support"
    elif IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    path = base / "VictorYoutubeDownloader"
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_yt_dlp_dir() -> Path:
    return app_data_dir() / "yt_dlp_pkg"


_user_ydl = user_yt_dlp_dir()
if _user_ydl.exists() and str(_user_ydl) not in sys.path:
    sys.path.insert(0, str(_user_ydl))

import yt_dlp
from PySide6.QtCore import QSettings, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

try:
    from yt_dlp.utils import DownloadCancelled
except Exception:  # noqa: BLE001
    class DownloadCancelled(Exception):
        pass

YOUTUBE_RE = re.compile(
    r"^(https?://)?(www\.)?(m\.)?(youtube\.com|youtu\.be|music\.youtube\.com)/",
    re.IGNORECASE,
)
YOUTUBE_URL_FIND_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:m\.)?(?:music\.)?(?:youtube\.com|youtu\.be)/[^\s<>\"'）】》」』]+",
    re.IGNORECASE,
)
VIDEO_ID_RE = re.compile(
    r"(?:youtu\.be/|(?:music\.)?youtube\.com/(?:watch\?(?:[^#\s]*&)?v=|embed/|shorts/|live/))([A-Za-z0-9_-]{11})",
    re.IGNORECASE,
)
PLAYLIST_RE = re.compile(
    r"(?:youtube\.com/playlist\?(?:[^#\s]*&)?list=)([A-Za-z0-9_-]+)",
    re.IGNORECASE,
)
GENERIC_URL_RE = re.compile(
    r"https?://[^\s<>\"'）】》」』]+",
    re.IGNORECASE,
)

VIDEO_QUALITIES = {
    "最佳畫質": None,
    "4K": 2160,
    "1440p": 1440,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
}

FORMATS = {
    "影片 MP4": {"kind": "video", "ext": "mp4"},
    "影片 MKV": {"kind": "video", "ext": "mkv"},
    "影片 WebM": {"kind": "video", "ext": "webm"},
    "音訊 MP3": {"kind": "audio", "codec": "mp3"},
    "音訊 M4A": {"kind": "audio", "codec": "m4a"},
    "音訊 Opus": {"kind": "audio", "codec": "opus"},
    "音訊 FLAC": {"kind": "audio", "codec": "flac", "quality": "0"},
    "音訊 WAV": {"kind": "audio", "codec": "wav", "quality": "0"},
}

AUDIO_BITRATES = {"128 kbps": "128", "192 kbps": "192", "320 kbps": "320"}

FILENAME_TEMPLATES = {
    "標題 [編號]": "%(title)s [%(id)s].%(ext)s",
    "日期 - 標題": "%(upload_date>%Y-%m-%d)s - %(title)s [%(id)s].%(ext)s",
    "頻道 - 標題": "%(uploader)s - %(title)s [%(id)s].%(ext)s",
    "僅標題": "%(title)s.%(ext)s",
}

RATE_LIMITS = {
    "不限速": None,
    "1 MB/s": 1_000_000,
    "2 MB/s": 2_000_000,
    "5 MB/s": 5_000_000,
    "10 MB/s": 10_000_000,
}

SUBTITLE_LANGS = {
    "中文（繁／簡）": ["zh-Hant", "zh-TW", "zh-Hans", "zh-CN", "zh"],
    "英文": ["en"],
    "中英": ["zh-Hant", "zh-TW", "zh-Hans", "zh-CN", "zh", "en"],
}

RETRY_CHOICES = {"不重試": 0, "1 次": 1, "2 次": 2, "3 次": 3}

DEFAULT_DIR = Path.home() / "Desktop"
SETTINGS_ORG = "Victor"
SETTINGS_APP = "YoutubeDownloader"
ARCHIVE_NAME = ".victor_yt_archive.txt"
PLAYLIST_CAP = 400
QUEUE_FILE = app_data_dir() / "queue.json"
HISTORY_FILE = app_data_dir() / "history.json"
ITEM_FORMATS = ["跟隨設定", *FORMATS]
ITEM_QUALITIES = ["跟隨設定", *VIDEO_QUALITIES]
CHANNEL_LIMITS = [5, 10, 20, 30, 50]
BATCH_PASTE_HINT = (
    "每行貼一個連結，然後按「加入清單」。\n"
    "\n"
    "單支會直接加入；播放清單會展開成多支。\n"
    "頻道頁（youtube.com/@名稱）只加入下面選的最新幾支。"
)
SPONSOR_CATEGORIES = ["sponsor", "selfpromo", "interaction", "intro", "outro", "preview"]
APP_VERSION = "1.4.1"
GITHUB_REPO = "victorsuen/VictorYoutubeDownloader"
GITHUB_RELEASES = f"https://github.com/{GITHUB_REPO}/releases/latest"

APP_STYLE = """
QMainWindow, QWidget {
    background: #e9e7e1;
    color: #111;
    font-size: 10.5pt;
}
QScrollArea#contentScroll {
    border: none;
    background: #e9e7e1;
}
QWidget#scrollContent {
    background: #e9e7e1;
}
QLabel#title {
    font-size: 20pt;
    font-weight: 700;
    color: #102a27;
    padding-bottom: 6px;
}
QLabel#muted { color: #52697a; padding: 2px 0 4px 0; }
QLabel#pathHint {
    color: #3f5b68;
    padding: 4px 0 8px 0;
}
QLabel#videoTitle {
    font-size: 12pt;
    font-weight: 700;
    color: #0d6f63;
}
QLabel#thumb {
    background: #ddd9cf;
    border-radius: 8px;
    padding: 4px;
}
QLabel#fieldLabel {
    color: #3f5b68;
    font-weight: 600;
    padding: 0;
}
QLabel#sectionLabel {
    font-size: 12pt;
    font-weight: 700;
    color: #102a27;
    padding: 4px 0 8px 0;
}
QFrame#panel {
    background: #f7f6f2;
    border: 1px solid #c4c1b8;
    border-radius: 12px;
}
QPushButton {
    min-height: 36px;
    min-width: 80px;
    padding: 8px 14px;
    border: 1px solid #9f9d96;
    border-radius: 8px;
    background: #f7f6f2;
}
QPushButton:hover { background: #ffffff; border-color: #128576; }
QPushButton:disabled { color: #8a8680; background: #eceae4; }
QPushButton#primary {
    background: #128576;
    color: #ffffff;
    border-color: #0d6f63;
    font-size: 12pt;
    font-weight: 700;
    min-height: 44px;
}
QPushButton#primary:hover { background: #0f9a88; }
QPushButton#primary:disabled { background: #9bbfb9; color: #f3f3f3; border-color: #9bbfb9; }
QPushButton#small {
    min-height: 32px;
    min-width: 64px;
    padding: 6px 12px;
}
QPushButton#danger {
    background: #c45c4a;
    color: #ffffff;
    border-color: #a34838;
    font-weight: 700;
}
QPushButton#danger:hover { background: #d46a58; }
QPushButton#danger:disabled { background: #d7b4ad; color: #f3f3f3; border-color: #d7b4ad; }
QLineEdit, QComboBox {
    min-height: 36px;
    padding-left: 12px;
    padding-right: 12px;
    border: 1px solid #aaa69d;
    border-radius: 8px;
    background: #ffffff;
    selection-background-color: #128576;
    placeholder-text-color: rgba(82, 105, 122, 150);
}
QLineEdit:disabled, QComboBox:disabled {
    background: #efece6;
    color: #666;
}
QComboBox::drop-down { border: none; width: 28px; }
QProgressBar {
    border: 1px solid #c4c1b8;
    border-radius: 8px;
    background: #f4f2ec;
    text-align: center;
    min-height: 22px;
    color: #102a27;
    font-family: "Microsoft JhengHei UI";
    font-size: 10pt;
}
QProgressBar::chunk {
    background: #128576;
    border-radius: 7px;
}
QCheckBox { spacing: 10px; min-height: 28px; padding: 6px 2px; }
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1px solid #9f9d96;
    border-radius: 4px;
    background: #ffffff;
}
QCheckBox::indicator:checked {
    background: #128576;
    border-color: #0d6f63;
}
QScrollBar:vertical {
    width: 12px;
    background: #e9e7e1;
    margin: 4px 2px 4px 2px;
    border: none;
}
QScrollBar::handle:vertical {
    background: #c4c1b8;
    min-height: 32px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover { background: #128576; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QTabWidget::pane {
    border: 1px solid #c4c1b8;
    border-radius: 10px;
    background: #f4f2ec;
    top: -1px;
}
QTabBar::tab {
    background: #ddd9cf;
    color: #222;
    border: 1px solid #b7b3a8;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    min-width: 110px;
    min-height: 32px;
    padding: 8px 16px;
    margin-right: 4px;
}
QTabBar::tab:selected {
    background: #ffffff;
    color: #0d6f63;
    font-weight: 700;
    border-color: #128576;
}
QTabBar::tab:hover { background: #f7f6f2; }
QSplitter::handle {
    background: #d5d1c8;
    width: 8px;
}
QSplitter::handle:hover { background: #128576; }
QTextEdit {
    border: 1px solid #aaa69d;
    border-radius: 8px;
    background: #ffffff;
    color: #111;
    padding: 8px;
    selection-background-color: #128576;
    placeholder-text-color: rgba(82, 105, 122, 150);
}
QListWidget {
    background: #f4f2ec;
    border: none;
    outline: none;
}
QListWidget QComboBox {
    min-height: 30px;
}
QListWidget QPushButton#small {
    min-height: 28px;
    min-width: 52px;
}
QTableWidget {
    background: #ffffff;
    border: 1px solid #c4c1b8;
    border-radius: 8px;
    gridline-color: #e4e0d8;
}
QHeaderView::section {
    background: #ddd9cf;
    padding: 8px;
    border: none;
    font-weight: 700;
}
"""

DARK_STYLE = """
QMainWindow, QWidget {
    background: #1c2424;
    color: #e8eeec;
    font-size: 10.5pt;
}
QScrollArea#contentScroll {
    border: none;
    background: #1c2424;
}
QWidget#scrollContent {
    background: #1c2424;
}
QLabel#title {
    font-size: 20pt;
    font-weight: 700;
    color: #d7f3ee;
    padding-bottom: 6px;
}
QLabel#muted { color: #8aa39c; padding: 2px 0 4px 0; }
QLabel#pathHint {
    color: #9bb8b1;
    padding: 4px 0 8px 0;
}
QLabel#videoTitle {
    font-size: 12pt;
    font-weight: 700;
    color: #4fd1c5;
}
QLabel#thumb {
    background: #2a3534;
    border-radius: 8px;
    padding: 4px;
}
QLabel#fieldLabel {
    color: #9bb8b1;
    font-weight: 600;
    padding: 0;
}
QLabel#sectionLabel {
    font-size: 12pt;
    font-weight: 700;
    color: #d7f3ee;
    padding: 4px 0 8px 0;
}
QFrame#panel {
    background: #24302f;
    border: 1px solid #3b4b49;
    border-radius: 12px;
}
QPushButton {
    min-height: 36px;
    min-width: 80px;
    padding: 8px 14px;
    border: 1px solid #4a5e5b;
    border-radius: 8px;
    background: #2a3534;
    color: #e8eeec;
}
QPushButton:hover { background: #314240; border-color: #128576; }
QPushButton:disabled { color: #6f817d; background: #222c2b; }
QPushButton#primary {
    background: #128576;
    color: #ffffff;
    border-color: #0d6f63;
    font-size: 12pt;
    font-weight: 700;
    min-height: 44px;
}
QPushButton#primary:hover { background: #0f9a88; }
QPushButton#primary:disabled { background: #3d5f5a; color: #c5d4d1; border-color: #3d5f5a; }
QPushButton#small {
    min-height: 32px;
    min-width: 64px;
    padding: 6px 12px;
}
QPushButton#danger {
    background: #c45c4a;
    color: #ffffff;
    border-color: #a34838;
    font-weight: 700;
}
QPushButton#danger:hover { background: #d46a58; }
QPushButton#danger:disabled { background: #5a3a34; color: #cbb; border-color: #5a3a34; }
QLineEdit, QComboBox {
    min-height: 36px;
    padding-left: 12px;
    padding-right: 12px;
    border: 1px solid #4a5e5b;
    border-radius: 8px;
    background: #1a2221;
    color: #e8eeec;
    selection-background-color: #128576;
    placeholder-text-color: rgba(138, 163, 156, 160);
}
QLineEdit:disabled, QComboBox:disabled {
    background: #222c2b;
    color: #7a8d89;
}
QComboBox::drop-down { border: none; width: 28px; }
QProgressBar {
    border: 1px solid #3b4b49;
    border-radius: 8px;
    background: #1a2221;
    text-align: center;
    min-height: 22px;
    color: #e8eeec;
    font-family: "Microsoft JhengHei UI";
    font-size: 10pt;
}
QProgressBar::chunk {
    background: #128576;
    border-radius: 7px;
}
QCheckBox { spacing: 10px; min-height: 28px; padding: 6px 2px; color: #e8eeec; }
QTabWidget::pane {
    border: 1px solid #3b4b49;
    border-radius: 8px;
    background: #1c2424;
}
QTabBar::tab {
    background: #24302f;
    color: #c5d4d1;
    padding: 8px 16px;
    border: 1px solid #3b4b49;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}
QTabBar::tab:selected { background: #128576; color: #ffffff; }
QSplitter::handle {
    background: #2a3534;
    width: 8px;
}
QSplitter::handle:hover { background: #128576; }
QTextEdit {
    border: 1px solid #4a5e5b;
    border-radius: 8px;
    background: #1a2221;
    color: #e8eeec;
    padding: 8px;
    selection-background-color: #128576;
    placeholder-text-color: rgba(138, 163, 156, 160);
}
QListWidget {
    background: #1a2221;
    border: none;
    outline: none;
    color: #e8eeec;
}
QListWidget QComboBox {
    min-height: 30px;
}
QListWidget QPushButton#small {
    min-height: 28px;
    min-width: 52px;
}
QTableWidget {
    background: #1a2221;
    color: #e8eeec;
    border: 1px solid #3b4b49;
    border-radius: 8px;
    gridline-color: #2a3534;
}
QHeaderView::section {
    background: #2a3534;
    color: #e8eeec;
    padding: 8px;
    border: none;
    font-weight: 700;
}
"""


def ui_font_family() -> str:
    if IS_MACOS:
        return "PingFang TC"
    if IS_WINDOWS:
        return "Microsoft JhengHei UI"
    return "Noto Sans CJK TC"


def ui_stylesheet(dark: bool = False) -> str:
    css = DARK_STYLE if dark else APP_STYLE
    return css.replace("Microsoft JhengHei UI", ui_font_family())


def cookie_mode_choices() -> list[str]:
    if IS_MACOS:
        return ["不使用", "Chrome", "Safari", "Firefox", "Edge", "cookies.txt"]
    return ["不使用", "Chrome", "Edge", "Firefox", "cookies.txt"]


def default_video_dir() -> Path:
    return Path.home() / ("Movies" if IS_MACOS else "Videos")


def ffmpeg_help_text() -> str:
    if IS_MACOS:
        how = "可用 Terminal 安裝：\nbrew install ffmpeg"
    elif IS_WINDOWS:
        how = "可用 PowerShell 安裝：\nwinget install Gyan.FFmpeg"
    else:
        how = "請用套件管理員安裝 ffmpeg，例如：\nsudo apt install ffmpeg"
    return (
        "合併影片或轉成 MP3 / M4A / Opus / FLAC / WAV 需要 ffmpeg。\n\n"
        "請先安裝並加入 PATH，然後重新開啟本程式。\n"
        + how
    )


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        if IS_MACOS:
            return Path(sys.executable).resolve().parent.parent / "Resources"
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def ffmpeg_location() -> str | None:
    names = ("ffmpeg.exe", "ffmpeg")
    folders = [app_dir(), app_dir() / "_internal"]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        folders.append(Path(meipass))
    if IS_MACOS:
        folders.extend(
            (
                Path("/opt/homebrew/bin"),
                Path("/usr/local/bin"),
                Path("/opt/local/bin"),
                Path("/usr/bin"),
            )
        )
        if getattr(sys, "frozen", False):
            folders.append(Path(sys.executable).resolve().parent)
    for folder in folders:
        for name in names:
            if (folder / name).exists():
                return str(folder)
    from shutil import which

    found = which("ffmpeg")
    return str(Path(found).parent) if found else None


def open_output_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def clean_ytdlp_error(exc: Exception) -> str:
    text = str(exc).strip()
    text = re.sub(r"^ERROR:\s*", "", text)
    return text or "無法下載這支影片"


def youtube_video_id(url: str) -> str | None:
    match = VIDEO_ID_RE.search(url)
    return match.group(1) if match else None


def is_channel_url(url: str) -> bool:
    lower = url.lower()
    if "playlist?" in lower:
        return False
    return any(part in lower for part in ("/@", "/channel/", "/c/", "/user/"))


def channel_videos_url(url: str) -> str:
    cleaned = url.split("?")[0].rstrip("/")
    if cleaned.lower().endswith(("/videos", "/streams", "/shorts")):
        return cleaned
    return f"{cleaned}/videos"


def format_duration(duration) -> str:
    if not isinstance(duration, (int, float)) or duration <= 0:
        return ""
    total = int(duration)
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def video_format_string(quality: str, prefer_h264: bool, container: str = "mp4") -> str:
    height = VIDEO_QUALITIES.get(quality)
    bound = f"[height<={height}]" if height else ""
    if container == "webm":
        if height:
            return (
                f"bv*[vcodec^=vp9]{bound}+ba[acodec=opus]/"
                f"bv*[vcodec^=av01]{bound}+ba/"
                f"bv*{bound}+ba/b{bound}/b"
            )
        return "bv*[vcodec^=vp9]+ba[acodec=opus]/bv*[vcodec^=av01]+ba/bv*+ba/b"
    use_h264 = prefer_h264 and container in {"mp4", "mkv"}
    if use_h264:
        if height:
            return (
                f"bv*[vcodec^=avc1]{bound}+ba[ext=m4a]/"
                f"bv*[vcodec^=avc1]{bound}+ba/"
                f"b[vcodec^=avc1]{bound}/"
                f"bv*{bound}+ba/b{bound}/b"
            )
        return "bv*[vcodec^=avc1]+ba[ext=m4a]/bv*[vcodec^=avc1]+ba/b[vcodec^=avc1]/bv*+ba/b"
    if height:
        return f"bv*{bound}+ba/b{bound}/b"
    return "bv*+ba/b"


def format_allows_h264(label: str) -> bool:
    return FORMATS.get(label, {}).get("ext") in {"mp4", "mkv"}


def format_allows_bitrate(label: str) -> bool:
    selected = FORMATS.get(label) or {}
    return selected.get("kind") == "audio" and selected.get("codec") not in {"wav", "flac"}


def approx_filesize_text(info: dict | None) -> str:
    if not info:
        return ""
    total = 0
    for fmt in info.get("requested_formats") or []:
        total += fmt.get("filesize") or fmt.get("filesize_approx") or 0
    if not total:
        total = info.get("filesize") or info.get("filesize_approx") or 0
    if not total:
        tbr = info.get("tbr")
        duration = info.get("duration")
        if isinstance(tbr, (int, float)) and isinstance(duration, (int, float)) and tbr > 0 and duration > 0:
            total = tbr * 1000 / 8 * duration
    if not total:
        return ""
    mb = total / (1024 * 1024)
    if mb >= 950:
        return f"約 {mb / 1024:.1f} GB"
    if mb >= 10:
        return f"約 {mb:.0f} MB"
    return f"約 {mb:.1f} MB"


def live_status_text(info: dict | None) -> str:
    if not info:
        return ""
    if info.get("is_live"):
        return "直播中"
    if info.get("live_status") == "is_upcoming":
        return "即將首播／直播"
    return ""


def media_extra(info: dict | None) -> str:
    parts = [part for part in (format_duration((info or {}).get("duration")), approx_filesize_text(info), live_status_text(info)) if part]
    return "  ·  ".join(parts)


def thumb_url_from_info(info: dict | None) -> str:
    if not info:
        return ""
    thumbs = [item for item in (info.get("thumbnails") or []) if item.get("url")]
    if thumbs:
        thumbs = sorted(thumbs, key=lambda item: abs(int(item.get("width") or 320) - 480))
        return str(thumbs[0]["url"])
    return str(info.get("thumbnail") or "")


def http_bytes(url: str, timeout: int = 20) -> bytes:
    req = Request(url, headers={"User-Agent": "VictorYoutubeDownloader"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_app_version(tag: str) -> tuple[int, int, int]:
    text = str(tag).strip().lstrip("vV")
    parts: list[int] = []
    for piece in text.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return parts[0], parts[1], parts[2]


def info_extract_opts(options: dict | None = None, auth_opts: dict | None = None) -> dict:
    options = options or {}
    selected = FORMATS.get(options.get("file_format") or "影片 MP4", FORMATS["影片 MP4"])
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        **youtube_compat_opts(),
        **(auth_opts or {}),
    }
    ffmpeg_dir = ffmpeg_location()
    if ffmpeg_dir:
        opts["ffmpeg_location"] = ffmpeg_dir
    if selected["kind"] == "audio":
        opts["format"] = "bestaudio/best"
    else:
        opts["format"] = video_format_string(
            options.get("quality") or "1080p",
            bool(options.get("prefer_h264", True)),
            selected.get("ext") or "mp4",
        )
    return opts


def result_filepath(info: dict | None, ydl, save_path: Path) -> str:
    if not info:
        return str(save_path)
    requested = info.get("requested_downloads") or []
    if requested and requested[0].get("filepath"):
        return str(requested[0]["filepath"])
    path = info.get("filepath") or info.get("_filename") or info.get("filename")
    if path:
        return str(path)
    try:
        return str(ydl.prepare_filename(info))
    except Exception:
        return str(save_path)


def ffmpeg_missing_box(parent) -> None:
    QMessageBox.warning(parent, "找不到 ffmpeg", ffmpeg_help_text())


def load_json_list(path: Path) -> list:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def save_json_list(path: Path, items: list) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def make_app_icon() -> QIcon:
    for candidate in (
        app_dir() / "app.ico",
        app_dir() / "app-icon.png",
        Path(__file__).resolve().parent / "app.ico",
        Path(__file__).resolve().parent / "app-icon.png",
        Path(str(getattr(sys, "_MEIPASS", "") or "")) / "app.ico",
    ):
        if candidate.exists():
            return QIcon(str(candidate))
    pix = QPixmap(64, 64)
    pix.fill(QColor("#128576"))
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor("#ffffff"))
    font = QFont(ui_font_family(), 28, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "Y")
    painter.end()
    return QIcon(pix)


def open_local_path(path: str | Path) -> None:
    target = Path(path)
    if target.is_file():
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
        return
    folder = target if target.is_dir() else target.parent
    if folder.exists():
        open_output_folder(folder)


def ytdlp_version() -> str:
    try:
        from yt_dlp.version import __version__

        return str(__version__)
    except Exception:
        return "未知"


def is_playlist_url(url: str) -> bool:
    match = PLAYLIST_RE.search(url)
    if not match:
        return False
    list_id = match.group(1)
    return not list_id.startswith(("RD", "UL", "UU"))


def parse_youtube_urls(text: str) -> list[str]:
    found: list[str] = []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    for match in YOUTUBE_URL_FIND_RE.finditer(text):
        url = match.group(0).rstrip(".,);]）】》」』")
        if not url.lower().startswith("http"):
            url = "https://" + url
        if is_playlist_url(url):
            key = url.lower()
            if key in seen_urls:
                continue
            seen_urls.add(key)
            found.append(url)
            continue
        video_id = youtube_video_id(url)
        if video_id:
            if video_id in seen_ids:
                continue
            seen_ids.add(video_id)
            found.append(f"https://www.youtube.com/watch?v={video_id}")
            continue
        key = url.lower()
        if key in seen_urls:
            continue
        seen_urls.add(key)
        found.append(url)
    return found


def parse_media_urls(text: str) -> list[str]:
    found = parse_youtube_urls(text)
    seen = {item.lower() for item in found}
    for match in GENERIC_URL_RE.finditer(text):
        url = match.group(0).rstrip(".,);]）】》」』")
        if YOUTUBE_RE.search(url):
            continue
        key = url.lower()
        if key in seen:
            continue
        seen.add(key)
        found.append(url)
    return found


def is_download_url(url: str) -> bool:
    text = url.strip()
    if not text:
        return False
    if YOUTUBE_RE.search(text):
        return True
    return bool(re.match(r"https?://", text, re.IGNORECASE))


def format_eta(eta) -> str:
    if not isinstance(eta, (int, float)) or eta < 0:
        return ""
    total = int(eta)
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours:
        return f"剩餘 {hours}:{minutes:02d}:{seconds:02d}"
    return f"剩餘 {minutes}:{seconds:02d}"


def parse_timestamp(text: str) -> str | None:
    raw = text.strip()
    if not raw:
        return None
    if re.fullmatch(r"\d+", raw):
        total = int(raw)
        hours, rem = divmod(total, 3600)
        minutes, seconds = divmod(rem, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    if re.fullmatch(r"\d{1,2}:\d{1,2}", raw):
        minutes, seconds = (int(part) for part in raw.split(":"))
        return f"00:{minutes:02d}:{seconds:02d}"
    if re.fullmatch(r"\d{1,2}:\d{1,2}:\d{1,2}", raw):
        hours, minutes, seconds = (int(part) for part in raw.split(":"))
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return None


def clip_section(start_text: str, end_text: str) -> str | None:
    start = parse_timestamp(start_text)
    end = parse_timestamp(end_text)
    if not start and not end:
        return None
    return f"*{start or '00:00:00'}-{end or 'inf'}"


def youtube_compat_opts() -> dict:
    from shutil import which

    opts: dict = {
        "extractor_args": {
            "youtube": {
                "player_client": ["android", "ios", "web"],
            }
        }
    }
    runtimes = {}
    deno = which("deno")
    if deno:
        runtimes["deno"] = {"path": deno}
    node = which("node")
    if node:
        runtimes["node"] = {"path": node}
    if runtimes:
        opts["js_runtimes"] = runtimes
    return opts


def is_permanent_error(message: str) -> bool:
    lower = message.lower()
    return any(
        token in lower
        for token in (
            "not available",
            "private video",
            "drm protected",
            "has been removed",
            "copyright",
            "terminated",
        )
    )


def archive_has(archive_path: Path, video_id: str | None) -> bool:
    if not video_id or not archive_path.exists():
        return False
    marker = f"youtube {video_id}".lower()
    try:
        for line in archive_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.strip().lower() == marker:
                return True
    except OSError:
        return False
    return False


def build_ydl_opts(save_path: Path, options: dict, progress_hook=None) -> dict:
    selected = FORMATS[options["file_format"]]
    template = FILENAME_TEMPLATES.get(options.get("filename_template") or "", FILENAME_TEMPLATES["標題 [編號]"])
    default_out = str(save_path / template)
    opts: dict = {
        "outtmpl": default_out,
        "noplaylist": True,
        "windowsfilenames": True,
        "noprogress": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "continuedl": True,
    }
    opts.update(youtube_compat_opts())
    ffmpeg_dir = ffmpeg_location()
    if ffmpeg_dir:
        opts["ffmpeg_location"] = ffmpeg_dir
    if progress_hook:
        opts["progress_hooks"] = [progress_hook]
        opts["postprocessor_hooks"] = [progress_hook]
    rate = RATE_LIMITS.get(options.get("rate_limit") or "不限速")
    if rate:
        opts["ratelimit"] = rate
    if options.get("skip_downloaded"):
        opts["download_archive"] = str(save_path / ARCHIVE_NAME)
    opts.update(options.get("auth_opts") or {})
    if options.get("force_ipv4"):
        opts["source_address"] = "0.0.0.0"
    proxy = (options.get("proxy") or "").strip()
    if proxy:
        opts["proxy"] = proxy
    if options.get("write_description"):
        opts["writedescription"] = True
    if options.get("wait_live"):
        opts["wait_for_video"] = (5, 21600)
        opts["live_from_start"] = True
    section = options.get("clip_section")
    if section:
        opts["download_sections"] = [section]
        opts["force_keyframes_at_cuts"] = True
    post: list[dict] = []
    write_thumb = bool(options.get("write_thumbnail") or options.get("embed_metadata"))
    if write_thumb:
        opts["writethumbnail"] = True
        post.append({"key": "FFmpegThumbnailsConvertor", "format": "jpg"})
    if selected["kind"] == "audio":
        opts["format"] = "bestaudio/best"
        quality = selected.get("quality") or AUDIO_BITRATES.get(options.get("audio_bitrate") or "192 kbps", "192")
        post.append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": selected["codec"],
                "preferredquality": quality,
            }
        )
    else:
        opts["format"] = video_format_string(
            options.get("quality") or "1080p",
            bool(options.get("prefer_h264", True)),
            selected.get("ext") or "mp4",
        )
        opts["merge_output_format"] = selected.get("ext") or "mp4"
    if options.get("write_subtitles"):
        opts["writesubtitles"] = True
        opts["writeautomaticsub"] = True
        opts["subtitleslangs"] = SUBTITLE_LANGS.get(options.get("subtitle_lang") or "中英", SUBTITLE_LANGS["中英"])
        opts["subtitlesformat"] = "srt"
        if selected["kind"] == "video":
            post.append({"key": "FFmpegEmbedSubtitle"})
    if options.get("sponsorblock"):
        post.append({"key": "SponsorBlock", "categories": list(SPONSOR_CATEGORIES)})
        post.append({"key": "ModifyChapters", "remove_sponsor_segments": list(SPONSOR_CATEGORIES)})
    if options.get("split_chapters"):
        opts["split_chapters"] = True
        opts["outtmpl"] = {
            "default": default_out,
            "chapter": str(save_path / "%(title)s - %(section_number)02d %(section_title)s [%(id)s].%(ext)s"),
        }
        post.append({"key": "FFmpegSplitChapters"})
    if post:
        opts["postprocessors"] = post
    return opts


class DownloadWorker(QThread):
    progress = Signal(float, str)
    succeeded = Signal(str, str, str)
    failed = Signal(str)
    skipped = Signal(str)
    cancelled = Signal()
    paused = Signal()

    def __init__(self, url: str, save_path: Path, options: dict) -> None:
        super().__init__()
        self.url = url
        self.save_path = save_path
        self.options = options
        self._cancel = False
        self._pause = False

    def cancel(self) -> None:
        self._pause = False
        self._cancel = True

    def pause(self) -> None:
        self._pause = True
        self._cancel = True

    def run(self) -> None:
        video_id = youtube_video_id(self.url)
        archive_path = self.save_path / ARCHIVE_NAME
        if self.options.get("skip_downloaded") and archive_has(archive_path, video_id):
            self.skipped.emit("已下載過，已跳過")
            return
        attempts = max(1, int(self.options.get("retries") or 0) + 1)
        last_error = "下載失敗"
        for attempt in range(attempts):
            if self._pause:
                self.paused.emit()
                return
            if self._cancel:
                self.cancelled.emit()
                return
            try:
                if self.options.get("wait_live"):
                    self.progress.emit(0, "若是直播／首播，會等待開始後錄製…")
                opts = build_ydl_opts(self.save_path, self.options, self._on_progress)
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(self.url, download=True)
                if self._pause:
                    self.paused.emit()
                    return
                if self._cancel:
                    self.cancelled.emit()
                    return
                title = (info or {}).get("title") or "影片"
                filepath = result_filepath(info, ydl, self.save_path)
                self.succeeded.emit(title, str(self.save_path), filepath)
                return
            except DownloadCancelled:
                if self._pause:
                    self.paused.emit()
                else:
                    self.cancelled.emit()
                return
            except yt_dlp.utils.DownloadError as exc:
                last_error = clean_ytdlp_error(exc)
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
            if is_permanent_error(last_error):
                break
            if attempt + 1 < attempts and not self._cancel:
                self.progress.emit(0, f"失敗，重試 {attempt + 2}/{attempts}…")
                self.msleep(900)
        if self._pause:
            self.paused.emit()
        elif self._cancel:
            self.cancelled.emit()
        else:
            self.failed.emit(last_error)

    def _on_progress(self, data: dict) -> None:
        if self._cancel or self._pause:
            raise DownloadCancelled("已停止")
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            done = data.get("downloaded_bytes") or 0
            percent = (done / total * 100) if total else 0
            speed = data.get("speed")
            speed_text = f"  {speed / 1024 / 1024:.1f} MB/s" if speed else ""
            eta = format_eta(data.get("eta"))
            eta_text = f"  {eta}" if eta else ""
            filename = Path(str(data.get("filename") or "")).name
            self.progress.emit(percent, f"下載中 {percent:.0f}%{speed_text}{eta_text}  {filename}")
        elif status == "finished":
            self.progress.emit(100, "正在處理檔案（合併影片／音訊）…")
        elif status == "processing":
            self.progress.emit(100, "正在轉換格式…")


class TitleInfoWorker(QThread):
    ready = Signal(str, str, str)
    finished_ok = Signal()

    def __init__(self, url: str, auth_opts: dict | None = None, options: dict | None = None) -> None:
        super().__init__()
        self.url = url
        self.auth_opts = auth_opts or {}
        self.options = options or {}

    def run(self) -> None:
        try:
            opts = info_extract_opts(self.options, self.auth_opts)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(self.url, download=False)
            title = (info or {}).get("title") or ""
            self.ready.emit(self.url, title, media_extra(info))
        except Exception:
            self.ready.emit(self.url, "", "")
        self.finished_ok.emit()


class UpdateYtDlpWorker(QThread):
    status = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def run(self) -> None:
        try:
            target = user_yt_dlp_dir()
            target.mkdir(parents=True, exist_ok=True)
            self.status.emit("正在查詢最新 yt-dlp…")
            req = Request("https://pypi.org/pypi/yt-dlp/json", headers={"User-Agent": "VictorYoutubeDownloader"})
            with urlopen(req, timeout=30) as resp:
                meta = json.loads(resp.read().decode())
            version = meta["info"]["version"]
            wheels = [
                item["url"]
                for item in meta["urls"]
                if item.get("packagetype") == "bdist_wheel" and str(item.get("filename", "")).endswith("-py3-none-any.whl")
            ]
            if not wheels:
                raise RuntimeError("找不到 yt-dlp 安裝檔")
            self.status.emit(f"正在下載 yt-dlp {version}…")
            with urlopen(Request(wheels[0], headers={"User-Agent": "VictorYoutubeDownloader"}), timeout=90) as resp:
                data = resp.read()
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for name in archive.namelist():
                    if name.startswith(("yt_dlp/", "yt_dlp-")):
                        archive.extract(name, target)
            self.finished_ok.emit(version)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class CheckAppUpdateWorker(QThread):
    newer = Signal(str, str)
    up_to_date = Signal()
    failed = Signal(str)

    def run(self) -> None:
        try:
            url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
            data = json.loads(http_bytes(url, timeout=20).decode())
            tag = str(data.get("tag_name") or "").strip()
            html = str(data.get("html_url") or GITHUB_RELEASES)
            if not tag:
                raise RuntimeError("找不到版本資訊")
            if parse_app_version(tag) > parse_app_version(APP_VERSION):
                self.newer.emit(tag.lstrip("vV"), html)
            else:
                self.up_to_date.emit()
        except Exception as extra:  # noqa: BLE001
            self.failed.emit(str(extra))


class PreviewWorker(QThread):
    ready = Signal(str, bytes)
    failed = Signal()

    def __init__(self, url: str, auth_opts: dict | None = None, options: dict | None = None) -> None:
        super().__init__()
        self.url = url
        self.auth_opts = auth_opts or {}
        self.options = options or {}

    def run(self) -> None:
        try:
            opts = info_extract_opts(self.options, self.auth_opts)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(self.url, download=False)
            title = (info or {}).get("title") or ""
            extra = media_extra(info)
            line = f"{title}  ·  {extra}" if title and extra else title
            image = b""
            thumb = thumb_url_from_info(info)
            if thumb:
                try:
                    image = http_bytes(thumb, timeout=15)
                except Exception:
                    image = b""
            if line:
                self.ready.emit(line, image)
            else:
                self.failed.emit()
        except Exception:
            self.failed.emit()


class ResolveListWorker(QThread):
    item_ready = Signal(str, str, str)
    status = Signal(str)
    failed = Signal(str)
    finished_ok = Signal(int)

    def __init__(self, urls: list[str], auth_opts: dict | None = None, limit: int = 0) -> None:
        super().__init__()
        self.urls = urls
        self.auth_opts = auth_opts or {}
        self.limit = limit

    def run(self) -> None:
        added = 0
        try:
            for url in self.urls:
                if is_channel_url(url):
                    self.status.emit("正在讀取頻道最新影片…")
                    added += self._expand_playlist(channel_videos_url(url), self.limit or 10)
                elif is_playlist_url(url):
                    self.status.emit("正在讀取清單…")
                    added += self._expand_playlist(url, PLAYLIST_CAP)
                else:
                    self.item_ready.emit(url, "", "")
                    added += 1
            self.finished_ok.emit(added)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def _expand_playlist(self, url: str, cap: int | None = None) -> int:
        cap = cap or self.limit or PLAYLIST_CAP
        opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": True,
            "noplaylist": False,
            "skip_download": True,
            "playlistend": cap,
            **youtube_compat_opts(),
            **self.auth_opts,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        entries = list((info or {}).get("entries") or [])
        if not entries:
            info = info or {}
            self.item_ready.emit(url, info.get("title") or "", format_duration(info.get("duration")))
            return 1
        count = 0
        for entry in entries[:cap]:
            if not entry:
                continue
            video_id = entry.get("id")
            entry_url = entry.get("url") or entry.get("webpage_url") or ""
            if video_id and len(str(video_id)) == 11:
                entry_url = f"https://www.youtube.com/watch?v={video_id}"
            elif entry_url and not str(entry_url).startswith("http"):
                entry_url = f"https://www.youtube.com/watch?v={entry_url}"
            if not entry_url:
                continue
            self.item_ready.emit(
                entry_url,
                entry.get("title") or "",
                format_duration(entry.get("duration")),
            )
            count += 1
        return count


class BatchUrlEdit(QTextEdit):
    urls_extracted = Signal(int)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        text = source.text() if source is not None else ""
        urls = parse_media_urls(text)
        if urls:
            existing = parse_media_urls(self.toPlainText())
            merged = parse_media_urls("\n".join(existing + urls))
            self.setPlainText("\n".join(merged))
            self.urls_extracted.emit(len(merged))
            return
        super().insertFromMimeData(source)


class BatchItemRow(QFrame):
    remove_clicked = Signal(object)
    skip_clicked = Signal(object)
    retry_clicked = Signal(object)
    pause_clicked = Signal(object)
    open_clicked = Signal(object)
    changed = Signal(object)

    def __init__(
        self,
        index: int,
        url: str,
        title: str = "",
        duration: str = "",
        item_format: str = "跟隨設定",
        item_quality: str = "跟隨設定",
    ) -> None:
        super().__init__()
        self.index = index
        self.url = url
        self.video_id = youtube_video_id(url)
        self.title = title or url
        self.duration = duration or ""
        self.output_path = ""
        self.state = "waiting"
        self.setObjectName("batchItem")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        head = QHBoxLayout()
        self.title_label = QLabel(self._title_text())
        self.title_label.setWordWrap(True)
        self.title_label.setObjectName("fieldLabel")
        head.addWidget(self.title_label, 1)
        self.open_btn = QPushButton("打開")
        self.open_btn.setObjectName("small")
        self.open_btn.clicked.connect(lambda: self.open_clicked.emit(self))
        self.open_btn.hide()
        head.addWidget(self.open_btn)
        self.remove_btn = QPushButton("移走")
        self.remove_btn.setObjectName("small")
        self.remove_btn.clicked.connect(lambda: self.remove_clicked.emit(self))
        head.addWidget(self.remove_btn)
        self.skip_btn = QPushButton("跳過")
        self.skip_btn.setObjectName("small")
        self.skip_btn.clicked.connect(lambda: self.skip_clicked.emit(self))
        self.skip_btn.hide()
        head.addWidget(self.skip_btn)
        self.pause_btn = QPushButton("暫停")
        self.pause_btn.setObjectName("small")
        self.pause_btn.clicked.connect(lambda: self.pause_clicked.emit(self))
        self.pause_btn.hide()
        head.addWidget(self.pause_btn)
        self.retry_btn = QPushButton("重試")
        self.retry_btn.setObjectName("small")
        self.retry_btn.clicked.connect(lambda: self.retry_clicked.emit(self))
        self.retry_btn.hide()
        head.addWidget(self.retry_btn)
        layout.addLayout(head)

        override = QHBoxLayout()
        override.setSpacing(12)
        self.format_combo = QComboBox()
        self.format_combo.addItems(ITEM_FORMATS)
        if item_format in ITEM_FORMATS:
            self.format_combo.setCurrentText(item_format)
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(ITEM_QUALITIES)
        if item_quality in ITEM_QUALITIES:
            self.quality_combo.setCurrentText(item_quality)
        self.format_combo.currentTextChanged.connect(self._on_item_format_changed)
        self.quality_combo.currentTextChanged.connect(lambda _text: self.changed.emit(self))
        override.addWidget(self.format_combo, 1)
        override.addWidget(self.quality_combo, 1)
        layout.addLayout(override)
        self._on_item_format_changed(self.format_combo.currentText())

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        self.progress.setFormat("等待中")
        self.progress.setMinimumHeight(22)
        layout.addWidget(self.progress)
        self.status = QLabel("已加入清單")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(320, 168)

    def _title_text(self) -> str:
        extra = f"  ·  {self.duration}" if self.duration else ""
        return f"{self.index + 1}. {self.title}{extra}"

    def set_index(self, index: int) -> None:
        self.index = index
        self.title_label.setText(self._title_text())

    def set_title(self, title: str) -> None:
        if title:
            self.title = title
            self.title_label.setText(self._title_text())

    def set_duration(self, duration: str) -> None:
        if duration:
            self.duration = duration
            self.title_label.setText(self._title_text())

    def item_format(self) -> str | None:
        text = self.format_combo.currentText()
        return None if text == "跟隨設定" else text

    def item_quality(self) -> str | None:
        text = self.quality_combo.currentText()
        return None if text == "跟隨設定" else text

    def _on_item_format_changed(self, text: str = "") -> None:
        chosen = text or self.format_combo.currentText()
        if chosen == "跟隨設定":
            self.quality_combo.setEnabled(True)
        else:
            kind = FORMATS.get(chosen, {}).get("kind")
            self.quality_combo.setEnabled(kind == "video")
        self.changed.emit(self)

    def to_dict(self) -> dict:
        state = "waiting" if self.state == "running" else self.state
        title = "" if self.title == self.url else self.title
        return {
            "url": self.url,
            "title": title,
            "duration": self.duration,
            "format": self.format_combo.currentText(),
            "quality": self.quality_combo.currentText(),
            "state": state,
            "output_path": self.output_path,
        }

    def set_waiting(self, message: str = "已加入清單") -> None:
        self.state = "waiting"
        self.progress.setValue(0)
        self.progress.setFormat("等待中")
        self.status.setText(message)
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.pause_btn.hide()
        self.retry_btn.hide()
        self.retry_btn.setText("重試")
        if self.output_path:
            self.open_btn.show()
        else:
            self.open_btn.hide()

    def set_running(self) -> None:
        self.state = "running"
        self.progress.setValue(0)
        self.progress.setFormat("0%")
        self.status.setText("正在讀取影片資訊…")
        self.remove_btn.setEnabled(False)
        self.skip_btn.show()
        self.pause_btn.show()
        self.retry_btn.hide()
        self.open_btn.hide()

    def set_progress(self, percent: float, message: str) -> None:
        value = max(0, min(100, int(percent)))
        self.progress.setValue(value)
        self.progress.setFormat(f"{value}%")
        self.status.setText(message)

    def set_success(self, title: str, filepath: str = "") -> None:
        self.state = "success"
        self.set_title(title)
        if filepath:
            self.output_path = filepath
        self.progress.setValue(100)
        self.progress.setFormat("100%")
        self.status.setText("下載完成，可按打開")
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.pause_btn.hide()
        self.retry_btn.hide()
        self.retry_btn.setText("重試")
        if self.output_path:
            self.open_btn.show()

    def set_failed(self, message: str) -> None:
        self.state = "failed"
        self.progress.setValue(0)
        self.progress.setFormat("失敗")
        self.status.setText(message)
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.pause_btn.hide()
        self.retry_btn.show()
        self.retry_btn.setText("重試")

    def set_skipped(self, message: str) -> None:
        self.state = "skipped"
        self.progress.setValue(100)
        self.progress.setFormat("跳過")
        self.status.setText(message)
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.pause_btn.hide()
        self.retry_btn.show()
        self.retry_btn.setText("重試")

    def set_cancelled(self) -> None:
        self.state = "waiting"
        self.progress.setValue(0)
        self.progress.setFormat("已停止")
        self.status.setText("已停止，可再按開始")
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.pause_btn.hide()
        self.retry_btn.hide()
        self.retry_btn.setText("重試")

    def set_paused(self, message: str = "已暫停，可繼續") -> None:
        self.state = "paused"
        self.status.setText(message)
        self.progress.setFormat("暫停")
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.pause_btn.hide()
        self.retry_btn.setText("繼續")
        self.retry_btn.show()


class YouTubeDownloaderWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Victor Youtube 下載器")
        self.resize(1180, 720)
        self.setMinimumSize(900, 560)
        self.settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
        self.worker: DownloadWorker | None = None
        self.preview_worker: PreviewWorker | None = None
        self.resolve_worker: ResolveListWorker | None = None
        self.title_worker: TitleInfoWorker | None = None
        self.update_worker: UpdateYtDlpWorker | None = None
        self.check_update_worker: CheckAppUpdateWorker | None = None
        self.batch_items: list[BatchItemRow] = []
        self.batch_queue: list[BatchItemRow] = []
        self.batch_workers: dict[BatchItemRow, DownloadWorker] = {}
        self.title_queue: list[BatchItemRow] = []
        self.title_busy = False
        self.batch_running = 0
        self.batch_busy = False
        self.batch_stop = False
        self.batch_max_parallel = 2
        self.batch_ok = 0
        self.batch_fail = 0
        self.batch_skip = 0
        self.batch_hold = False
        self.history: list[dict] = []
        self._force_quit = False
        self._tray_hint_shown = False
        self._update_check_silent = True
        self._preview_token = 0
        self._layout_restored = False
        self._layout_save_timer = QTimer(self)
        self._layout_save_timer.setSingleShot(True)
        self._layout_save_timer.timeout.connect(self._save_window_layout)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self._fetch_preview)
        self.queue_timer = QTimer(self)
        self.queue_timer.setSingleShot(True)
        self.queue_timer.timeout.connect(self._write_queue)
        self._build_ui()
        self._restore_settings()
        self._apply_default_path_state()
        self._on_format_changed()
        self._setup_tray()
        self._load_history()
        self._restore_queue()
        self.url_edit.setFocus()
        QTimer.singleShot(0, self._restore_window_layout)
        QTimer.singleShot(2500, lambda: self.check_app_update(silent=True))

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("scrollContent")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.main_splitter = splitter

        settings_scroll = QScrollArea()
        settings_scroll.setObjectName("contentScroll")
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        settings_scroll.setWidget(self._build_settings_panel())
        settings_scroll.setMinimumWidth(280)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_single_tab(), "單支下載")
        self.tabs.addTab(self._build_batch_tab(), "批量下載")
        self.tabs.addTab(self._build_history_tab(), "下載紀錄")
        icon = make_app_icon()
        self.setWindowIcon(icon)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        splitter.addWidget(settings_scroll)
        splitter.addWidget(self.tabs)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([360, 820])
        self.tabs.currentChanged.connect(self._save_settings)
        layout.addWidget(splitter)
        self.setCentralWidget(root)
        self.setAcceptDrops(True)

    def _build_settings_panel(self) -> QFrame:
        settings_panel = self._panel()
        settings_layout = QVBoxLayout(settings_panel)
        settings_layout.setContentsMargins(22, 22, 22, 22)
        settings_layout.setSpacing(14)

        title = QLabel("Victor Youtube 下載器")
        title.setObjectName("title")
        title.setWordWrap(True)
        self._keep_natural_height(title)
        settings_layout.addWidget(title)
        version = QLabel(f"本程式 v{APP_VERSION}")
        version.setObjectName("muted")
        settings_layout.addWidget(version)
        settings_layout.addWidget(self._section_label("下載設定"))

        self.file_format = self._combo("檔案格式", list(FORMATS), "影片 MP4")
        self.file_format.currentTextChanged.connect(self._on_format_changed)
        self.quality = self._combo("畫質", list(VIDEO_QUALITIES), "1080p")
        self.audio_bitrate = self._combo("音訊位元率", list(AUDIO_BITRATES), "192 kbps")
        self.filename_combo = self._combo("檔名", list(FILENAME_TEMPLATES), "標題 [編號]")
        settings_layout.addLayout(self._labeled("檔案格式", self.file_format))
        settings_layout.addLayout(self._labeled("畫質", self.quality))
        settings_layout.addLayout(self._labeled("音訊位元率", self.audio_bitrate))
        settings_layout.addLayout(self._labeled("檔名", self.filename_combo))

        self.prefer_h264 = QCheckBox("優先 H.264（較好播放，適用 MP4／MKV）")
        self.prefer_h264.setChecked(True)
        self._keep_natural_height(self.prefer_h264)
        self.prefer_h264.toggled.connect(self._on_preview_setting_changed)
        settings_layout.addWidget(self.prefer_h264)

        self.use_default_path = QCheckBox("使用預設儲存路徑（桌面）")
        self.use_default_path.setChecked(True)
        self._keep_natural_height(self.use_default_path)
        self.use_default_path.toggled.connect(self._apply_default_path_state)
        self.use_default_path.toggled.connect(self._save_settings)
        settings_layout.addWidget(self.use_default_path)

        self.path_hint = QLabel(str(DEFAULT_DIR))
        self.path_hint.setObjectName("pathHint")
        self.path_hint.setWordWrap(True)
        self._keep_natural_height(self.path_hint)
        settings_layout.addWidget(self.path_hint)

        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("自訂儲存資料夾")
        self.path_edit.editingFinished.connect(self._save_settings)
        settings_layout.addWidget(self.path_edit)
        path_row = QHBoxLayout()
        path_row.setSpacing(12)
        self.browse_btn = QPushButton("選擇資料夾")
        self.browse_btn.setObjectName("small")
        self.browse_btn.clicked.connect(self.choose_folder)
        self.open_folder_btn = QPushButton("打開資料夾")
        self.open_folder_btn.setObjectName("small")
        self.open_folder_btn.clicked.connect(self.open_folder)
        path_row.addWidget(self.browse_btn, 1)
        path_row.addWidget(self.open_folder_btn, 1)
        settings_layout.addLayout(path_row)

        self.advanced_toggle = QPushButton("顯示進階設定")
        self.advanced_toggle.setObjectName("small")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.toggled.connect(self._toggle_advanced)
        settings_layout.addWidget(self.advanced_toggle)

        self.advanced_box = QWidget()
        advanced_layout = QVBoxLayout(self.advanced_box)
        advanced_layout.setContentsMargins(0, 12, 0, 0)
        advanced_layout.setSpacing(12)

        self.open_after = QCheckBox("下載完成後開啟資料夾")
        self.open_after.setChecked(True)
        self._keep_natural_height(self.open_after)
        self.open_after.toggled.connect(self._save_settings)
        advanced_layout.addWidget(self.open_after)

        video_folder = "電影" if IS_MACOS else "影片"
        self.split_media_folders = QCheckBox(f"音訊存到「音樂」、影片存到「{video_folder}」")
        self._keep_natural_height(self.split_media_folders)
        self.split_media_folders.toggled.connect(self._apply_default_path_state)
        self.split_media_folders.toggled.connect(self._save_settings)
        advanced_layout.addWidget(self.split_media_folders)

        tray_place = "選單列" if IS_MACOS else "系統列"
        self.minimize_to_tray = QCheckBox(f"關閉視窗時縮小到{tray_place}")
        self.minimize_to_tray.setChecked(True)
        self._keep_natural_height(self.minimize_to_tray)
        self.minimize_to_tray.toggled.connect(self._save_settings)
        advanced_layout.addWidget(self.minimize_to_tray)

        self.dark_theme = QCheckBox("深色主題")
        self._keep_natural_height(self.dark_theme)
        self.dark_theme.toggled.connect(self._apply_theme)
        self.dark_theme.toggled.connect(self._save_settings)
        advanced_layout.addWidget(self.dark_theme)

        advanced_layout.addWidget(self._section_label("進階"))
        self.write_subtitles = QCheckBox("下載字幕")
        self.subtitle_lang = QComboBox()
        self.subtitle_lang.addItems(list(SUBTITLE_LANGS))
        self.subtitle_lang.setCurrentText("中英")
        self.write_thumbnail = QCheckBox("另存縮圖")
        self.embed_metadata = QCheckBox("寫入封面／資訊")
        self.skip_downloaded = QCheckBox("略過已下載")
        self.split_chapters = QCheckBox("依章節分割檔案")
        self.sponsorblock = QCheckBox("略過贊助／片頭片尾")
        self.write_description = QCheckBox("另存影片說明")
        self.wait_live = QCheckBox("直播／首播可等待並錄製")
        self.force_ipv4 = QCheckBox("強制 IPv4")
        advanced_layout.addWidget(self.write_subtitles)
        advanced_layout.addLayout(self._labeled("字幕語言", self.subtitle_lang))
        advanced_layout.addWidget(self.write_thumbnail)
        advanced_layout.addWidget(self.embed_metadata)
        advanced_layout.addWidget(self.skip_downloaded)
        advanced_layout.addWidget(self.split_chapters)
        advanced_layout.addWidget(self.sponsorblock)
        advanced_layout.addWidget(self.write_description)
        advanced_layout.addWidget(self.wait_live)
        advanced_layout.addWidget(self.force_ipv4)

        self.rate_combo = QComboBox()
        self.rate_combo.addItems(list(RATE_LIMITS))
        self.retry_combo = QComboBox()
        self.retry_combo.addItems(list(RETRY_CHOICES))
        self.retry_combo.setCurrentText("2 次")
        advanced_layout.addLayout(self._labeled("限速", self.rate_combo))
        advanced_layout.addLayout(self._labeled("失敗重試", self.retry_combo))

        self.cookies_mode = QComboBox()
        self.cookies_mode.addItems(cookie_mode_choices())
        advanced_layout.addLayout(self._labeled("Cookies", self.cookies_mode))
        cookies_row = QHBoxLayout()
        cookies_row.setSpacing(12)
        self.cookies_path = QLineEdit()
        self.cookies_path.setPlaceholderText("cookies.txt")
        self.cookies_browse = QPushButton("選擇")
        self.cookies_browse.setObjectName("small")
        self.cookies_browse.clicked.connect(self.choose_cookies)
        cookies_row.addWidget(self.cookies_path, 1)
        cookies_row.addWidget(self.cookies_browse)
        advanced_layout.addLayout(cookies_row)

        self.proxy_edit = QLineEdit()
        self.proxy_edit.setPlaceholderText("選填，例如 http://127.0.0.1:7890")
        self.proxy_edit.editingFinished.connect(self._save_settings)
        advanced_layout.addLayout(self._labeled("代理", self.proxy_edit))

        self.update_ytdlp_btn = QPushButton("更新 yt-dlp")
        self.update_ytdlp_btn.clicked.connect(self.update_ytdlp)
        advanced_layout.addWidget(self.update_ytdlp_btn)
        self.check_app_btn = QPushButton("檢查程式更新")
        self.check_app_btn.clicked.connect(lambda: self.check_app_update(silent=False))
        advanced_layout.addWidget(self.check_app_btn)
        self.ytdlp_status = QLabel(f"目前 yt-dlp：{ytdlp_version()}")
        self.ytdlp_status.setObjectName("muted")
        self.ytdlp_status.setWordWrap(True)
        advanced_layout.addWidget(self.ytdlp_status)
        self.advanced_box.hide()
        settings_layout.addWidget(self.advanced_box)
        settings_layout.addStretch(1)

        for widget in (
            self.file_format,
            self.quality,
            self.audio_bitrate,
            self.filename_combo,
            self.subtitle_lang,
            self.rate_combo,
            self.retry_combo,
            self.cookies_mode,
        ):
            widget.currentTextChanged.connect(self._save_settings)
        self.quality.currentTextChanged.connect(self._on_preview_setting_changed)
        self.audio_bitrate.currentTextChanged.connect(self._on_preview_setting_changed)
        for box in (
            self.write_subtitles,
            self.write_thumbnail,
            self.embed_metadata,
            self.skip_downloaded,
            self.split_chapters,
            self.sponsorblock,
            self.write_description,
            self.wait_live,
            self.force_ipv4,
            self.prefer_h264,
        ):
            box.toggled.connect(self._save_settings)
        self.cookies_path.editingFinished.connect(self._save_settings)
        return settings_panel

    def _build_single_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        link_panel = self._panel()
        link_layout = QVBoxLayout(link_panel)
        link_layout.setContentsMargins(24, 20, 24, 20)
        link_layout.setSpacing(12)
        link_layout.addWidget(self._section_label("影片連結"))
        url_row = QHBoxLayout()
        url_row.setSpacing(12)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("YouTube 或其他支援的影片連結")
        self.url_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.url_edit.returnPressed.connect(self.start_download)
        self.url_edit.textChanged.connect(self._on_url_changed)
        url_row.addWidget(self.url_edit, 1)
        paste_btn = QPushButton("貼上")
        paste_btn.setFixedWidth(92)
        paste_btn.clicked.connect(self.paste_clipboard)
        url_row.addWidget(paste_btn)
        link_layout.addLayout(url_row)
        self.video_title = QLabel("貼上 YouTube 連結後會顯示影片名稱")
        self.video_title.setObjectName("muted")
        self.video_title.setWordWrap(True)
        self._keep_natural_height(self.video_title)
        link_layout.addWidget(self.video_title)
        self.thumb_label = QLabel()
        self.thumb_label.setObjectName("thumb")
        self.thumb_label.setMinimumHeight(90)
        self.thumb_label.setMaximumHeight(130)
        self.thumb_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.thumb_label.hide()
        link_layout.addWidget(self.thumb_label)

        clip_box = QVBoxLayout()
        clip_box.setSpacing(8)
        clip_box.addWidget(self._field_label("只截這一段（可留空）"))
        clip_row = QHBoxLayout()
        clip_row.setSpacing(12)
        self.clip_start = QLineEdit()
        self.clip_start.setPlaceholderText("例如 1:23")
        self.clip_end = QLineEdit()
        self.clip_end.setPlaceholderText("例如 2:10")
        clip_row.addLayout(self._labeled("開始", self.clip_start), 1)
        clip_row.addLayout(self._labeled("結束", self.clip_end), 1)
        clip_box.addLayout(clip_row)
        link_layout.addLayout(clip_box)
        layout.addWidget(link_panel, 0)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        self.download_btn = QPushButton("開始下載")
        self.download_btn.setObjectName("primary")
        self.download_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.download_btn.clicked.connect(self.start_download)
        self.pause_btn = QPushButton("暫停")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self.pause_download)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("danger")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_download)
        btn_row.addWidget(self.download_btn, 1)
        btn_row.addWidget(self.pause_btn)
        btn_row.addWidget(self.cancel_btn)
        layout.addLayout(btn_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        self.progress.setFormat("0%")
        self.progress.setMinimumHeight(24)
        layout.addWidget(self.progress)

        self.status = QLabel("準備就緒。貼上連結後按開始下載。")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self._keep_natural_height(self.status)
        layout.addWidget(self.status)
        layout.addStretch(1)
        return tab

    def _build_batch_tab(self) -> QWidget:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        left = QWidget()
        left.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(4, 4, 8, 4)
        left_layout.setSpacing(10)

        left_layout.addWidget(self._section_label("加入連結"))
        self.batch_urls = BatchUrlEdit()
        self.batch_urls.setPlaceholderText(BATCH_PASTE_HINT)
        self.batch_urls.setMinimumHeight(148)
        self.batch_urls.setMaximumHeight(210)
        self.batch_urls.urls_extracted.connect(self._on_batch_urls_extracted)
        left_layout.addWidget(self.batch_urls)

        add_row = QHBoxLayout()
        add_row.setSpacing(10)
        add_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        paste_btn = QPushButton("貼上")
        paste_btn.setObjectName("small")
        paste_btn.clicked.connect(self.paste_batch_clipboard)
        add_row.addWidget(paste_btn)
        add_list_btn = QPushButton("加入清單")
        add_list_btn.setObjectName("primary")
        add_list_btn.clicked.connect(self.add_pasted_to_list)
        add_row.addWidget(add_list_btn, 1)
        left_layout.addLayout(add_row)

        channel_row = QHBoxLayout()
        channel_row.setSpacing(12)
        channel_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        channel_label = QLabel("頻道只取最新")
        channel_label.setObjectName("muted")
        channel_row.addWidget(channel_label)
        self.channel_limit = QComboBox()
        for count in CHANNEL_LIMITS:
            self.channel_limit.addItem(f"{count} 支", count)
        self.channel_limit.setCurrentText("10 支")
        self.channel_limit.setMinimumWidth(90)
        self.channel_limit.setToolTip(
            "只對頻道頁有效。貼上 youtube.com/@頻道 或 /channel/... 後按加入清單，只會加入最新這幾支。"
        )
        self.channel_limit.currentTextChanged.connect(self._save_settings)
        channel_row.addWidget(self.channel_limit)
        channel_row.addStretch(1)
        left_layout.addLayout(channel_row)

        run_row = QHBoxLayout()
        run_row.setSpacing(12)
        run_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        parallel_label = QLabel("一次同時下載")
        parallel_label.setObjectName("muted")
        run_row.addWidget(parallel_label)
        self.parallel_combo = QComboBox()
        self.parallel_combo.addItems(["2", "3", "4", "5"])
        self.parallel_combo.setCurrentText("2")
        self.parallel_combo.setMinimumWidth(64)
        self.parallel_combo.currentTextChanged.connect(self._on_parallel_changed)
        run_row.addWidget(self.parallel_combo)
        run_row.addStretch(1)
        left_layout.addLayout(run_row)

        self.batch_btn = QPushButton("開始批量下載")
        self.batch_btn.setObjectName("primary")
        self.batch_btn.clicked.connect(self.start_batch)
        left_layout.addWidget(self.batch_btn)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        self.batch_pause_btn = QPushButton("暫停")
        self.batch_pause_btn.setEnabled(False)
        self.batch_pause_btn.clicked.connect(self.pause_batch)
        self.batch_stop_btn = QPushButton("停止")
        self.batch_stop_btn.setObjectName("danger")
        self.batch_stop_btn.setEnabled(False)
        self.batch_stop_btn.clicked.connect(self.stop_batch)
        action_row.addWidget(self.batch_pause_btn, 1)
        action_row.addWidget(self.batch_stop_btn, 1)
        left_layout.addLayout(action_row)

        self.batch_tools_toggle = QPushButton("顯示清單工具")
        self.batch_tools_toggle.setObjectName("small")
        self.batch_tools_toggle.setCheckable(True)
        self.batch_tools_toggle.toggled.connect(self._toggle_batch_tools)
        left_layout.addWidget(self.batch_tools_toggle)

        self.batch_tools_box = QWidget()
        tools_layout = QVBoxLayout(self.batch_tools_box)
        tools_layout.setContentsMargins(0, 0, 0, 0)
        tools_layout.setSpacing(10)
        io_row = QHBoxLayout()
        io_row.setSpacing(12)
        import_btn = QPushButton("匯入清單")
        import_btn.setObjectName("small")
        import_btn.clicked.connect(self.import_batch_list)
        export_btn = QPushButton("匯出清單")
        export_btn.setObjectName("small")
        export_btn.clicked.connect(self.export_batch_list)
        io_row.addWidget(import_btn, 1)
        io_row.addWidget(export_btn, 1)
        tools_layout.addLayout(io_row)
        extra_row = QHBoxLayout()
        extra_row.setSpacing(12)
        clear_btn = QPushButton("清空清單")
        clear_btn.setObjectName("small")
        clear_btn.clicked.connect(self.clear_batch)
        retry_all_btn = QPushButton("重試全部失敗")
        retry_all_btn.setObjectName("small")
        retry_all_btn.clicked.connect(self.retry_all_failed)
        extra_row.addWidget(clear_btn, 1)
        extra_row.addWidget(retry_all_btn, 1)
        tools_layout.addLayout(extra_row)
        self.batch_tools_box.hide()
        left_layout.addWidget(self.batch_tools_box)

        self.batch_summary = QLabel("還沒有項目")
        self.batch_summary.setObjectName("muted")
        self.batch_summary.setWordWrap(True)
        left_layout.addWidget(self.batch_summary)

        left_scroll = self._scroll_wrap(left)
        left_scroll.setMinimumWidth(260)

        right = QWidget()
        right.setMinimumWidth(220)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(8, 4, 4, 4)
        right_layout.setSpacing(12)
        right_layout.addWidget(self._section_label("批量清單"))
        self.batch_pages = QStackedWidget()
        self.batch_empty = QLabel("清單是空的。\n左邊貼連結後按「加入清單」。")
        self.batch_empty.setObjectName("muted")
        self.batch_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.batch_empty.setWordWrap(True)
        self.batch_list = QListWidget()
        self.batch_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.batch_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.batch_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.batch_list.setSpacing(10)
        self.batch_list.model().rowsMoved.connect(self._on_batch_rows_moved)
        self.batch_pages.addWidget(self.batch_empty)
        self.batch_pages.addWidget(self.batch_list)
        right_layout.addWidget(self.batch_pages, 1)

        self.batch_split = QSplitter(Qt.Orientation.Horizontal)
        self.batch_split.setChildrenCollapsible(False)
        self.batch_split.addWidget(left_scroll)
        self.batch_split.addWidget(right)
        self.batch_split.setStretchFactor(0, 0)
        self.batch_split.setStretchFactor(1, 1)
        self.batch_split.setSizes([340, 520])
        layout.addWidget(self.batch_split)
        return tab

    def _build_history_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self._section_label("下載紀錄"))
        self.history_pages = QStackedWidget()
        self.history_empty = QLabel("還沒有下載紀錄。\n下載完成後會顯示在這裡。\n雙擊可打開檔案，最多保留 200 筆。")
        self.history_empty.setObjectName("muted")
        self.history_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.history_empty.setWordWrap(True)
        self.history_table = QTableWidget(0, 3)
        self.history_table.setHorizontalHeaderLabels(["時間", "標題", "檔案"])
        header = self.history_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.history_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.history_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.history_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setToolTip("雙擊或按打開，可開啟已下載的檔案。最多保留 200 筆。")
        self.history_table.cellDoubleClicked.connect(lambda *_args: self._open_selected_history())
        self.history_pages.addWidget(self.history_empty)
        self.history_pages.addWidget(self.history_table)
        layout.addWidget(self.history_pages, 1)
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        open_btn = QPushButton("打開選取檔案")
        open_btn.clicked.connect(self._open_selected_history)
        clear_btn = QPushButton("清空紀錄")
        clear_btn.setObjectName("small")
        clear_btn.clicked.connect(self.clear_history)
        buttons.addWidget(open_btn)
        buttons.addStretch(1)
        buttons.addWidget(clear_btn)
        layout.addLayout(buttons)
        return tab

    @staticmethod
    def _keep_natural_height(widget: QWidget) -> None:
        widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    @staticmethod
    def _scroll_wrap(inner: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setObjectName("contentScroll")
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        area.setWidget(inner)
        return area

    @staticmethod
    def _panel() -> QFrame:
        frame = QFrame()
        frame.setObjectName("panel")
        frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        return frame

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sectionLabel")
        font = QFont(label.font())
        font.setBold(True)
        label.setFont(font)
        label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        return label

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        return label

    def _labeled(self, text: str, widget: QWidget) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setContentsMargins(0, 2, 0, 6)
        box.setSpacing(8)
        if text.strip():
            box.addWidget(self._field_label(text))
        widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        box.addWidget(widget)
        return box

    @staticmethod
    def _combo(placeholder: str, items: list[str], current: str) -> QComboBox:
        combo = QComboBox()
        combo.addItems(items)
        combo.setCurrentText(current)
        combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        combo.setToolTip(placeholder)
        return combo

    def _on_format_changed(self, _text: str = "") -> None:
        is_video = FORMATS[self.file_format.currentText()]["kind"] == "video"
        self.quality.setEnabled(is_video)
        if hasattr(self, "prefer_h264"):
            self.prefer_h264.setEnabled(format_allows_h264(self.file_format.currentText()))
        if hasattr(self, "audio_bitrate"):
            self.audio_bitrate.setEnabled(format_allows_bitrate(self.file_format.currentText()))
        self._on_preview_setting_changed()
        self._save_settings()

    def _toggle_advanced(self, checked: bool) -> None:
        if hasattr(self, "advanced_box"):
            self.advanced_box.setVisible(checked)
            self.advanced_toggle.setText("隱藏進階設定" if checked else "顯示進階設定")
        self._save_settings()

    def _toggle_batch_tools(self, checked: bool) -> None:
        if hasattr(self, "batch_tools_box"):
            self.batch_tools_box.setVisible(checked)
            self.batch_tools_toggle.setText("隱藏清單工具" if checked else "顯示清單工具")
        self._save_settings()

    def _apply_theme(self, *_args) -> None:
        app = QApplication.instance()
        if app is None or not hasattr(self, "dark_theme"):
            return
        app.setStyleSheet(ui_stylesheet(self.dark_theme.isChecked()))
        self._apply_placeholder_colors()

    def _apply_placeholder_colors(self) -> None:
        if self.dark_theme.isChecked():
            color = QColor(138, 163, 156, 160)
        else:
            color = QColor(82, 105, 122, 150)
        for widget in (
            getattr(self, "batch_urls", None),
            getattr(self, "url_edit", None),
            getattr(self, "clip_start", None),
            getattr(self, "clip_end", None),
            getattr(self, "path_edit", None),
        ):
            if widget is None:
                continue
            palette = widget.palette()
            palette.setColor(QPalette.ColorRole.PlaceholderText, color)
            widget.setPalette(palette)

    def _on_preview_setting_changed(self, *_args) -> None:
        if hasattr(self, "url_edit") and is_download_url(self.url_edit.text().strip()):
            self.preview_timer.start(400)

    def _on_parallel_changed(self, text: str = "") -> None:
        try:
            value = int(text or self.parallel_combo.currentText())
        except ValueError:
            value = 2
        self.batch_max_parallel = max(2, min(5, value))
        self._save_settings()
        if self.batch_busy:
            self._start_next_batch_jobs()

    def _channel_limit_n(self) -> int:
        data = self.channel_limit.currentData()
        try:
            return int(data)
        except (TypeError, ValueError):
            return 10

    def current_save_dir(self, file_format: str | None = None) -> Path:
        if self.use_default_path.isChecked():
            base = DEFAULT_DIR
        else:
            custom = self.path_edit.text().strip()
            base = Path(custom) if custom else DEFAULT_DIR
        if not getattr(self, "split_media_folders", None) or not self.split_media_folders.isChecked():
            return base
        kind = FORMATS.get(file_format or self.file_format.currentText(), {}).get("kind", "video")
        if self.use_default_path.isChecked():
            return Path.home() / "Music" if kind == "audio" else default_video_dir()
        return base / ("音樂" if kind == "audio" else "影片")

    def _apply_default_path_state(self) -> None:
        using_default = self.use_default_path.isChecked()
        self.path_hint.setVisible(not using_default)
        self.path_edit.setVisible(not using_default)
        self.browse_btn.setVisible(not using_default)
        if using_default:
            return
        split = hasattr(self, "split_media_folders") and self.split_media_folders.isChecked()
        shown = self.path_edit.text().strip() or "尚未選擇"
        suffix = "（再分子資料夾 影片／音樂）" if split else ""
        self.path_hint.setText(f"自訂路徑：{shown}{suffix}")

    def auth_opts(self) -> dict:
        mode = self.cookies_mode.currentText()
        if mode == "Chrome":
            return {"cookiesfrombrowser": ("chrome",)}
        if mode == "Safari":
            return {"cookiesfrombrowser": ("safari",)}
        if mode == "Edge":
            return {"cookiesfrombrowser": ("edge",)}
        if mode == "Firefox":
            return {"cookiesfrombrowser": ("firefox",)}
        if mode == "cookies.txt":
            path = self.cookies_path.text().strip()
            if path:
                return {"cookiefile": path}
        return {}

    def current_download_options(self, *, include_clip: bool = False) -> dict:
        section = clip_section(self.clip_start.text(), self.clip_end.text()) if include_clip else None
        if include_clip and (self.clip_start.text().strip() or self.clip_end.text().strip()) and not section:
            raise ValueError("截取時間格式不正確，請用 1:23 或 90。")
        return {
            "quality": self.quality.currentText(),
            "file_format": self.file_format.currentText(),
            "filename_template": self.filename_combo.currentText(),
            "audio_bitrate": self.audio_bitrate.currentText() if hasattr(self, "audio_bitrate") else "192 kbps",
            "prefer_h264": self.prefer_h264.isChecked() if hasattr(self, "prefer_h264") else True,
            "rate_limit": self.rate_combo.currentText(),
            "write_subtitles": self.write_subtitles.isChecked(),
            "subtitle_lang": self.subtitle_lang.currentText(),
            "write_thumbnail": self.write_thumbnail.isChecked(),
            "embed_metadata": self.embed_metadata.isChecked(),
            "skip_downloaded": self.skip_downloaded.isChecked(),
            "split_chapters": self.split_chapters.isChecked(),
            "sponsorblock": self.sponsorblock.isChecked(),
            "write_description": self.write_description.isChecked() if hasattr(self, "write_description") else False,
            "wait_live": self.wait_live.isChecked() if hasattr(self, "wait_live") else False,
            "force_ipv4": self.force_ipv4.isChecked() if hasattr(self, "force_ipv4") else False,
            "proxy": self.proxy_edit.text().strip() if hasattr(self, "proxy_edit") else "",
            "retries": RETRY_CHOICES.get(self.retry_combo.currentText(), 2),
            "auth_opts": self.auth_opts(),
            "clip_section": section,
        }

    def _on_url_changed(self, _text: str) -> None:
        self.preview_timer.start(450)
        url = self.url_edit.text().strip()
        if is_download_url(url):
            self.video_title.setText("正在讀取影片名稱…")
            self.video_title.setStyleSheet("")
        else:
            self.video_title.setText("貼上連結後會顯示影片名稱")
            self.video_title.setStyleSheet("")
            self.thumb_label.hide()
            self.thumb_label.clear()

    def _fetch_preview(self) -> None:
        url = self.url_edit.text().strip()
        if not is_download_url(url):
            return
        self._preview_token += 1
        token = self._preview_token
        try:
            options = self.current_download_options()
        except ValueError:
            options = {}
        self.preview_worker = PreviewWorker(url, self.auth_opts(), options)
        self.preview_worker.ready.connect(
            lambda title, image, t=token: self._show_preview(title, image) if t == self._preview_token else None
        )
        self.preview_worker.failed.connect(
            lambda t=token: self._preview_failed() if t == self._preview_token else None
        )
        self.preview_worker.start()

    def _preview_failed(self) -> None:
        self.video_title.setText("已辨識連結，下載時會取得完整資訊")
        self.video_title.setStyleSheet("")
        self.thumb_label.hide()

    def _show_preview(self, title: str, image: bytes = b"") -> None:
        self.video_title.setText(title)
        self.video_title.setStyleSheet("font-size: 12pt; font-weight: 700; color: #0d6f63;")
        pix = QPixmap()
        if image and pix.loadFromData(image):
            self.thumb_label.setPixmap(pix.scaledToHeight(120, Qt.TransformationMode.SmoothTransformation))
            self.thumb_label.show()
        else:
            self.thumb_label.hide()
            self.thumb_label.clear()

    def paste_clipboard(self) -> None:
        text = QGuiApplication.clipboard().text().strip()
        if text:
            self.url_edit.setText(text)

    def _on_batch_urls_extracted(self, count: int) -> None:
        self.batch_summary.setText(f"貼上欄已擷取 {count} 個連結，按「加入清單」才會進入批量清單。")

    def paste_batch_clipboard(self) -> None:
        text = QGuiApplication.clipboard().text().strip()
        if not text:
            return
        urls = parse_media_urls(text)
        if not urls:
            QMessageBox.information(self, "找不到連結", "剪貼簿裡沒有可用的連結。")
            return
        existing = parse_media_urls(self.batch_urls.toPlainText())
        merged = parse_media_urls("\n".join(existing + urls))
        self.batch_urls.setPlainText("\n".join(merged))
        self._on_batch_urls_extracted(len(merged))

    def import_batch_list(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, "匯入清單", str(DEFAULT_DIR), "Text (*.txt);;All (*.*)")
        if not chosen:
            return
        try:
            text = Path(chosen).read_text(encoding="utf-8", errors="ignore")
        except OSError as extra:
            QMessageBox.warning(self, "無法讀取", str(extra))
            return
        urls = parse_media_urls(text)
        if not urls:
            QMessageBox.information(self, "找不到連結", "這個檔案裡沒有可用的連結。")
            return
        self._enqueue_urls_for_list(urls)

    def export_batch_list(self) -> None:
        if not self.batch_items:
            QMessageBox.information(self, "清單是空的", "請先加入連結再匯出。")
            return
        chosen, _ = QFileDialog.getSaveFileName(
            self, "匯出清單", str(DEFAULT_DIR / "youtube清單.txt"), "Text (*.txt)"
        )
        if not chosen:
            return
        try:
            Path(chosen).write_text("\n".join(row.url for row in self.batch_items), encoding="utf-8")
        except OSError as extra:
            QMessageBox.warning(self, "無法儲存", str(extra))
            return
        self.batch_summary.setText(f"已匯出 {len(self.batch_items)} 個連結。")

    def add_pasted_to_list(self) -> None:
        urls = parse_media_urls(self.batch_urls.toPlainText())
        if not urls:
            QMessageBox.warning(self, "缺少連結", "請先貼上連結。")
            return
        self._enqueue_urls_for_list(urls)
        self.batch_urls.clear()

    def _enqueue_urls_for_list(self, urls: list[str]) -> None:
        expandable = [url for url in urls if is_playlist_url(url) or is_channel_url(url)]
        singles = [url for url in urls if url not in expandable]
        added = 0
        for url in singles:
            if self._append_batch_item(url):
                added += 1
        if expandable:
            limit = self._channel_limit_n() if any(is_channel_url(url) for url in expandable) else 0
            self.batch_summary.setText("正在讀取清單…")
            self.resolve_worker = ResolveListWorker(expandable, self.auth_opts(), limit)
            self.resolve_worker.item_ready.connect(self._on_resolved_item)
            self.resolve_worker.status.connect(self.batch_summary.setText)
            self.resolve_worker.failed.connect(lambda message: QMessageBox.warning(self, "清單", message))
            self.resolve_worker.finished_ok.connect(lambda count: self._after_resolve(count, added))
            self.resolve_worker.start()
            return
        self._update_batch_summary()
        if added:
            self.batch_summary.setText(f"已加入 {added} 支到清單，可繼續新增或按開始。")

    def _on_resolved_item(self, url: str, title: str, duration: str = "") -> None:
        self._append_batch_item(url, title, duration)

    def _after_resolve(self, resolved: int, singles: int) -> None:
        self._update_batch_summary()
        self.batch_summary.setText(f"已加入清單：單項 {singles}、清單展開 {resolved}。可繼續新增或按開始。")
        self._schedule_save_queue()

    def _append_batch_item(
        self,
        url: str,
        title: str = "",
        duration: str = "",
        item_format: str = "跟隨設定",
        item_quality: str = "跟隨設定",
        state: str = "waiting",
        output_path: str = "",
        fetch_title: bool = True,
    ) -> bool:
        video_id = youtube_video_id(url)
        for row in self.batch_items:
            if video_id and row.video_id == video_id:
                return False
            if row.url == url:
                return False
        row = BatchItemRow(len(self.batch_items), url, title, duration, item_format, item_quality)
        row.remove_clicked.connect(self._remove_batch_item)
        row.skip_clicked.connect(self._skip_batch_item)
        row.retry_clicked.connect(self._retry_batch_item)
        row.pause_clicked.connect(self._pause_batch_item)
        row.open_clicked.connect(self._open_batch_item)
        row.changed.connect(lambda _r: self._schedule_save_queue())
        if output_path:
            row.output_path = output_path
        if state == "failed":
            row.set_failed("上次未完成，可重試")
        elif state == "skipped":
            row.set_skipped("上次已跳過")
        elif state == "paused":
            row.set_paused("上次已暫停，可繼續")
        item = QListWidgetItem()
        item.setSizeHint(row.sizeHint())
        self.batch_list.addItem(item)
        self.batch_list.setItemWidget(item, row)
        self.batch_items.append(row)
        if fetch_title and (not title or not duration):
            self._queue_title_fetch(row)
        if self.batch_busy and not self.batch_stop and row.state == "waiting":
            self.batch_queue.append(row)
            self._start_next_batch_jobs()
        self._update_batch_summary()
        self._schedule_save_queue()
        return True

    def _queue_title_fetch(self, row: BatchItemRow) -> None:
        if row not in self.title_queue:
            self.title_queue.append(row)
        self._start_title_fetch()

    def _start_title_fetch(self) -> None:
        if self.title_busy or not self.title_queue:
            return
        row = self.title_queue.pop(0)
        if row not in self.batch_items:
            self._start_title_fetch()
            return
        self.title_busy = True
        try:
            options = self.current_download_options()
        except ValueError:
            options = {}
        self.title_worker = TitleInfoWorker(row.url, self.auth_opts(), options)
        self.title_worker.ready.connect(self._on_title_info)
        self.title_worker.finished_ok.connect(self._on_title_fetch_done)
        self.title_worker.start()

    def _on_title_info(self, url: str, title: str, duration: str) -> None:
        for row in self.batch_items:
            if row.url == url:
                row.set_title(title)
                row.set_duration(duration)
                break
        self._schedule_save_queue()

    def _on_title_fetch_done(self) -> None:
        self.title_busy = False
        self._start_title_fetch()

    def _list_item_for_row(self, row: BatchItemRow) -> QListWidgetItem | None:
        for index in range(self.batch_list.count()):
            item = self.batch_list.item(index)
            if self.batch_list.itemWidget(item) is row:
                return item
        return None

    def _on_batch_rows_moved(self, *_args) -> None:
        self._sync_batch_order()

    def _sync_batch_order(self) -> None:
        ordered: list[BatchItemRow] = []
        for index in range(self.batch_list.count()):
            widget = self.batch_list.itemWidget(self.batch_list.item(index))
            if isinstance(widget, BatchItemRow):
                ordered.append(widget)
                widget.set_index(len(ordered) - 1)
        if ordered:
            self.batch_items = ordered
            self._schedule_save_queue()

    def _remove_batch_item(self, row: BatchItemRow) -> None:
        if row.state == "running":
            QMessageBox.information(self, "進行中", "這支正在下載，請先跳過或停止。")
            return
        if row in self.batch_queue:
            self.batch_queue.remove(row)
        if row in self.title_queue:
            self.title_queue.remove(row)
        item = self._list_item_for_row(row)
        if item is not None:
            self.batch_list.takeItem(self.batch_list.row(item))
        if row in self.batch_items:
            self.batch_items.remove(row)
        row.deleteLater()
        self._sync_batch_order()
        self._update_batch_summary()

    def _skip_batch_item(self, row: BatchItemRow) -> None:
        worker = self.batch_workers.get(row)
        if worker and worker.isRunning():
            worker.cancel()
        row.set_skipped("已跳過")
        self.batch_skip += 1
        self._update_batch_summary()
        self._schedule_save_queue()

    def _retry_batch_item(self, row: BatchItemRow) -> None:
        row.set_waiting("等待重試")
        if self.batch_busy:
            if row not in self.batch_queue:
                self.batch_queue.append(row)
            self._start_next_batch_jobs()
        self._update_batch_summary()
        self._schedule_save_queue()

    def _open_batch_item(self, row: BatchItemRow) -> None:
        if row.output_path:
            open_local_path(row.output_path)
        else:
            open_output_folder(self.current_save_dir())

    def retry_all_failed(self) -> None:
        failed = [row for row in self.batch_items if row.state in {"failed", "skipped", "paused"}]
        if not failed:
            QMessageBox.information(self, "沒有失敗項目", "目前沒有失敗、跳過或暫停的項目。")
            return
        for row in failed:
            row.set_waiting("等待重試")
            if self.batch_busy and row not in self.batch_queue:
                self.batch_queue.append(row)
        self._update_batch_summary()
        if self.batch_busy:
            self._start_next_batch_jobs()
        else:
            self.start_batch()

    def clear_batch(self) -> None:
        if self.batch_busy:
            QMessageBox.information(self, "進行中", "請先停止批量下載，再清空清單。")
            return
        self.batch_urls.clear()
        self._clear_batch_items()
        self.batch_summary.setText("還沒有項目")

    def _clear_batch_items(self) -> None:
        self.batch_list.clear()
        self.batch_items = []
        self.batch_queue = []
        self.batch_workers = {}
        self.title_queue = []
        self.batch_ok = 0
        self.batch_fail = 0
        self.batch_skip = 0
        self._schedule_save_queue()

    def start_batch(self) -> None:
        if self.batch_busy and self.batch_hold:
            self.batch_hold = False
            extra = [row for row in self.batch_items if row.state in {"paused", "waiting", "failed", "skipped"}]
            for row in extra:
                row.set_waiting("排隊中")
                if row not in self.batch_queue:
                    self.batch_queue.append(row)
            self.batch_btn.setEnabled(False)
            self.batch_btn.setText("批量下載中…")
            self.batch_pause_btn.setEnabled(True)
            self._start_next_batch_jobs()
            return
        if self.batch_busy or (self.worker and self.worker.isRunning()):
            QMessageBox.information(self, "進行中", "已有下載工作進行中。")
            return
        waiting = [row for row in self.batch_items if row.state in {"waiting", "failed", "skipped", "paused"}]
        if not waiting:
            QMessageBox.warning(self, "清單是空的", "請先按「加入清單」，再開始下載。")
            return
        if not ffmpeg_location():
            ffmpeg_missing_box(self)
            return
        try:
            self.current_download_options()
        except ValueError as extra:
            QMessageBox.warning(self, "設定無效", str(extra))
            return
        try:
            for fmt in FORMATS:
                self.current_save_dir(fmt).mkdir(parents=True, exist_ok=True)
        except OSError as extra:
            QMessageBox.critical(self, "無法建立資料夾", str(extra))
            return

        self._save_settings()
        self.batch_busy = True
        self.batch_stop = False
        self.batch_hold = False
        self.batch_ok = 0
        self.batch_fail = 0
        self.batch_skip = 0
        self.batch_queue = waiting
        for row in waiting:
            row.set_waiting("排隊中")
        self.batch_btn.setEnabled(False)
        self.batch_btn.setText("批量下載中…")
        self.batch_stop_btn.setEnabled(True)
        self.batch_pause_btn.setEnabled(True)
        self.download_btn.setEnabled(False)
        self._update_batch_summary()
        self._start_next_batch_jobs()

    def stop_batch(self) -> None:
        self.batch_stop = True
        self.batch_hold = False
        self.batch_queue = []
        for worker in list(self.batch_workers.values()):
            worker.cancel()
        self.batch_summary.setText("正在停止…")

    def pause_batch(self) -> None:
        self.batch_hold = True
        for worker in list(self.batch_workers.values()):
            worker.pause()
        self.batch_pause_btn.setEnabled(False)
        self.batch_btn.setEnabled(True)
        self.batch_btn.setText("繼續批量下載")
        self.batch_summary.setText("已暫停，可按繼續。")

    def _pause_batch_item(self, row: BatchItemRow) -> None:
        worker = self.batch_workers.get(row)
        if worker and worker.isRunning():
            worker.pause()

    def _on_batch_paused(self, row: BatchItemRow) -> None:
        row.set_paused()
        self._schedule_save_queue()

    def _options_for_row(self, row: BatchItemRow) -> dict:
        options = self.current_download_options()
        fmt = row.item_format()
        if fmt:
            options["file_format"] = fmt
        quality = row.item_quality()
        if quality:
            options["quality"] = quality
        return options

    def _start_next_batch_jobs(self) -> None:
        if self.batch_stop or self.batch_hold:
            return
        while self.batch_running < self.batch_max_parallel and self.batch_queue:
            row = self.batch_queue.pop(0)
            if row not in self.batch_items or row.state == "running":
                continue
            options = self._options_for_row(row)
            save_path = self.current_save_dir(options["file_format"])
            try:
                save_path.mkdir(parents=True, exist_ok=True)
            except OSError as extra:
                row.set_failed(str(extra))
                self.batch_fail += 1
                continue
            row.set_running()
            worker = DownloadWorker(row.url, save_path, options)
            worker.progress.connect(row.set_progress)
            worker.succeeded.connect(
                lambda title, _folder, filepath, r=row: self._on_batch_success(r, title, filepath)
            )
            worker.failed.connect(lambda message, r=row: self._on_batch_failure(r, message))
            worker.skipped.connect(lambda message, r=row: self._on_batch_skipped(r, message))
            worker.cancelled.connect(lambda r=row: self._on_batch_cancelled(r))
            worker.paused.connect(lambda r=row: self._on_batch_paused(r))
            worker.finished.connect(lambda r=row: self._on_batch_worker_finished(r))
            self.batch_workers[row] = worker
            self.batch_running += 1
            worker.start()
        self._update_batch_summary()
        if self.batch_busy and self.batch_running == 0 and not self.batch_queue:
            self._finish_batch()

    def _on_batch_success(self, row: BatchItemRow, title: str, filepath: str = "") -> None:
        self.batch_ok += 1
        row.set_success(title, filepath)
        self._add_history(title, row.url, filepath)
        self._schedule_save_queue()

    def _on_batch_failure(self, row: BatchItemRow, message: str) -> None:
        self.batch_fail += 1
        row.set_failed(message)
        self._schedule_save_queue()

    def _on_batch_skipped(self, row: BatchItemRow, message: str) -> None:
        self.batch_skip += 1
        row.set_skipped(message)
        self._schedule_save_queue()

    def _on_batch_cancelled(self, row: BatchItemRow) -> None:
        if row.state != "skipped":
            row.set_cancelled()

    def _on_batch_worker_finished(self, row: BatchItemRow) -> None:
        self.batch_workers.pop(row, None)
        self.batch_running = max(0, self.batch_running - 1)
        if self.batch_stop:
            if self.batch_running == 0:
                self._finish_batch(stopped=True)
            return
        if self.batch_hold:
            if self.batch_running == 0:
                self.batch_summary.setText("已暫停，可按繼續。")
                self._schedule_save_queue()
            return
        if self.batch_queue:
            self._start_next_batch_jobs()
            return
        if self.batch_running == 0:
            self._finish_batch()

    def _finish_batch(self, stopped: bool = False) -> None:
        self.batch_busy = False
        self.batch_stop = False
        self.batch_hold = False
        self.batch_btn.setEnabled(True)
        self.batch_btn.setText("開始批量下載")
        self.batch_stop_btn.setEnabled(False)
        self.batch_pause_btn.setEnabled(False)
        self.download_btn.setEnabled(True)
        total = len(self.batch_items)
        prefix = "已停止" if stopped else "批量完成"
        summary = (
            f"{prefix}：成功 {self.batch_ok}／失敗 {self.batch_fail}／跳過 {self.batch_skip}／共 {total} 支"
        )
        self.batch_summary.setText(summary)
        self._schedule_save_queue()
        if not stopped and self.open_after.isChecked() and self.batch_ok:
            open_output_folder(self.current_save_dir())
        if not stopped:
            self._notify_batch_done(summary)

    def _update_batch_summary(self) -> None:
        total = len(self.batch_items)
        waiting = sum(1 for row in self.batch_items if row.state == "waiting")
        running = sum(1 for row in self.batch_items if row.state == "running")
        paused = sum(1 for row in self.batch_items if row.state == "paused")
        if total == 0:
            self.batch_summary.setText("還沒有項目")
        else:
            self.batch_summary.setText(
                f"清單 {total} 支　排隊 {waiting}　進行中 {running}　暫停 {paused}　完成 {self.batch_ok}　失敗 {self.batch_fail}　跳過 {self.batch_skip}"
            )
        if hasattr(self, "batch_pages"):
            self.batch_pages.setCurrentIndex(0 if total == 0 else 1)

    def choose_folder(self) -> None:
        start = self.path_edit.text().strip() or str(DEFAULT_DIR)
        chosen = QFileDialog.getExistingDirectory(self, "選擇儲存資料夾", start)
        if chosen:
            self.path_edit.setText(chosen)
            self.use_default_path.setChecked(False)
            self._apply_default_path_state()
            self._save_settings()

    def choose_cookies(self) -> None:
        start = self.cookies_path.text().strip() or str(Path.home())
        chosen, _ = QFileDialog.getOpenFileName(self, "選擇 cookies.txt", start, "Text (*.txt);;All (*.*)")
        if chosen:
            self.cookies_path.setText(chosen)
            self.cookies_mode.setCurrentText("cookies.txt")
            self._save_settings()

    def open_folder(self) -> None:
        try:
            open_output_folder(self.current_save_dir())
        except OSError as exc:
            QMessageBox.warning(self, "無法打開資料夾", str(exc))

    def start_download(self) -> None:
        if (self.worker and self.worker.isRunning()) or self.batch_busy:
            QMessageBox.information(self, "進行中", "已有下載工作進行中。")
            return
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, "缺少連結", "請先貼上影片連結。")
            return
        if not is_download_url(url):
            QMessageBox.warning(self, "連結無效", "請貼上 http(s) 影片連結。")
            return
        if not ffmpeg_location():
            ffmpeg_missing_box(self)
            return
        try:
            options = self.current_download_options(include_clip=True)
        except ValueError as extra:
            QMessageBox.warning(self, "截取時間", str(extra))
            return
        save_path = self.current_save_dir(options["file_format"])
        try:
            save_path.mkdir(parents=True, exist_ok=True)
        except OSError as extra:
            QMessageBox.critical(self, "無法建立資料夾", str(extra))
            return

        self._save_settings()
        self.download_btn.setEnabled(False)
        self.download_btn.setText("下載中…")
        self.batch_btn.setEnabled(False)
        self.progress.setValue(0)
        self.progress.setFormat("0%")
        self.status.setText("正在讀取影片資訊…")

        self.pause_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)
        self.worker = DownloadWorker(url, save_path, options)
        self.worker.progress.connect(self._on_progress)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
        self.worker.skipped.connect(self._on_skipped)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.paused.connect(self._on_paused)
        self.worker.start()

    def _on_progress(self, percent: float, message: str) -> None:
        value = max(0, min(100, int(percent)))
        self.progress.setValue(value)
        self.progress.setFormat(f"{value}%")
        self.status.setText(message)

    def _on_success(self, title: str, folder: str, filepath: str = "") -> None:
        self._reset_download_button()
        self.progress.setValue(100)
        self.progress.setFormat("100%")
        message = f"下載完成：{title}\n已存到 {folder}"
        self.status.setText(message)
        self._add_history(title, self.url_edit.text().strip(), filepath)
        if self.open_after.isChecked():
            open_output_folder(Path(folder))
        box = QMessageBox(self)
        box.setWindowTitle("完成")
        box.setText(message)
        open_btn = None
        if filepath and Path(filepath).exists():
            open_btn = box.addButton("打開檔案", QMessageBox.ButtonRole.ActionRole)
        box.addButton("確定", QMessageBox.ButtonRole.AcceptRole)
        box.exec()
        if open_btn is not None and box.clickedButton() is open_btn:
            open_local_path(filepath)

    def _on_failure(self, message: str) -> None:
        self._reset_download_button()
        self.progress.setValue(0)
        self.progress.setFormat("0%")
        self.status.setText(f"下載失敗：{message}")
        QMessageBox.critical(self, "失敗", message)

    def _on_skipped(self, message: str) -> None:
        self._reset_download_button()
        self.progress.setValue(100)
        self.progress.setFormat("跳過")
        self.status.setText(message)
        QMessageBox.information(self, "已跳過", message)

    def _on_cancelled(self) -> None:
        self._reset_download_button()
        self.progress.setValue(0)
        self.progress.setFormat("已取消")
        self.status.setText("已取消下載")

    def _on_paused(self) -> None:
        self._reset_download_button()
        self.download_btn.setText("繼續下載")
        self.progress.setFormat("暫停")
        self.status.setText("已暫停，可按繼續下載。")

    def pause_download(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.pause()
            self.pause_btn.setEnabled(False)
            self.status.setText("正在暫停…")

    def cancel_download(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.pause_btn.setEnabled(False)
            self.cancel_btn.setEnabled(False)
            self.status.setText("正在取消…")

    def _reset_download_button(self) -> None:
        self.download_btn.setEnabled(True)
        self.download_btn.setText("開始下載")
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        if not self.batch_busy:
            self.batch_btn.setEnabled(True)

    def _restore_settings(self) -> None:
        saved_path = self.settings.value("custom_path", str(DEFAULT_DIR), type=str).strip()
        self.path_edit.setText(saved_path or str(DEFAULT_DIR))
        self.use_default_path.setChecked(self.settings.value("use_default_path", True, type=bool))
        file_format = self.settings.value("file_format", "影片 MP4", type=str)
        if file_format == "僅音訊 (MP3)":
            file_format = "音訊 MP3"
        if file_format in FORMATS:
            self.file_format.setCurrentText(file_format)
        quality = self.settings.value("quality", "1080p", type=str)
        if quality in VIDEO_QUALITIES:
            self.quality.setCurrentText(quality)
        bitrate = self.settings.value("audio_bitrate", "192 kbps", type=str)
        if bitrate in AUDIO_BITRATES:
            self.audio_bitrate.setCurrentText(bitrate)
        filename = self.settings.value("filename_template", "標題 [編號]", type=str)
        if filename in FILENAME_TEMPLATES:
            self.filename_combo.setCurrentText(filename)
        self.open_after.setChecked(self.settings.value("open_after", True, type=bool))
        self.prefer_h264.setChecked(self.settings.value("prefer_h264", True, type=bool))
        self.split_media_folders.setChecked(self.settings.value("split_media_folders", False, type=bool))
        self.minimize_to_tray.setChecked(self.settings.value("minimize_to_tray", True, type=bool))
        self.write_subtitles.setChecked(self.settings.value("write_subtitles", False, type=bool))
        subtitle_lang = self.settings.value("subtitle_lang", "中英", type=str)
        if subtitle_lang in SUBTITLE_LANGS:
            self.subtitle_lang.setCurrentText(subtitle_lang)
        self.write_thumbnail.setChecked(self.settings.value("write_thumbnail", False, type=bool))
        self.embed_metadata.setChecked(self.settings.value("embed_metadata", False, type=bool))
        self.skip_downloaded.setChecked(self.settings.value("skip_downloaded", True, type=bool))
        self.split_chapters.setChecked(self.settings.value("split_chapters", False, type=bool))
        self.sponsorblock.setChecked(self.settings.value("sponsorblock", False, type=bool))
        self.write_description.setChecked(self.settings.value("write_description", False, type=bool))
        self.wait_live.setChecked(self.settings.value("wait_live", False, type=bool))
        self.force_ipv4.setChecked(self.settings.value("force_ipv4", False, type=bool))
        self.proxy_edit.setText(self.settings.value("proxy", "", type=str))
        rate = self.settings.value("rate_limit", "不限速", type=str)
        if rate in RATE_LIMITS:
            self.rate_combo.setCurrentText(rate)
        retry = self.settings.value("retry_label", "2 次", type=str)
        if retry in RETRY_CHOICES:
            self.retry_combo.setCurrentText(retry)
        cookies_mode = self.settings.value("cookies_mode", "不使用", type=str)
        if cookies_mode in set(cookie_mode_choices()):
            self.cookies_mode.setCurrentText(cookies_mode)
        self.cookies_path.setText(self.settings.value("cookies_path", "", type=str))
        try:
            saved_parallel = int(self.settings.value("batch_max_parallel", 2))
        except (TypeError, ValueError):
            saved_parallel = 2
        saved_parallel = max(2, min(5, saved_parallel))
        self.parallel_combo.setCurrentText(str(saved_parallel))
        self.batch_max_parallel = saved_parallel
        try:
            channel_n = int(self.settings.value("channel_limit", 10))
        except (TypeError, ValueError):
            channel_n = 10
        if hasattr(self, "channel_limit"):
            nearest = min(CHANNEL_LIMITS, key=lambda item: abs(item - max(1, min(50, channel_n))))
            self.channel_limit.setCurrentText(f"{nearest} 支")
        if hasattr(self, "dark_theme"):
            self.dark_theme.blockSignals(True)
            self.dark_theme.setChecked(self.settings.value("dark_theme", False, type=bool))
            self.dark_theme.blockSignals(False)
            self._apply_theme()
        if hasattr(self, "advanced_toggle"):
            show_adv = self.settings.value("show_advanced", False, type=bool)
            if self.settings.value("show_extra", False, type=bool):
                show_adv = True
            self.advanced_toggle.blockSignals(True)
            self.advanced_toggle.setChecked(show_adv)
            self.advanced_toggle.blockSignals(False)
            self.advanced_box.setVisible(show_adv)
            self.advanced_toggle.setText("隱藏進階設定" if show_adv else "顯示進階設定")
        if hasattr(self, "batch_tools_toggle"):
            show_tools = self.settings.value("show_batch_tools", False, type=bool)
            self.batch_tools_toggle.blockSignals(True)
            self.batch_tools_toggle.setChecked(show_tools)
            self.batch_tools_toggle.blockSignals(False)
            self.batch_tools_box.setVisible(show_tools)
            self.batch_tools_toggle.setText("隱藏清單工具" if show_tools else "顯示清單工具")
        if hasattr(self, "tabs"):
            try:
                last_tab = int(self.settings.value("last_tab", 0))
            except (TypeError, ValueError):
                last_tab = 0
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(max(0, min(self.tabs.count() - 1, last_tab)))
            self.tabs.blockSignals(False)
        self._apply_placeholder_colors()

    def _restore_window_layout(self) -> None:
        geometry = self.settings.value("window_geometry")
        if geometry:
            self.restoreGeometry(geometry)
        if hasattr(self, "main_splitter"):
            state = self.settings.value("main_splitter")
            if state:
                self.main_splitter.restoreState(state)
            self.main_splitter.splitterMoved.connect(self._schedule_save_window_layout)
        if hasattr(self, "batch_split"):
            state = self.settings.value("batch_splitter")
            if state:
                self.batch_split.restoreState(state)
            self.batch_split.splitterMoved.connect(self._schedule_save_window_layout)
        self._layout_restored = True

    def _schedule_save_window_layout(self, *_args) -> None:
        if self._layout_restored:
            self._layout_save_timer.start(400)

    def _save_window_layout(self) -> None:
        if not self._layout_restored:
            return
        self.settings.setValue("window_geometry", self.saveGeometry())
        if hasattr(self, "main_splitter"):
            self.settings.setValue("main_splitter", self.main_splitter.saveState())
        if hasattr(self, "batch_split"):
            self.settings.setValue("batch_splitter", self.batch_split.saveState())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._schedule_save_window_layout()

    def _save_settings(self) -> None:
        if not hasattr(self, "parallel_combo"):
            return
        self.settings.setValue("use_default_path", self.use_default_path.isChecked())
        self.settings.setValue("custom_path", self.path_edit.text().strip())
        self.settings.setValue("file_format", self.file_format.currentText())
        self.settings.setValue("quality", self.quality.currentText())
        self.settings.setValue("audio_bitrate", self.audio_bitrate.currentText())
        self.settings.setValue("filename_template", self.filename_combo.currentText())
        self.settings.setValue("prefer_h264", self.prefer_h264.isChecked())
        self.settings.setValue("open_after", self.open_after.isChecked())
        self.settings.setValue("split_media_folders", self.split_media_folders.isChecked())
        self.settings.setValue("minimize_to_tray", self.minimize_to_tray.isChecked())
        if hasattr(self, "dark_theme"):
            self.settings.setValue("dark_theme", self.dark_theme.isChecked())
        if hasattr(self, "advanced_toggle"):
            self.settings.setValue("show_advanced", self.advanced_toggle.isChecked())
        if hasattr(self, "batch_tools_toggle"):
            self.settings.setValue("show_batch_tools", self.batch_tools_toggle.isChecked())
        if hasattr(self, "tabs"):
            self.settings.setValue("last_tab", self.tabs.currentIndex())
        self.settings.setValue("batch_max_parallel", self.batch_max_parallel)
        self.settings.setValue("write_subtitles", self.write_subtitles.isChecked())
        self.settings.setValue("subtitle_lang", self.subtitle_lang.currentText())
        self.settings.setValue("write_thumbnail", self.write_thumbnail.isChecked())
        self.settings.setValue("embed_metadata", self.embed_metadata.isChecked())
        self.settings.setValue("skip_downloaded", self.skip_downloaded.isChecked())
        self.settings.setValue("split_chapters", self.split_chapters.isChecked())
        self.settings.setValue("sponsorblock", self.sponsorblock.isChecked())
        self.settings.setValue("write_description", self.write_description.isChecked())
        self.settings.setValue("wait_live", self.wait_live.isChecked())
        self.settings.setValue("force_ipv4", self.force_ipv4.isChecked())
        self.settings.setValue("proxy", self.proxy_edit.text().strip())
        self.settings.setValue("rate_limit", self.rate_combo.currentText())
        self.settings.setValue("retry_label", self.retry_combo.currentText())
        self.settings.setValue("cookies_mode", self.cookies_mode.currentText())
        self.settings.setValue("cookies_path", self.cookies_path.text().strip())
        if hasattr(self, "channel_limit"):
            self.settings.setValue("channel_limit", self._channel_limit_n())

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasText() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        text = event.mimeData().text().strip()
        if not text and event.mimeData().hasUrls():
            text = "\n".join(url.toString() for url in event.mimeData().urls())
        if not text:
            return
        urls = parse_media_urls(text)
        if self.tabs.currentIndex() == 1 or len(urls) > 1:
            extra = "\n".join(urls) if urls else text
            current = self.batch_urls.toPlainText().strip()
            self.batch_urls.setPlainText(f"{current}\n{extra}".strip() if current else extra)
            self.tabs.setCurrentIndex(1)
            if urls:
                self._on_batch_urls_extracted(len(parse_media_urls(self.batch_urls.toPlainText())))
        else:
            self.url_edit.setText(urls[0] if urls else text.split()[0])
            self.tabs.setCurrentIndex(0)
        event.acceptProposedAction()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_settings()
        self._save_window_layout()
        self._write_queue()
        tray_ok = self.tray.isSystemTrayAvailable() if hasattr(self, "tray") else False
        if self.minimize_to_tray.isChecked() and tray_ok and not self._force_quit:
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self.tray.showMessage(
                    "仍在背景執行",
                    f"已縮小到{'選單列' if IS_MACOS else '系統列'}，下載會繼續。右鍵圖示可結束程式。",
                    QSystemTrayIcon.MessageIcon.Information,
                    5000,
                )
                self._tray_hint_shown = True
            return
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
        if self.batch_busy:
            self.stop_batch()
        self._force_quit = True
        event.accept()
        QApplication.quit()

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.windowIcon() or make_app_icon(), self)
        self.tray.setToolTip("Victor Youtube 下載器")
        menu = QMenu()
        show_act = QAction("顯示視窗", self)
        show_act.triggered.connect(self.show_from_tray)
        quit_act = QAction("結束", self)
        quit_act.triggered.connect(self._quit_app)
        menu.addAction(show_act)
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason) -> None:
        if reason in {QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick}:
            self.show_from_tray()

    def show_from_tray(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def _quit_app(self) -> None:
        self._force_quit = True
        self._save_settings()
        self._write_queue()
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
        if self.batch_busy:
            self.stop_batch()
        QApplication.quit()

    def _notify_batch_done(self, summary: str) -> None:
        if self.tray.isSystemTrayAvailable():
            self.tray.showMessage("批量完成", summary, QSystemTrayIcon.MessageIcon.Information, 8000)
        else:
            QMessageBox.information(self, "批量完成", summary)

    def _schedule_save_queue(self) -> None:
        self.queue_timer.start(400)

    def _write_queue(self) -> None:
        items = [
            row.to_dict()
            for row in self.batch_items
            if row.state != "success"
        ]
        save_json_list(QUEUE_FILE, items)

    def _restore_queue(self) -> None:
        for data in load_json_list(QUEUE_FILE):
            url = str(data.get("url") or "").strip()
            if not url:
                continue
            state = data.get("state") or "waiting"
            if state == "success":
                continue
            self._append_batch_item(
                url,
                data.get("title") or "",
                data.get("duration") or "",
                data.get("format") or "跟隨設定",
                data.get("quality") or "跟隨設定",
                state if state in {"waiting", "failed", "skipped"} else "waiting",
                data.get("output_path") or "",
                fetch_title=not (data.get("title") and data.get("duration")),
            )
        if self.batch_items:
            self._update_batch_summary()

    def _add_history(self, title: str, url: str, filepath: str) -> None:
        entry = {
            "when": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "title": title or url,
            "url": url,
            "path": filepath or "",
        }
        self.history.insert(0, entry)
        self.history = self.history[:200]
        save_json_list(HISTORY_FILE, self.history)
        self._refresh_history_table()

    def _load_history(self) -> None:
        self.history = load_json_list(HISTORY_FILE)[:200]
        self._refresh_history_table()

    def _refresh_history_table(self) -> None:
        self.history_table.setRowCount(len(self.history))
        for index, entry in enumerate(self.history):
            self.history_table.setItem(index, 0, QTableWidgetItem(str(entry.get("when") or "")))
            self.history_table.setItem(index, 1, QTableWidgetItem(str(entry.get("title") or "")))
            self.history_table.setItem(index, 2, QTableWidgetItem(str(entry.get("path") or "")))
        if hasattr(self, "history_pages"):
            self.history_pages.setCurrentIndex(0 if not self.history else 1)

    def _open_selected_history(self) -> None:
        row = self.history_table.currentRow()
        if row < 0 or row >= len(self.history):
            QMessageBox.information(self, "請先選取", "請先在紀錄表選一筆。")
            return
        path = self.history[row].get("path") or ""
        if path:
            open_local_path(path)
        else:
            open_output_folder(self.current_save_dir())

    def clear_history(self) -> None:
        if QMessageBox.question(self, "清空紀錄", "確定清空下載紀錄？") != QMessageBox.StandardButton.Yes:
            return
        self.history = []
        save_json_list(HISTORY_FILE, [])
        self._refresh_history_table()

    def update_ytdlp(self) -> None:
        if self.update_worker and self.update_worker.isRunning():
            return
        self.update_ytdlp_btn.setEnabled(False)
        self.ytdlp_status.setText("正在更新 yt-dlp…")
        self.update_worker = UpdateYtDlpWorker()
        self.update_worker.status.connect(self.ytdlp_status.setText)
        self.update_worker.finished_ok.connect(self._on_ytdlp_updated)
        self.update_worker.failed.connect(self._on_ytdlp_update_failed)
        self.update_worker.start()

    def _on_ytdlp_updated(self, version: str) -> None:
        self.update_ytdlp_btn.setEnabled(True)
        self.ytdlp_status.setText(f"已下載 yt-dlp {version}，請關閉後再開啟本程式。")
        QMessageBox.information(
            self,
            "yt-dlp 已更新",
            f"已下載 yt-dlp {version}。\n請關閉程式後再開啟，才會使用新版本。",
        )

    def _on_ytdlp_update_failed(self, message: str) -> None:
        self.update_ytdlp_btn.setEnabled(True)
        self.ytdlp_status.setText(f"更新失敗：{message}")
        QMessageBox.warning(self, "更新失敗", message)

    def check_app_update(self, silent: bool = False) -> None:
        if self.check_update_worker and self.check_update_worker.isRunning():
            return
        self._update_check_silent = silent
        if not silent:
            self.check_app_btn.setEnabled(False)
            self.ytdlp_status.setText("正在檢查程式更新…")
        self.check_update_worker = CheckAppUpdateWorker()
        self.check_update_worker.newer.connect(self._on_app_update_newer)
        self.check_update_worker.up_to_date.connect(self._on_app_up_to_date)
        self.check_update_worker.failed.connect(self._on_app_update_failed)
        self.check_update_worker.start()

    def _on_app_update_newer(self, version: str, url: str) -> None:
        if hasattr(self, "check_app_btn"):
            self.check_app_btn.setEnabled(True)
        self.ytdlp_status.setText(f"有新版本 v{version}（目前 v{APP_VERSION}）")
        if self._update_check_silent and self.tray.isSystemTrayAvailable():
            self.tray.showMessage(
                "有新版本",
                f"GitHub 上有 v{version}，可到發布頁下載。",
                QSystemTrayIcon.MessageIcon.Information,
                8000,
            )
            return
        box = QMessageBox(self)
        box.setWindowTitle("有新版本")
        box.setText(f"目前是 v{APP_VERSION}，GitHub 上有 v{version}。")
        open_btn = box.addButton("打開下載頁", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("稍後", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl(url or GITHUB_RELEASES))

    def _on_app_up_to_date(self) -> None:
        if hasattr(self, "check_app_btn"):
            self.check_app_btn.setEnabled(True)
        self.ytdlp_status.setText(f"目前 yt-dlp：{ytdlp_version()}　本程式 v{APP_VERSION} 已是最新")
        if not self._update_check_silent:
            QMessageBox.information(self, "已是最新", f"本程式 v{APP_VERSION} 已是最新版本。")

    def _on_app_update_failed(self, message: str) -> None:
        if hasattr(self, "check_app_btn"):
            self.check_app_btn.setEnabled(True)
        if self._update_check_silent:
            return
        self.ytdlp_status.setText(f"檢查更新失敗：{message}")
        QMessageBox.warning(self, "檢查更新失敗", message)


def launch_gui() -> int:
    DEFAULT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(ui_stylesheet())
    app.setQuitOnLastWindowClosed(False)
    font = QFont(ui_font_family(), 10)
    app.setFont(font)
    window = YouTubeDownloaderWindow()
    window.show()
    return app.exec()


def cli_download(url: str, quality: str, file_format: str, save_dir: Path) -> int:
    if not is_download_url(url):
        print("請提供 http(s) 影片連結。", file=sys.stderr)
        return 1
    save_dir.mkdir(parents=True, exist_ok=True)
    options = {
        "quality": quality,
        "file_format": file_format,
        "filename_template": "標題 [編號]",
        "rate_limit": "不限速",
        "write_subtitles": False,
        "subtitle_lang": "中英",
        "write_thumbnail": False,
        "embed_metadata": False,
        "skip_downloaded": False,
        "retries": 1,
        "auth_opts": {},
        "clip_section": None,
        "split_chapters": False,
        "sponsorblock": False,
        "prefer_h264": True,
        "audio_bitrate": "192 kbps",
        "write_description": False,
        "wait_live": False,
        "force_ipv4": False,
        "proxy": "",
    }
    opts = build_ydl_opts(save_dir, options)
    opts["quiet"] = False
    opts["noprogress"] = False
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    title = (info or {}).get("title") or "影片"
    print(f"下載完成：{title}")
    print(f"已存到：{save_dir}")
    return 0


def main() -> None:
    if getattr(sys, "frozen", False):
        raise SystemExit(launch_gui())

    parser = argparse.ArgumentParser(description="下載影片到本機")
    parser.add_argument("url", nargs="?", help="影片連結；省略則開啟視窗")
    parser.add_argument("-q", "--quality", choices=list(VIDEO_QUALITIES), default="1080p")
    parser.add_argument("-f", "--format", dest="file_format", choices=list(FORMATS), default="影片 MP4")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_DIR, help="儲存資料夾")
    args = parser.parse_args()
    DEFAULT_DIR.mkdir(parents=True, exist_ok=True)
    if args.url:
        try:
            raise SystemExit(cli_download(args.url, args.quality, args.file_format, args.output))
        except yt_dlp.utils.DownloadError as exc:
            print(f"下載失敗：{exc}", file=sys.stderr)
            raise SystemExit(1) from exc
    raise SystemExit(launch_gui())


if __name__ == "__main__":
    main()

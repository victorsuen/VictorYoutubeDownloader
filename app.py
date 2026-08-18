#!/usr/bin/env python3
"""YouTube downloader with a Qt desktop UI."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yt_dlp
from PySide6.QtCore import QSettings, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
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

VIDEO_QUALITIES = {
    "最佳畫質": "bv*+ba/b",
    "4K": "bv*[height<=2160]+ba/b[height<=2160]/b",
    "1080p": "bv*[height<=1080]+ba/b[height<=1080]/b",
    "720p": "bv*[height<=720]+ba/b[height<=720]/b",
    "480p": "bv*[height<=480]+ba/b[height<=480]/b",
}

FORMATS = {
    "影片 MP4": {"kind": "video", "ext": "mp4"},
    "音訊 MP3": {"kind": "audio", "codec": "mp3", "quality": "192"},
    "音訊 M4A": {"kind": "audio", "codec": "m4a", "quality": "192"},
    "音訊 WAV": {"kind": "audio", "codec": "wav", "quality": "0"},
}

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
    padding-bottom: 2px;
}
QLabel#muted { color: #52697a; }
QLabel#pathHint {
    color: #3f5b68;
    padding: 2px 0 6px 0;
}
QLabel#videoTitle {
    font-size: 12pt;
    font-weight: 700;
    color: #0d6f63;
}
QLabel#fieldLabel {
    color: #3f5b68;
    font-weight: 600;
    padding: 0 0 4px 0;
}
QLabel#sectionLabel {
    font-size: 12pt;
    font-weight: 700;
    color: #102a27;
    padding-bottom: 4px;
}
QFrame#panel {
    background: #f7f6f2;
    border: 1px solid #c4c1b8;
    border-radius: 12px;
}
QPushButton {
    min-height: 36px;
    min-width: 96px;
    padding: 8px 16px;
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
    min-height: 30px;
    min-width: 64px;
    padding: 4px 10px;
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
    min-height: 38px;
    padding: 6px 12px;
    border: 1px solid #aaa69d;
    border-radius: 8px;
    background: #ffffff;
    selection-background-color: #128576;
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
QCheckBox { spacing: 10px; min-height: 32px; padding: 4px 0; }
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
    padding: 8px;
    selection-background-color: #128576;
}
QFrame#batchItem {
    background: #ffffff;
    border: 1px solid #d5d1c8;
    border-radius: 10px;
}
"""


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def ffmpeg_location() -> str | None:
    names = ("ffmpeg.exe", "ffmpeg")
    folders = [app_dir(), app_dir() / "_internal"]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        folders.append(Path(meipass))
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
    opts: dict = {
        "outtmpl": str(save_path / template),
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
        post.append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": selected["codec"],
                "preferredquality": selected["quality"],
            }
        )
    else:
        opts["format"] = VIDEO_QUALITIES[options["quality"]]
        opts["merge_output_format"] = "mp4"
    if options.get("write_subtitles"):
        opts["writesubtitles"] = True
        opts["writeautomaticsub"] = True
        opts["subtitleslangs"] = SUBTITLE_LANGS.get(options.get("subtitle_lang") or "中英", SUBTITLE_LANGS["中英"])
        opts["subtitlesformat"] = "srt"
        if selected["kind"] == "video":
            post.append({"key": "FFmpegEmbedSubtitle"})
    if options.get("embed_metadata"):
        post.append({"key": "FFmpegMetadata", "add_metadata": True})
        post.append({"key": "EmbedThumbnail", "already_have_thumbnail": True})
    if post:
        opts["postprocessors"] = post
    return opts


class DownloadWorker(QThread):
    progress = Signal(float, str)
    succeeded = Signal(str, str)
    failed = Signal(str)
    skipped = Signal(str)
    cancelled = Signal()

    def __init__(self, url: str, save_path: Path, options: dict) -> None:
        super().__init__()
        self.url = url
        self.save_path = save_path
        self.options = options
        self._cancel = False

    def cancel(self) -> None:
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
            if self._cancel:
                self.cancelled.emit()
                return
            try:
                opts = build_ydl_opts(self.save_path, self.options, self._on_progress)
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(self.url, download=True)
                if self._cancel:
                    self.cancelled.emit()
                    return
                title = (info or {}).get("title") or "影片"
                self.succeeded.emit(title, str(self.save_path))
                return
            except DownloadCancelled:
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
        if self._cancel:
            self.cancelled.emit()
        else:
            self.failed.emit(last_error)

    def _on_progress(self, data: dict) -> None:
        if self._cancel:
            raise DownloadCancelled("已取消")
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            done = data.get("downloaded_bytes") or 0
            percent = (done / total * 100) if total else 0
            speed = data.get("speed")
            speed_text = f"  {speed / 1024 / 1024:.1f} MB/s" if speed else ""
            filename = Path(str(data.get("filename") or "")).name
            self.progress.emit(percent, f"下載中 {percent:.0f}%{speed_text}  {filename}")
        elif status == "finished":
            self.progress.emit(100, "正在處理檔案（合併影片／音訊）…")
        elif status == "processing":
            self.progress.emit(100, "正在轉換格式…")


class PreviewWorker(QThread):
    ready = Signal(str)
    failed = Signal()

    def __init__(self, url: str, auth_opts: dict | None = None) -> None:
        super().__init__()
        self.url = url
        self.auth_opts = auth_opts or {}

    def run(self) -> None:
        try:
            opts = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "skip_download": True,
                **youtube_compat_opts(),
                **self.auth_opts,
            }
            ffmpeg_dir = ffmpeg_location()
            if ffmpeg_dir:
                opts["ffmpeg_location"] = ffmpeg_dir
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(self.url, download=False)
            title = (info or {}).get("title") or ""
            duration = (info or {}).get("duration")
            extra = ""
            if isinstance(duration, (int, float)) and duration:
                minutes, seconds = divmod(int(duration), 60)
                extra = f"  ·  {minutes}:{seconds:02d}"
            if title:
                self.ready.emit(f"{title}{extra}")
            else:
                self.failed.emit()
        except Exception:
            self.failed.emit()


class ResolveListWorker(QThread):
    item_ready = Signal(str, str)
    status = Signal(str)
    failed = Signal(str)
    finished_ok = Signal(int)

    def __init__(self, urls: list[str], auth_opts: dict | None = None) -> None:
        super().__init__()
        self.urls = urls
        self.auth_opts = auth_opts or {}

    def run(self) -> None:
        added = 0
        try:
            for url in self.urls:
                if is_playlist_url(url):
                    self.status.emit("正在展開播放清單…")
                    added += self._expand_playlist(url)
                else:
                    self.item_ready.emit(url, "")
                    added += 1
            self.finished_ok.emit(added)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def _expand_playlist(self, url: str) -> int:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": True,
            "noplaylist": False,
            "skip_download": True,
            **youtube_compat_opts(),
            **self.auth_opts,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        entries = list((info or {}).get("entries") or [])
        if not entries:
            self.item_ready.emit(url, (info or {}).get("title") or "")
            return 1
        count = 0
        for entry in entries[:PLAYLIST_CAP]:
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
            self.item_ready.emit(entry_url, entry.get("title") or "")
            count += 1
        return count


class BatchUrlEdit(QTextEdit):
    urls_extracted = Signal(int)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        text = source.text() if source is not None else ""
        urls = parse_youtube_urls(text)
        if urls:
            existing = parse_youtube_urls(self.toPlainText())
            merged = parse_youtube_urls("\n".join(existing + urls))
            self.setPlainText("\n".join(merged))
            self.urls_extracted.emit(len(merged))
            return
        super().insertFromMimeData(source)


class BatchItemRow(QFrame):
    remove_clicked = Signal(object)
    skip_clicked = Signal(object)
    retry_clicked = Signal(object)

    def __init__(self, index: int, url: str, title: str = "") -> None:
        super().__init__()
        self.index = index
        self.url = url
        self.video_id = youtube_video_id(url)
        self.title = title or url
        self.state = "waiting"
        self.setObjectName("batchItem")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        head = QHBoxLayout()
        self.title_label = QLabel(self._title_text())
        self.title_label.setWordWrap(True)
        self.title_label.setObjectName("fieldLabel")
        head.addWidget(self.title_label, 1)
        self.remove_btn = QPushButton("移走")
        self.remove_btn.setObjectName("small")
        self.remove_btn.clicked.connect(lambda: self.remove_clicked.emit(self))
        head.addWidget(self.remove_btn)
        self.skip_btn = QPushButton("跳過")
        self.skip_btn.setObjectName("small")
        self.skip_btn.clicked.connect(lambda: self.skip_clicked.emit(self))
        self.skip_btn.hide()
        head.addWidget(self.skip_btn)
        self.retry_btn = QPushButton("重試")
        self.retry_btn.setObjectName("small")
        self.retry_btn.clicked.connect(lambda: self.retry_clicked.emit(self))
        self.retry_btn.hide()
        head.addWidget(self.retry_btn)
        layout.addLayout(head)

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

    def _title_text(self) -> str:
        return f"{self.index + 1}. {self.title}"

    def set_index(self, index: int) -> None:
        self.index = index
        self.title_label.setText(self._title_text())

    def set_title(self, title: str) -> None:
        if title:
            self.title = title
            self.title_label.setText(self._title_text())

    def set_waiting(self, message: str = "已加入清單") -> None:
        self.state = "waiting"
        self.progress.setValue(0)
        self.progress.setFormat("等待中")
        self.status.setText(message)
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.retry_btn.hide()

    def set_running(self) -> None:
        self.state = "running"
        self.progress.setValue(0)
        self.progress.setFormat("0%")
        self.status.setText("正在讀取影片資訊…")
        self.remove_btn.setEnabled(False)
        self.skip_btn.show()
        self.retry_btn.hide()

    def set_progress(self, percent: float, message: str) -> None:
        value = max(0, min(100, int(percent)))
        self.progress.setValue(value)
        self.progress.setFormat(f"{value}%")
        self.status.setText(message)

    def set_success(self, title: str) -> None:
        self.state = "success"
        self.set_title(title)
        self.progress.setValue(100)
        self.progress.setFormat("100%")
        self.status.setText("下載完成")
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.retry_btn.hide()

    def set_failed(self, message: str) -> None:
        self.state = "failed"
        self.progress.setValue(0)
        self.progress.setFormat("失敗")
        self.status.setText(message)
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.retry_btn.show()

    def set_skipped(self, message: str) -> None:
        self.state = "skipped"
        self.progress.setValue(100)
        self.progress.setFormat("跳過")
        self.status.setText(message)
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.retry_btn.show()

    def set_cancelled(self) -> None:
        self.state = "waiting"
        self.progress.setValue(0)
        self.progress.setFormat("已停止")
        self.status.setText("已停止，可再按開始")
        self.remove_btn.setEnabled(True)
        self.skip_btn.hide()
        self.retry_btn.hide()


class YouTubeDownloaderWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Victor Youtube 下載器")
        self.resize(1180, 720)
        self.setMinimumSize(960, 600)
        self.settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
        self.worker: DownloadWorker | None = None
        self.preview_worker: PreviewWorker | None = None
        self.resolve_worker: ResolveListWorker | None = None
        self.batch_items: list[BatchItemRow] = []
        self.batch_queue: list[BatchItemRow] = []
        self.batch_workers: dict[BatchItemRow, DownloadWorker] = {}
        self.batch_running = 0
        self.batch_busy = False
        self.batch_stop = False
        self.batch_max_parallel = 2
        self.batch_ok = 0
        self.batch_fail = 0
        self.batch_skip = 0
        self._preview_token = 0
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self._fetch_preview)
        self._build_ui()
        self._restore_settings()
        self._apply_default_path_state()
        self._on_format_changed()
        self.url_edit.setFocus()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("scrollContent")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        settings_scroll = QScrollArea()
        settings_scroll.setObjectName("contentScroll")
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        settings_scroll.setWidget(self._build_settings_panel())
        settings_scroll.setMinimumWidth(320)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_single_tab(), "單支下載")
        self.tabs.addTab(self._build_batch_tab(), "批量下載")
        self.tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        splitter.addWidget(settings_scroll)
        splitter.addWidget(self.tabs)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([360, 820])
        layout.addWidget(splitter)
        self.setCentralWidget(root)
        self.setAcceptDrops(True)

    def _build_settings_panel(self) -> QFrame:
        settings_panel = self._panel()
        settings_layout = QVBoxLayout(settings_panel)
        settings_layout.setContentsMargins(18, 18, 18, 18)
        settings_layout.setSpacing(10)

        title = QLabel("Victor Youtube 下載器")
        title.setObjectName("title")
        title.setWordWrap(True)
        self._keep_natural_height(title)
        settings_layout.addWidget(title)
        settings_layout.addWidget(self._section_label("下載設定"))

        self.file_format = self._combo("檔案格式", list(FORMATS), "影片 MP4")
        self.file_format.currentTextChanged.connect(self._on_format_changed)
        self.quality = self._combo("畫質", list(VIDEO_QUALITIES), "1080p")
        self.filename_combo = self._combo("檔名", list(FILENAME_TEMPLATES), "標題 [編號]")
        settings_layout.addLayout(self._labeled("檔案格式", self.file_format))
        settings_layout.addLayout(self._labeled("畫質", self.quality))
        settings_layout.addLayout(self._labeled("檔名", self.filename_combo))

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
        path_row.setSpacing(8)
        self.browse_btn = QPushButton("選擇資料夾")
        self.browse_btn.setObjectName("small")
        self.browse_btn.clicked.connect(self.choose_folder)
        self.open_folder_btn = QPushButton("打開資料夾")
        self.open_folder_btn.setObjectName("small")
        self.open_folder_btn.clicked.connect(self.open_folder)
        path_row.addWidget(self.browse_btn, 1)
        path_row.addWidget(self.open_folder_btn, 1)
        settings_layout.addLayout(path_row)

        self.open_after = QCheckBox("下載完成後開啟資料夾")
        self.open_after.setChecked(True)
        self._keep_natural_height(self.open_after)
        self.open_after.toggled.connect(self._save_settings)
        settings_layout.addWidget(self.open_after)

        settings_layout.addWidget(self._section_label("進階"))
        self.write_subtitles = QCheckBox("下載字幕")
        self.subtitle_lang = QComboBox()
        self.subtitle_lang.addItems(list(SUBTITLE_LANGS))
        self.subtitle_lang.setCurrentText("中英")
        self.write_thumbnail = QCheckBox("另存縮圖")
        self.embed_metadata = QCheckBox("寫入封面／資訊")
        self.skip_downloaded = QCheckBox("略過已下載")
        settings_layout.addWidget(self.write_subtitles)
        settings_layout.addLayout(self._labeled("字幕語言", self.subtitle_lang))
        settings_layout.addWidget(self.write_thumbnail)
        settings_layout.addWidget(self.embed_metadata)
        settings_layout.addWidget(self.skip_downloaded)

        self.rate_combo = QComboBox()
        self.rate_combo.addItems(list(RATE_LIMITS))
        self.retry_combo = QComboBox()
        self.retry_combo.addItems(list(RETRY_CHOICES))
        self.retry_combo.setCurrentText("2 次")
        settings_layout.addLayout(self._labeled("限速", self.rate_combo))
        settings_layout.addLayout(self._labeled("失敗重試", self.retry_combo))

        self.cookies_mode = QComboBox()
        self.cookies_mode.addItems(["不使用", "Chrome", "Edge", "cookies.txt"])
        settings_layout.addLayout(self._labeled("Cookies", self.cookies_mode))
        cookies_row = QHBoxLayout()
        cookies_row.setSpacing(8)
        self.cookies_path = QLineEdit()
        self.cookies_path.setPlaceholderText("cookies.txt")
        self.cookies_browse = QPushButton("選擇")
        self.cookies_browse.setObjectName("small")
        self.cookies_browse.clicked.connect(self.choose_cookies)
        cookies_row.addWidget(self.cookies_path, 1)
        cookies_row.addWidget(self.cookies_browse)
        settings_layout.addLayout(cookies_row)
        settings_layout.addStretch(1)

        for widget in (
            self.file_format,
            self.quality,
            self.filename_combo,
            self.subtitle_lang,
            self.rate_combo,
            self.retry_combo,
            self.cookies_mode,
        ):
            widget.currentTextChanged.connect(self._save_settings)
        for box in (self.write_subtitles, self.write_thumbnail, self.embed_metadata, self.skip_downloaded):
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
        self.url_edit.setPlaceholderText("https://www.youtube.com/watch?v=…")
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

        clip_row = QHBoxLayout()
        clip_row.setSpacing(12)
        self.clip_start = QLineEdit()
        self.clip_start.setPlaceholderText("開始 例如 1:23")
        self.clip_end = QLineEdit()
        self.clip_end.setPlaceholderText("結束 例如 2:10")
        clip_row.addLayout(self._labeled("只截這一段（可留空）", self.clip_start), 1)
        clip_row.addLayout(self._labeled(" ", self.clip_end), 1)
        link_layout.addLayout(clip_row)
        layout.addWidget(link_panel, 0)

        self.download_btn = QPushButton("開始下載")
        self.download_btn.setObjectName("primary")
        self.download_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.download_btn.clicked.connect(self.start_download)
        layout.addWidget(self.download_btn)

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
        layout.setSpacing(12)

        left = QWidget()
        left.setMinimumWidth(280)
        left.setMaximumWidth(380)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        left_layout.addWidget(self._section_label("加入連結"))
        hint = QLabel("可貼上一至多個連結，每行一個，然後按加入清單。播放清單會自動展開。")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        left_layout.addWidget(hint)

        self.batch_urls = BatchUrlEdit()
        self.batch_urls.setPlaceholderText("每行一個 YouTube 連結")
        self.batch_urls.setMinimumHeight(120)
        self.batch_urls.urls_extracted.connect(self._on_batch_urls_extracted)
        left_layout.addWidget(self.batch_urls, 1)

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        paste_btn = QPushButton("貼上")
        paste_btn.setObjectName("small")
        paste_btn.clicked.connect(self.paste_batch_clipboard)
        add_row.addWidget(paste_btn)
        add_list_btn = QPushButton("加入清單")
        add_list_btn.setObjectName("primary")
        add_list_btn.clicked.connect(self.add_pasted_to_list)
        add_row.addWidget(add_list_btn, 1)
        left_layout.addLayout(add_row)

        single_row = QHBoxLayout()
        single_row.setSpacing(8)
        self.batch_single_edit = QLineEdit()
        self.batch_single_edit.setPlaceholderText("再加一支連結")
        self.batch_single_edit.returnPressed.connect(self.add_single_to_list)
        single_row.addWidget(self.batch_single_edit, 1)
        add_one_btn = QPushButton("加入單項")
        add_one_btn.setObjectName("small")
        add_one_btn.clicked.connect(self.add_single_to_list)
        single_row.addWidget(add_one_btn)
        left_layout.addLayout(single_row)

        run_row = QHBoxLayout()
        run_row.setSpacing(8)
        parallel_label = QLabel("同時下載")
        parallel_label.setObjectName("fieldLabel")
        run_row.addWidget(parallel_label)
        self.parallel_combo = QComboBox()
        self.parallel_combo.addItems(["2", "3", "4", "5"])
        self.parallel_combo.setCurrentText("2")
        self.parallel_combo.setMinimumWidth(64)
        self.parallel_combo.currentTextChanged.connect(self._on_parallel_changed)
        run_row.addWidget(self.parallel_combo)
        run_row.addStretch(1)
        clear_btn = QPushButton("清空清單")
        clear_btn.setObjectName("small")
        clear_btn.clicked.connect(self.clear_batch)
        run_row.addWidget(clear_btn)
        left_layout.addLayout(run_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.batch_btn = QPushButton("開始批量下載")
        self.batch_btn.setObjectName("primary")
        self.batch_btn.clicked.connect(self.start_batch)
        self.batch_stop_btn = QPushButton("停止")
        self.batch_stop_btn.setObjectName("danger")
        self.batch_stop_btn.setEnabled(False)
        self.batch_stop_btn.clicked.connect(self.stop_batch)
        action_row.addWidget(self.batch_btn, 1)
        action_row.addWidget(self.batch_stop_btn)
        left_layout.addLayout(action_row)

        self.batch_summary = QLabel("清單是空的。貼上連結後按加入清單。")
        self.batch_summary.setObjectName("muted")
        self.batch_summary.setWordWrap(True)
        left_layout.addWidget(self.batch_summary)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        right_layout.addWidget(self._section_label("批量清單"))
        self.batch_list = QWidget()
        self.batch_list_layout = QVBoxLayout(self.batch_list)
        self.batch_list_layout.setContentsMargins(0, 0, 0, 0)
        self.batch_list_layout.setSpacing(10)
        self.batch_list_layout.addStretch(1)
        batch_scroll = QScrollArea()
        batch_scroll.setWidgetResizable(True)
        batch_scroll.setFrameShape(QFrame.Shape.NoFrame)
        batch_scroll.setWidget(self.batch_list)
        right_layout.addWidget(batch_scroll, 1)

        layout.addWidget(left, 0)
        layout.addWidget(right, 1)
        return tab

    @staticmethod
    def _keep_natural_height(widget: QWidget) -> None:
        widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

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
        box.setSpacing(4)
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
        self._save_settings()

    def _on_parallel_changed(self, text: str = "") -> None:
        try:
            value = int(text or self.parallel_combo.currentText())
        except ValueError:
            value = 2
        self.batch_max_parallel = max(2, min(5, value))
        self._save_settings()
        if self.batch_busy:
            self._start_next_batch_jobs()

    def current_save_dir(self) -> Path:
        if self.use_default_path.isChecked():
            return DEFAULT_DIR
        custom = self.path_edit.text().strip()
        return Path(custom) if custom else DEFAULT_DIR

    def _apply_default_path_state(self) -> None:
        using_default = self.use_default_path.isChecked()
        self.path_edit.setDisabled(using_default)
        self.browse_btn.setDisabled(using_default)
        if using_default:
            self.path_hint.setText(f"預設路徑：{DEFAULT_DIR}")
        else:
            shown = self.path_edit.text().strip() or "尚未選擇"
            self.path_hint.setText(f"自訂路徑：{shown}")

    def auth_opts(self) -> dict:
        mode = self.cookies_mode.currentText()
        if mode == "Chrome":
            return {"cookiesfrombrowser": ("chrome",)}
        if mode == "Edge":
            return {"cookiesfrombrowser": ("edge",)}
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
            "rate_limit": self.rate_combo.currentText(),
            "write_subtitles": self.write_subtitles.isChecked(),
            "subtitle_lang": self.subtitle_lang.currentText(),
            "write_thumbnail": self.write_thumbnail.isChecked(),
            "embed_metadata": self.embed_metadata.isChecked(),
            "skip_downloaded": self.skip_downloaded.isChecked(),
            "retries": RETRY_CHOICES.get(self.retry_combo.currentText(), 2),
            "auth_opts": self.auth_opts(),
            "clip_section": section,
        }

    def _on_url_changed(self, _text: str) -> None:
        self.preview_timer.start(450)
        url = self.url_edit.text().strip()
        if YOUTUBE_RE.search(url):
            self.video_title.setText("正在讀取影片名稱…")
            self.video_title.setStyleSheet("")
        else:
            self.video_title.setText("貼上 YouTube 連結後會顯示影片名稱")
            self.video_title.setStyleSheet("")

    def _fetch_preview(self) -> None:
        url = self.url_edit.text().strip()
        if not YOUTUBE_RE.search(url):
            return
        self._preview_token += 1
        token = self._preview_token
        self.preview_worker = PreviewWorker(url, self.auth_opts())
        self.preview_worker.ready.connect(lambda title, t=token: self._show_preview(title) if t == self._preview_token else None)
        self.preview_worker.failed.connect(
            lambda t=token: self.video_title.setText("已辨識連結，下載時會取得完整資訊") if t == self._preview_token else None
        )
        self.preview_worker.start()

    def _show_preview(self, title: str) -> None:
        self.video_title.setText(title)
        self.video_title.setStyleSheet("font-size: 12pt; font-weight: 700; color: #0d6f63;")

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
        urls = parse_youtube_urls(text)
        if not urls:
            QMessageBox.information(self, "找不到連結", "剪貼簿裡沒有 YouTube 連結。")
            return
        existing = parse_youtube_urls(self.batch_urls.toPlainText())
        merged = parse_youtube_urls("\n".join(existing + urls))
        self.batch_urls.setPlainText("\n".join(merged))
        self._on_batch_urls_extracted(len(merged))

    def add_pasted_to_list(self) -> None:
        urls = parse_youtube_urls(self.batch_urls.toPlainText())
        if not urls:
            QMessageBox.warning(self, "缺少連結", "請先貼上 YouTube 連結。")
            return
        self._enqueue_urls_for_list(urls)
        self.batch_urls.clear()

    def add_single_to_list(self) -> None:
        text = self.batch_single_edit.text().strip()
        urls = parse_youtube_urls(text) if text else []
        if not urls and text and YOUTUBE_RE.search(text):
            urls = [text]
        if not urls:
            QMessageBox.warning(self, "缺少連結", "請貼上有效的 YouTube 連結。")
            return
        self._enqueue_urls_for_list(urls)
        self.batch_single_edit.clear()

    def _enqueue_urls_for_list(self, urls: list[str]) -> None:
        playlists = [url for url in urls if is_playlist_url(url)]
        singles = [url for url in urls if not is_playlist_url(url)]
        added = 0
        for url in singles:
            if self._append_batch_item(url):
                added += 1
        if playlists:
            self.batch_summary.setText("正在展開播放清單…")
            self.resolve_worker = ResolveListWorker(playlists, self.auth_opts())
            self.resolve_worker.item_ready.connect(self._on_resolved_item)
            self.resolve_worker.status.connect(self.batch_summary.setText)
            self.resolve_worker.failed.connect(lambda message: QMessageBox.warning(self, "播放清單", message))
            self.resolve_worker.finished_ok.connect(lambda count: self._after_resolve(count, added))
            self.resolve_worker.start()
            return
        self._update_batch_summary()
        if added:
            self.batch_summary.setText(f"已加入 {added} 支到清單，可繼續新增或按開始。")

    def _on_resolved_item(self, url: str, title: str) -> None:
        self._append_batch_item(url, title)

    def _after_resolve(self, resolved: int, singles: int) -> None:
        self._update_batch_summary()
        self.batch_summary.setText(f"已加入清單：單項 {singles}、播放清單展開 {resolved}。可繼續新增或按開始。")

    def _append_batch_item(self, url: str, title: str = "") -> bool:
        video_id = youtube_video_id(url)
        for row in self.batch_items:
            if video_id and row.video_id == video_id:
                return False
            if row.url == url:
                return False
        row = BatchItemRow(len(self.batch_items), url, title)
        row.remove_clicked.connect(self._remove_batch_item)
        row.skip_clicked.connect(self._skip_batch_item)
        row.retry_clicked.connect(self._retry_batch_item)
        self.batch_items.append(row)
        self.batch_list_layout.insertWidget(len(self.batch_items) - 1, row)
        if self.batch_busy and not self.batch_stop:
            self.batch_queue.append(row)
            self._start_next_batch_jobs()
        self._update_batch_summary()
        return True

    def _remove_batch_item(self, row: BatchItemRow) -> None:
        if row.state == "running":
            QMessageBox.information(self, "進行中", "這支正在下載，請先跳過或停止。")
            return
        if row in self.batch_queue:
            self.batch_queue.remove(row)
        self.batch_items.remove(row)
        self.batch_list_layout.removeWidget(row)
        row.deleteLater()
        for index, item in enumerate(self.batch_items):
            item.set_index(index)
        self._update_batch_summary()

    def _skip_batch_item(self, row: BatchItemRow) -> None:
        worker = self.batch_workers.get(row)
        if worker and worker.isRunning():
            worker.cancel()
        row.set_skipped("已跳過")
        self.batch_skip += 1
        self._update_batch_summary()

    def _retry_batch_item(self, row: BatchItemRow) -> None:
        row.set_waiting("等待重試")
        if self.batch_busy:
            if row not in self.batch_queue:
                self.batch_queue.append(row)
            self._start_next_batch_jobs()
        self._update_batch_summary()

    def clear_batch(self) -> None:
        if self.batch_busy:
            QMessageBox.information(self, "進行中", "請先停止批量下載，再清空清單。")
            return
        self.batch_urls.clear()
        self.batch_single_edit.clear()
        self._clear_batch_items()
        self.batch_summary.setText("清單是空的。貼上連結後按加入清單。")

    def _clear_batch_items(self) -> None:
        while self.batch_list_layout.count() > 1:
            item = self.batch_list_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.batch_items = []
        self.batch_queue = []
        self.batch_workers = {}
        self.batch_ok = 0
        self.batch_fail = 0
        self.batch_skip = 0

    def start_batch(self) -> None:
        if self.batch_busy or (self.worker and self.worker.isRunning()):
            QMessageBox.information(self, "進行中", "已有下載工作進行中。")
            return
        waiting = [row for row in self.batch_items if row.state in {"waiting", "failed", "skipped"}]
        if not waiting:
            QMessageBox.warning(self, "清單是空的", "請先按「加入清單」，再開始下載。")
            return
        if not ffmpeg_location():
            QMessageBox.warning(
                self,
                "找不到 ffmpeg",
                "合併 MP4 或轉成 MP3 / M4A / WAV 需要 ffmpeg。\n請確認本機已安裝 ffmpeg 並加入 PATH。",
            )
            return
        save_path = self.current_save_dir()
        try:
            save_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "無法建立資料夾", str(exc))
            return
        try:
            self.current_download_options()
        except ValueError as exc:
            QMessageBox.warning(self, "設定無效", str(exc))
            return

        self._save_settings()
        self.batch_busy = True
        self.batch_stop = False
        self.batch_ok = 0
        self.batch_fail = 0
        self.batch_skip = 0
        self.batch_queue = waiting
        for row in waiting:
            row.set_waiting("排隊中")
        self.batch_btn.setEnabled(False)
        self.batch_btn.setText("批量下載中…")
        self.batch_stop_btn.setEnabled(True)
        self.download_btn.setEnabled(False)
        self._update_batch_summary()
        self._start_next_batch_jobs()

    def stop_batch(self) -> None:
        self.batch_stop = True
        self.batch_queue = []
        for worker in list(self.batch_workers.values()):
            worker.cancel()
        self.batch_summary.setText("正在停止…")

    def _start_next_batch_jobs(self) -> None:
        if self.batch_stop:
            return
        save_path = self.current_save_dir()
        options = self.current_download_options()
        while self.batch_running < self.batch_max_parallel and self.batch_queue:
            row = self.batch_queue.pop(0)
            if row not in self.batch_items or row.state == "running":
                continue
            row.set_running()
            worker = DownloadWorker(row.url, save_path, options)
            worker.progress.connect(row.set_progress)
            worker.succeeded.connect(lambda title, _folder, r=row: self._on_batch_success(r, title))
            worker.failed.connect(lambda message, r=row: self._on_batch_failure(r, message))
            worker.skipped.connect(lambda message, r=row: self._on_batch_skipped(r, message))
            worker.cancelled.connect(lambda r=row: self._on_batch_cancelled(r))
            worker.finished.connect(lambda r=row: self._on_batch_worker_finished(r))
            self.batch_workers[row] = worker
            self.batch_running += 1
            worker.start()
        self._update_batch_summary()
        if self.batch_busy and self.batch_running == 0 and not self.batch_queue:
            self._finish_batch()

    def _on_batch_success(self, row: BatchItemRow, title: str) -> None:
        self.batch_ok += 1
        row.set_success(title)

    def _on_batch_failure(self, row: BatchItemRow, message: str) -> None:
        self.batch_fail += 1
        row.set_failed(message)

    def _on_batch_skipped(self, row: BatchItemRow, message: str) -> None:
        self.batch_skip += 1
        row.set_skipped(message)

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
        if self.batch_queue:
            self._start_next_batch_jobs()
            return
        if self.batch_running == 0:
            self._finish_batch()

    def _finish_batch(self, stopped: bool = False) -> None:
        self.batch_busy = False
        self.batch_stop = False
        self.batch_btn.setEnabled(True)
        self.batch_btn.setText("開始批量下載")
        self.batch_stop_btn.setEnabled(False)
        self.download_btn.setEnabled(True)
        total = len(self.batch_items)
        prefix = "已停止" if stopped else "批量完成"
        summary = (
            f"{prefix}：成功 {self.batch_ok}／失敗 {self.batch_fail}／跳過 {self.batch_skip}／共 {total} 支"
        )
        self.batch_summary.setText(summary)
        if not stopped and self.open_after.isChecked() and self.batch_ok:
            open_output_folder(self.current_save_dir())
        if not stopped:
            QMessageBox.information(self, "批量完成", summary)

    def _update_batch_summary(self) -> None:
        total = len(self.batch_items)
        waiting = sum(1 for row in self.batch_items if row.state == "waiting")
        running = sum(1 for row in self.batch_items if row.state == "running")
        self.batch_summary.setText(
            f"清單 {total} 支　排隊 {waiting}　進行中 {running}　完成 {self.batch_ok}　失敗 {self.batch_fail}　跳過 {self.batch_skip}"
        )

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
            QMessageBox.warning(self, "缺少連結", "請先貼上 YouTube 影片連結。")
            return
        if not YOUTUBE_RE.search(url):
            QMessageBox.warning(self, "連結無效", "請貼上 youtube.com 或 youtu.be 的連結。")
            return
        if not ffmpeg_location():
            QMessageBox.warning(
                self,
                "找不到 ffmpeg",
                "合併 MP4 或轉成 MP3 / M4A / WAV 需要 ffmpeg。\n請確認本機已安裝 ffmpeg 並加入 PATH。",
            )
            return
        save_path = self.current_save_dir()
        try:
            save_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "無法建立資料夾", str(exc))
            return
        try:
            options = self.current_download_options(include_clip=True)
        except ValueError as exc:
            QMessageBox.warning(self, "截取時間", str(exc))
            return

        self._save_settings()
        self.download_btn.setEnabled(False)
        self.download_btn.setText("下載中…")
        self.batch_btn.setEnabled(False)
        self.progress.setValue(0)
        self.progress.setFormat("0%")
        self.status.setText("正在讀取影片資訊…")

        self.worker = DownloadWorker(url, save_path, options)
        self.worker.progress.connect(self._on_progress)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
        self.worker.skipped.connect(self._on_skipped)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.start()

    def _on_progress(self, percent: float, message: str) -> None:
        value = max(0, min(100, int(percent)))
        self.progress.setValue(value)
        self.progress.setFormat(f"{value}%")
        self.status.setText(message)

    def _on_success(self, title: str, folder: str) -> None:
        self._reset_download_button()
        self.progress.setValue(100)
        self.progress.setFormat("100%")
        message = f"下載完成：{title}\n已存到 {folder}"
        self.status.setText(message)
        if self.open_after.isChecked():
            open_output_folder(Path(folder))
        QMessageBox.information(self, "完成", message)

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

    def _reset_download_button(self) -> None:
        self.download_btn.setEnabled(True)
        self.download_btn.setText("開始下載")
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
        filename = self.settings.value("filename_template", "標題 [編號]", type=str)
        if filename in FILENAME_TEMPLATES:
            self.filename_combo.setCurrentText(filename)
        self.open_after.setChecked(self.settings.value("open_after", True, type=bool))
        self.write_subtitles.setChecked(self.settings.value("write_subtitles", False, type=bool))
        subtitle_lang = self.settings.value("subtitle_lang", "中英", type=str)
        if subtitle_lang in SUBTITLE_LANGS:
            self.subtitle_lang.setCurrentText(subtitle_lang)
        self.write_thumbnail.setChecked(self.settings.value("write_thumbnail", False, type=bool))
        self.embed_metadata.setChecked(self.settings.value("embed_metadata", False, type=bool))
        self.skip_downloaded.setChecked(self.settings.value("skip_downloaded", True, type=bool))
        rate = self.settings.value("rate_limit", "不限速", type=str)
        if rate in RATE_LIMITS:
            self.rate_combo.setCurrentText(rate)
        retry = self.settings.value("retry_label", "2 次", type=str)
        if retry in RETRY_CHOICES:
            self.retry_combo.setCurrentText(retry)
        cookies_mode = self.settings.value("cookies_mode", "不使用", type=str)
        if cookies_mode in {"不使用", "Chrome", "Edge", "cookies.txt"}:
            self.cookies_mode.setCurrentText(cookies_mode)
        self.cookies_path.setText(self.settings.value("cookies_path", "", type=str))
        try:
            saved_parallel = int(self.settings.value("batch_max_parallel", 2))
        except (TypeError, ValueError):
            saved_parallel = 2
        saved_parallel = max(2, min(5, saved_parallel))
        self.parallel_combo.setCurrentText(str(saved_parallel))
        self.batch_max_parallel = saved_parallel

    def _save_settings(self) -> None:
        if not hasattr(self, "parallel_combo"):
            return
        self.settings.setValue("use_default_path", self.use_default_path.isChecked())
        self.settings.setValue("custom_path", self.path_edit.text().strip())
        self.settings.setValue("file_format", self.file_format.currentText())
        self.settings.setValue("quality", self.quality.currentText())
        self.settings.setValue("filename_template", self.filename_combo.currentText())
        self.settings.setValue("open_after", self.open_after.isChecked())
        self.settings.setValue("batch_max_parallel", self.batch_max_parallel)
        self.settings.setValue("write_subtitles", self.write_subtitles.isChecked())
        self.settings.setValue("subtitle_lang", self.subtitle_lang.currentText())
        self.settings.setValue("write_thumbnail", self.write_thumbnail.isChecked())
        self.settings.setValue("embed_metadata", self.embed_metadata.isChecked())
        self.settings.setValue("skip_downloaded", self.skip_downloaded.isChecked())
        self.settings.setValue("rate_limit", self.rate_combo.currentText())
        self.settings.setValue("retry_label", self.retry_combo.currentText())
        self.settings.setValue("cookies_mode", self.cookies_mode.currentText())
        self.settings.setValue("cookies_path", self.cookies_path.text().strip())

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasText() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        text = event.mimeData().text().strip()
        if not text and event.mimeData().hasUrls():
            text = "\n".join(url.toString() for url in event.mimeData().urls())
        if not text:
            return
        urls = parse_youtube_urls(text)
        if self.tabs.currentIndex() == 1 or len(urls) > 1:
            extra = "\n".join(urls) if urls else text
            current = self.batch_urls.toPlainText().strip()
            self.batch_urls.setPlainText(f"{current}\n{extra}".strip() if current else extra)
            self.tabs.setCurrentIndex(1)
            if urls:
                self._on_batch_urls_extracted(len(parse_youtube_urls(self.batch_urls.toPlainText())))
        else:
            self.url_edit.setText(urls[0] if urls else text.split()[0])
            self.tabs.setCurrentIndex(0)
        event.acceptProposedAction()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_settings()
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
        if self.batch_busy:
            self.stop_batch()
        super().closeEvent(event)


def launch_gui() -> int:
    DEFAULT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    font = QFont("Microsoft JhengHei UI", 10)
    app.setFont(font)
    window = YouTubeDownloaderWindow()
    window.show()
    return app.exec()


def cli_download(url: str, quality: str, file_format: str, save_dir: Path) -> int:
    if not YOUTUBE_RE.search(url):
        print("請提供 youtube.com 或 youtu.be 的連結。", file=sys.stderr)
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

    parser = argparse.ArgumentParser(description="下載 YouTube 影片到本機")
    parser.add_argument("url", nargs="?", help="YouTube 連結；省略則開啟視窗")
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

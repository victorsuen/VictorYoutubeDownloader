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
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

YOUTUBE_RE = re.compile(
    r"^(https?://)?(www\.)?(m\.)?(youtube\.com|youtu\.be|music\.youtube\.com)/",
    re.IGNORECASE,
)

VIDEO_QUALITIES = {
    "最佳畫質": "bv*+ba/b",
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

DEFAULT_DIR = Path.home() / "Desktop"
SETTINGS_ORG = "Victor"
SETTINGS_APP = "YoutubeDownloader"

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
QCheckBox { spacing: 10px; min-height: 32px; padding: 8px 0; }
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


def build_ydl_opts(save_path: Path, quality_label: str, format_label: str, progress_hook=None) -> dict:
    selected = FORMATS[format_label]
    opts: dict = {
        "outtmpl": str(save_path / "%(title)s [%(id)s].%(ext)s"),
        "noplaylist": True,
        "windowsfilenames": True,
        "noprogress": True,
        "quiet": True,
        "no_warnings": True,
    }
    ffmpeg_dir = ffmpeg_location()
    if ffmpeg_dir:
        opts["ffmpeg_location"] = ffmpeg_dir
    if progress_hook:
        opts["progress_hooks"] = [progress_hook]
        opts["postprocessor_hooks"] = [progress_hook]
    if selected["kind"] == "audio":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": selected["codec"],
                "preferredquality": selected["quality"],
            }
        ]
    else:
        opts["format"] = VIDEO_QUALITIES[quality_label]
        opts["merge_output_format"] = "mp4"
    return opts


class DownloadWorker(QThread):
    progress = Signal(float, str)
    succeeded = Signal(str, str)
    failed = Signal(str)

    def __init__(self, url: str, save_path: Path, quality: str, file_format: str) -> None:
        super().__init__()
        self.url = url
        self.save_path = save_path
        self.quality = quality
        self.file_format = file_format

    def run(self) -> None:
        try:
            opts = build_ydl_opts(self.save_path, self.quality, self.file_format, self._on_progress)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(self.url, download=True)
            title = (info or {}).get("title") or "影片"
            self.succeeded.emit(title, str(self.save_path))
        except yt_dlp.utils.DownloadError as exc:
            self.failed.emit(clean_ytdlp_error(exc))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def _on_progress(self, data: dict) -> None:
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

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def run(self) -> None:
        try:
            opts = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "skip_download": True,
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


YOUTUBE_URL_FIND_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:m\.)?(?:music\.)?(?:youtube\.com|youtu\.be)/[^\s<>\"'）】》」』]+",
    re.IGNORECASE,
)
VIDEO_ID_RE = re.compile(
    r"(?:youtu\.be/|(?:music\.)?youtube\.com/(?:watch\?(?:[^#\s]*&)?v=|embed/|shorts/|live/))([A-Za-z0-9_-]{11})",
    re.IGNORECASE,
)


def youtube_video_id(url: str) -> str | None:
    match = VIDEO_ID_RE.search(url)
    return match.group(1) if match else None


def parse_youtube_urls(text: str) -> list[str]:
    found: list[str] = []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    for match in YOUTUBE_URL_FIND_RE.finditer(text):
        url = match.group(0).rstrip(".,);]）】》」』")
        if not url.lower().startswith("http"):
            url = "https://" + url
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
    def __init__(self, index: int, url: str) -> None:
        super().__init__()
        self.index = index
        self.url = url
        self.setObjectName("batchItem")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        self.title_label = QLabel(f"{index + 1}. {url}")
        self.title_label.setWordWrap(True)
        self.title_label.setObjectName("fieldLabel")
        layout.addWidget(self.title_label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        self.progress.setFormat("等待中")
        self.progress.setMinimumHeight(22)
        layout.addWidget(self.progress)
        self.status = QLabel("排隊中")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def set_waiting(self) -> None:
        self.progress.setValue(0)
        self.progress.setFormat("等待中")
        self.status.setText("排隊中")

    def set_running(self) -> None:
        self.progress.setValue(0)
        self.progress.setFormat("0%")
        self.status.setText("正在讀取影片資訊…")

    def set_progress(self, percent: float, message: str) -> None:
        value = max(0, min(100, int(percent)))
        self.progress.setValue(value)
        self.progress.setFormat(f"{value}%")
        self.status.setText(message)

    def set_success(self, title: str) -> None:
        self.title_label.setText(f"{self.index + 1}. {title}")
        self.progress.setValue(100)
        self.progress.setFormat("100%")
        self.status.setText("下載完成")

    def set_failed(self, message: str) -> None:
        self.progress.setValue(0)
        self.progress.setFormat("失敗")
        self.status.setText(message)


class YouTubeDownloaderWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Victor Youtube 下載器")
        self.resize(840, 760)
        self.setMinimumSize(640, 480)
        self.settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
        self.worker: DownloadWorker | None = None
        self.preview_worker: PreviewWorker | None = None
        self.batch_workers: list[DownloadWorker] = []
        self.batch_items: list[BatchItemRow] = []
        self.batch_queue: list[tuple[int, str]] = []
        self.batch_running = 0
        self.batch_max_parallel = 2
        self.batch_ok = 0
        self.batch_fail = 0
        self.batch_quality = "1080p"
        self.batch_format = "影片 MP4"
        self._preview_token = 0
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self._fetch_preview)
        self._build_ui()
        self._restore_settings()
        self._apply_default_path_state()
        self.url_edit.setFocus()

    def _build_ui(self) -> None:
        content = QWidget()
        content.setObjectName("scrollContent")
        content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(20)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        title = QLabel("Victor Youtube 下載器")
        title.setObjectName("title")
        self._keep_natural_height(title)
        subtitle = QLabel("貼上連結就能下載到本機，預設存到桌面。影片預設是 MP4，也可以轉成 MP3 / M4A / WAV。")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        self._keep_natural_height(subtitle)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self._build_settings_panel(), 0)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_single_tab(), "單支下載")
        self.tabs.addTab(self._build_batch_tab(), "批量下載")
        self.tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.tabs, 1)

        scroll = QScrollArea()
        scroll.setObjectName("contentScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(content)
        scroll.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setCentralWidget(scroll)
        self.setAcceptDrops(True)

    def _build_settings_panel(self) -> QFrame:
        settings_panel = self._panel()
        settings_layout = QVBoxLayout(settings_panel)
        settings_layout.setContentsMargins(24, 22, 24, 22)
        settings_layout.setSpacing(18)
        settings_layout.addWidget(self._section_label("下載設定"))

        format_row = QHBoxLayout()
        format_row.setSpacing(16)

        format_col = QVBoxLayout()
        format_col.setSpacing(6)
        format_col.addWidget(self._field_label("檔案格式"))
        self.file_format = QComboBox()
        self.file_format.addItems(list(FORMATS))
        self.file_format.setCurrentText("影片 MP4")
        self.file_format.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.file_format.currentTextChanged.connect(self._on_format_changed)
        format_col.addWidget(self.file_format)

        quality_col = QVBoxLayout()
        quality_col.setSpacing(6)
        quality_col.addWidget(self._field_label("畫質"))
        self.quality = QComboBox()
        self.quality.addItems(list(VIDEO_QUALITIES))
        self.quality.setCurrentText("1080p")
        self.quality.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        quality_col.addWidget(self.quality)

        format_row.addLayout(format_col, 1)
        format_row.addLayout(quality_col, 1)
        settings_layout.addLayout(format_row)

        self.use_default_path = QCheckBox("使用預設儲存路徑（桌面）")
        self.use_default_path.setChecked(True)
        self._keep_natural_height(self.use_default_path)
        self.use_default_path.toggled.connect(self._apply_default_path_state)
        self.use_default_path.toggled.connect(self._save_settings)
        settings_layout.addWidget(self.use_default_path)

        self.path_hint = QLabel(str(DEFAULT_DIR))
        self.path_hint.setObjectName("pathHint")
        self.path_hint.setWordWrap(True)
        self.path_hint.setMinimumHeight(24)
        self._keep_natural_height(self.path_hint)
        settings_layout.addWidget(self.path_hint)

        path_row = QHBoxLayout()
        path_row.setSpacing(10)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("自訂儲存資料夾")
        self.path_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.path_edit.editingFinished.connect(self._save_settings)
        path_row.addWidget(self.path_edit, 1)
        self.browse_btn = QPushButton("選擇資料夾")
        self.browse_btn.setMinimumWidth(110)
        self.browse_btn.clicked.connect(self.choose_folder)
        path_row.addWidget(self.browse_btn)
        self.open_folder_btn = QPushButton("打開輸出資料夾")
        self.open_folder_btn.setMinimumWidth(140)
        self.open_folder_btn.clicked.connect(self.open_folder)
        path_row.addWidget(self.open_folder_btn)
        settings_layout.addLayout(path_row)

        self.open_after = QCheckBox("下載完成後開啟資料夾")
        self.open_after.setChecked(True)
        self._keep_natural_height(self.open_after)
        self.open_after.toggled.connect(self._save_settings)
        settings_layout.addWidget(self.open_after)
        return settings_panel

    def _build_single_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        link_panel = self._panel()
        link_layout = QVBoxLayout(link_panel)
        link_layout.setContentsMargins(24, 22, 24, 22)
        link_layout.setSpacing(14)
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
        self.video_title.setMinimumHeight(32)
        self._keep_natural_height(self.video_title)
        link_layout.addWidget(self.video_title)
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
        self.progress.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.progress)

        self.status = QLabel("準備就緒。貼上連結後按開始下載。")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(40)
        self._keep_natural_height(self.status)
        layout.addWidget(self.status)
        layout.addStretch(1)
        return tab

    def _build_batch_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        layout.addWidget(self._section_label("連結清單"))
        hint = QLabel("可貼上聊天紀錄或連結清單，程式會自動擷取 YouTube 連結。格式、畫質與儲存路徑與上方設定相同。")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.batch_urls = BatchUrlEdit()
        self.batch_urls.setPlaceholderText("直接貼上 WhatsApp / 聊天紀錄也可以，會自動抽出 YouTube 連結")
        self.batch_urls.setMinimumHeight(120)
        self.batch_urls.urls_extracted.connect(self._on_batch_urls_extracted)
        layout.addWidget(self.batch_urls)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        paste_btn = QPushButton("貼上")
        paste_btn.clicked.connect(self.paste_batch_clipboard)
        btn_row.addWidget(paste_btn)
        clear_btn = QPushButton("清空")
        clear_btn.clicked.connect(self.clear_batch)
        btn_row.addWidget(clear_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        self.batch_btn = QPushButton("開始批量下載")
        self.batch_btn.setObjectName("primary")
        self.batch_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.batch_btn.clicked.connect(self.start_batch)
        layout.addWidget(self.batch_btn)

        self.batch_summary = QLabel("尚未加入連結")
        self.batch_summary.setObjectName("muted")
        self.batch_summary.setWordWrap(True)
        layout.addWidget(self.batch_summary)

        self.batch_list = QWidget()
        self.batch_list_layout = QVBoxLayout(self.batch_list)
        self.batch_list_layout.setContentsMargins(0, 0, 0, 0)
        self.batch_list_layout.setSpacing(10)
        self.batch_list_layout.addStretch(1)
        batch_scroll = QScrollArea()
        batch_scroll.setWidgetResizable(True)
        batch_scroll.setFrameShape(QFrame.Shape.NoFrame)
        batch_scroll.setWidget(self.batch_list)
        batch_scroll.setMinimumHeight(220)
        layout.addWidget(batch_scroll, 1)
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

    def _on_format_changed(self, _text: str = "") -> None:
        is_video = FORMATS[self.file_format.currentText()]["kind"] == "video"
        self.quality.setEnabled(is_video)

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

    def _on_url_changed(self, _text: str) -> None:
        self.preview_timer.start(450)
        url = self.url_edit.text().strip()
        if YOUTUBE_RE.search(url):
            self.video_title.setText("正在讀取影片名稱…")
            self.video_title.setObjectName("muted")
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
        self.preview_worker = PreviewWorker(url)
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
        self.batch_summary.setText(f"已擷取 {count} 個 YouTube 連結")

    def paste_batch_clipboard(self) -> None:
        text = QGuiApplication.clipboard().text().strip()
        if not text:
            return
        urls = parse_youtube_urls(text)
        if not urls:
            QMessageBox.information(self, "找不到連結", "剪貼簿裡沒有 YouTube 連結。可貼上聊天紀錄，程式會自動擷取。")
            return
        existing = parse_youtube_urls(self.batch_urls.toPlainText())
        merged = parse_youtube_urls("\n".join(existing + urls))
        self.batch_urls.setPlainText("\n".join(merged))
        self._on_batch_urls_extracted(len(merged))

    def clear_batch(self) -> None:
        if self.batch_running:
            QMessageBox.information(self, "進行中", "批量下載進行中，請等完成後再清空。")
            return
        self.batch_urls.clear()
        self._clear_batch_items()
        self.batch_summary.setText("尚未加入連結")

    def _clear_batch_items(self) -> None:
        while self.batch_list_layout.count() > 1:
            item = self.batch_list_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.batch_items = []
        self.batch_workers = []
        self.batch_queue = []

    def start_batch(self) -> None:
        if self.batch_running or (self.worker and self.worker.isRunning()):
            QMessageBox.information(self, "進行中", "已有下載工作進行中。")
            return
        urls = parse_youtube_urls(self.batch_urls.toPlainText())
        if not urls:
            QMessageBox.warning(self, "缺少連結", "找不到 YouTube 連結。可貼上聊天紀錄，程式會自動擷取。")
            return
        self.batch_urls.setPlainText("\n".join(urls))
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

        self._save_settings()
        self._clear_batch_items()
        self.batch_ok = 0
        self.batch_fail = 0
        self.batch_quality = self.quality.currentText()
        self.batch_format = self.file_format.currentText()
        self.download_btn.setEnabled(False)
        for index, url in enumerate(urls):
            row = BatchItemRow(index, url)
            self.batch_items.append(row)
            self.batch_list_layout.insertWidget(index, row)
            self.batch_queue.append((index, url))

        self.batch_btn.setEnabled(False)
        self.batch_btn.setText("批量下載中…")
        self._update_batch_summary()
        self._start_next_batch_jobs()

    def _start_next_batch_jobs(self) -> None:
        save_path = self.current_save_dir()
        while self.batch_running < self.batch_max_parallel and self.batch_queue:
            index, url = self.batch_queue.pop(0)
            self.batch_items[index].set_running()
            worker = DownloadWorker(url, save_path, self.batch_quality, self.batch_format)
            worker.progress.connect(lambda percent, message, i=index: self.batch_items[i].set_progress(percent, message))
            worker.succeeded.connect(lambda title, _folder, i=index: self._on_batch_success(i, title))
            worker.failed.connect(lambda message, i=index: self._on_batch_failure(i, message))
            worker.finished.connect(self._on_batch_worker_finished)
            self.batch_workers.append(worker)
            self.batch_running += 1
            worker.start()
        self._update_batch_summary()

    def _on_batch_success(self, index: int, title: str) -> None:
        self.batch_ok += 1
        self.batch_items[index].set_success(title)

    def _on_batch_failure(self, index: int, message: str) -> None:
        self.batch_fail += 1
        self.batch_items[index].set_failed(message)

    def _on_batch_worker_finished(self) -> None:
        self.batch_running = max(0, self.batch_running - 1)
        if self.batch_queue:
            self._start_next_batch_jobs()
            return
        if self.batch_running == 0:
            self.batch_btn.setEnabled(True)
            self.batch_btn.setText("開始批量下載")
            self.download_btn.setEnabled(True)
            self._update_batch_summary()
            total = len(self.batch_items)
            summary = f"批量完成：成功 {self.batch_ok}／失敗 {self.batch_fail}／共 {total} 支"
            self.batch_summary.setText(summary)
            if self.open_after.isChecked() and self.batch_ok:
                open_output_folder(self.current_save_dir())
            QMessageBox.information(self, "批量完成", summary)

    def _update_batch_summary(self) -> None:
        total = len(self.batch_items)
        waiting = len(self.batch_queue)
        self.batch_summary.setText(
            f"共 {total} 支　進行中 {self.batch_running}　排隊 {waiting}　完成 {self.batch_ok}　失敗 {self.batch_fail}"
        )

    def choose_folder(self) -> None:
        start = self.path_edit.text().strip() or str(DEFAULT_DIR)
        chosen = QFileDialog.getExistingDirectory(self, "選擇儲存資料夾", start)
        if chosen:
            self.path_edit.setText(chosen)
            self.use_default_path.setChecked(False)
            self._apply_default_path_state()
            self._save_settings()

    def open_folder(self) -> None:
        try:
            open_output_folder(self.current_save_dir())
        except OSError as exc:
            QMessageBox.warning(self, "無法打開資料夾", str(exc))

    def start_download(self) -> None:
        if (self.worker and self.worker.isRunning()) or self.batch_running:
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

        self._save_settings()
        self.download_btn.setEnabled(False)
        self.download_btn.setText("下載中…")
        self.batch_btn.setEnabled(False)
        self.progress.setValue(0)
        self.progress.setFormat("0%")
        self.status.setText("正在讀取影片資訊…")

        self.worker = DownloadWorker(url, save_path, self.quality.currentText(), self.file_format.currentText())
        self.worker.progress.connect(self._on_progress)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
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

    def _reset_download_button(self) -> None:
        self.download_btn.setEnabled(True)
        self.download_btn.setText("開始下載")
        if not self.batch_running:
            self.batch_btn.setEnabled(True)

    def _restore_settings(self) -> None:
        saved_path = self.settings.value("custom_path", str(DEFAULT_DIR), type=str).strip()
        if not saved_path:
            saved_path = str(DEFAULT_DIR)
        self.path_edit.setText(saved_path)
        self.use_default_path.setChecked(self.settings.value("use_default_path", True, type=bool))
        file_format = self.settings.value("file_format", "影片 MP4", type=str)
        if file_format == "僅音訊 (MP3)":
            file_format = "音訊 MP3"
        if file_format in FORMATS:
            self.file_format.setCurrentText(file_format)
        quality = self.settings.value("quality", "1080p", type=str)
        if quality == "僅音訊 (MP3)":
            self.file_format.setCurrentText("音訊 MP3")
            quality = "1080p"
        if quality in VIDEO_QUALITIES:
            self.quality.setCurrentText(quality)
        self.open_after.setChecked(self.settings.value("open_after", True, type=bool))
        self._on_format_changed()

    def _save_settings(self) -> None:
        self.settings.setValue("use_default_path", self.use_default_path.isChecked())
        self.settings.setValue("custom_path", self.path_edit.text().strip())
        self.settings.setValue("file_format", self.file_format.currentText())
        self.settings.setValue("quality", self.quality.currentText())
        self.settings.setValue("open_after", self.open_after.isChecked())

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
        else:
            self.url_edit.setText(urls[0] if urls else text.split()[0])
            self.tabs.setCurrentIndex(0)
        event.acceptProposedAction()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_settings()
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
    opts = build_ydl_opts(save_dir, quality, file_format)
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

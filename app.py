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
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

YOUTUBE_RE = re.compile(
    r"^(https?://)?(www\.)?(m\.)?(youtube\.com|youtu\.be|music\.youtube\.com)/",
    re.IGNORECASE,
)

QUALITIES = {
    "最佳畫質": "bv*+ba/b",
    "1080p": "bv*[height<=1080]+ba/b[height<=1080]/b",
    "720p": "bv*[height<=720]+ba/b[height<=720]/b",
    "480p": "bv*[height<=480]+ba/b[height<=480]/b",
    "僅音訊 (MP3)": "bestaudio/best",
}

DEFAULT_DIR = Path.home() / "Videos" / "YouTube"
SETTINGS_ORG = "Victor"
SETTINGS_APP = "YoutubeDownloader"

APP_STYLE = """
QMainWindow, QWidget {
    background: #e9e7e1;
    color: #111;
    font-size: 10.5pt;
}
QLabel#title {
    font-size: 20pt;
    font-weight: 700;
    color: #102a27;
}
QLabel#muted { color: #52697a; }
QLabel#pathHint { color: #3f5b68; }
QLabel#videoTitle {
    font-size: 12pt;
    font-weight: 700;
    color: #0d6f63;
}
QFrame#panel {
    background: #f7f6f2;
    border: 1px solid #c4c1b8;
    border-radius: 12px;
}
QPushButton {
    min-height: 34px;
    padding: 6px 14px;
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
    min-height: 36px;
    padding: 4px 10px;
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
    min-height: 18px;
    color: #102a27;
}
QProgressBar::chunk {
    background: #128576;
    border-radius: 7px;
}
QCheckBox { spacing: 8px; min-height: 24px; }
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


def build_ydl_opts(save_path: Path, quality_label: str, progress_hook=None) -> dict:
    audio_only = quality_label.startswith("僅音訊")
    opts: dict = {
        "outtmpl": str(save_path / "%(title)s [%(id)s].%(ext)s"),
        "format": QUALITIES[quality_label],
        "merge_output_format": "mp4",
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
    if audio_only:
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
        ]
    return opts


class DownloadWorker(QThread):
    progress = Signal(float, str)
    succeeded = Signal(str, str)
    failed = Signal(str)

    def __init__(self, url: str, save_path: Path, quality: str) -> None:
        super().__init__()
        self.url = url
        self.save_path = save_path
        self.quality = quality

    def run(self) -> None:
        try:
            opts = build_ydl_opts(self.save_path, self.quality, self._on_progress)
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


class YouTubeDownloaderWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("YouTube 下載器")
        self.resize(760, 620)
        self.setMinimumSize(680, 560)
        self.settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
        self.worker: DownloadWorker | None = None
        self.preview_worker: PreviewWorker | None = None
        self._preview_token = 0
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self._fetch_preview)
        self._build_ui()
        self._restore_settings()
        self._apply_default_path_state()
        self.url_edit.setFocus()

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(14)

        title = QLabel("YouTube 下載器")
        title.setObjectName("title")
        subtitle = QLabel("貼上連結就能下載到本機，預設存到「影片 / YouTube」。")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        link_panel = self._panel()
        link_layout = QVBoxLayout(link_panel)
        link_layout.setContentsMargins(18, 16, 18, 16)
        link_layout.setSpacing(10)
        link_layout.addWidget(self._section_label("影片連結"))
        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://www.youtube.com/watch?v=…")
        self.url_edit.returnPressed.connect(self.start_download)
        self.url_edit.textChanged.connect(self._on_url_changed)
        url_row.addWidget(self.url_edit, 1)
        paste_btn = QPushButton("貼上")
        paste_btn.clicked.connect(self.paste_clipboard)
        url_row.addWidget(paste_btn)
        link_layout.addLayout(url_row)
        self.video_title = QLabel("貼上 YouTube 連結後會顯示影片名稱")
        self.video_title.setObjectName("muted")
        self.video_title.setWordWrap(True)
        link_layout.addWidget(self.video_title)
        layout.addWidget(link_panel)

        settings_panel = self._panel()
        settings_layout = QVBoxLayout(settings_panel)
        settings_layout.setContentsMargins(18, 16, 18, 16)
        settings_layout.setSpacing(10)
        settings_layout.addWidget(self._section_label("下載設定"))

        quality_row = QHBoxLayout()
        quality_row.addWidget(QLabel("畫質"))
        self.quality = QComboBox()
        self.quality.addItems(list(QUALITIES))
        self.quality.setCurrentText("1080p")
        self.quality.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        quality_row.addWidget(self.quality, 1)
        settings_layout.addLayout(quality_row)

        self.use_default_path = QCheckBox("使用預設儲存路徑")
        self.use_default_path.setChecked(True)
        self.use_default_path.toggled.connect(self._apply_default_path_state)
        settings_layout.addWidget(self.use_default_path)

        self.path_hint = QLabel(str(DEFAULT_DIR))
        self.path_hint.setObjectName("pathHint")
        self.path_hint.setWordWrap(True)
        settings_layout.addWidget(self.path_hint)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("自訂儲存資料夾")
        path_row.addWidget(self.path_edit, 1)
        self.browse_btn = QPushButton("選擇資料夾")
        self.browse_btn.clicked.connect(self.choose_folder)
        path_row.addWidget(self.browse_btn)
        settings_layout.addLayout(path_row)

        folder_row = QHBoxLayout()
        self.open_folder_btn = QPushButton("打開輸出資料夾")
        self.open_folder_btn.clicked.connect(self.open_folder)
        folder_row.addWidget(self.open_folder_btn)
        folder_row.addStretch(1)
        settings_layout.addLayout(folder_row)

        self.open_after = QCheckBox("下載完成後開啟資料夾")
        self.open_after.setChecked(True)
        settings_layout.addWidget(self.open_after)
        layout.addWidget(settings_panel)

        self.download_btn = QPushButton("開始下載")
        self.download_btn.setObjectName("primary")
        self.download_btn.clicked.connect(self.start_download)
        layout.addWidget(self.download_btn)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat("%p%")
        layout.addWidget(self.progress)

        self.status = QLabel("準備就緒。貼上連結後按開始下載。")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch(1)

        self.setCentralWidget(root)
        self.setAcceptDrops(True)

    @staticmethod
    def _panel() -> QFrame:
        frame = QFrame()
        frame.setObjectName("panel")
        return frame

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        font = QFont(label.font())
        font.setBold(True)
        label.setFont(font)
        return label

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

    def choose_folder(self) -> None:
        start = self.path_edit.text().strip() or str(DEFAULT_DIR)
        chosen = QFileDialog.getExistingDirectory(self, "選擇儲存資料夾", start)
        if chosen:
            self.path_edit.setText(chosen)
            self._apply_default_path_state()

    def open_folder(self) -> None:
        try:
            open_output_folder(self.current_save_dir())
        except OSError as exc:
            QMessageBox.warning(self, "無法打開資料夾", str(exc))

    def start_download(self) -> None:
        if self.worker and self.worker.isRunning():
            return

        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, "缺少連結", "請先貼上 YouTube 影片連結。")
            return
        if not YOUTUBE_RE.search(url):
            QMessageBox.warning(self, "連結無效", "請貼上 youtube.com 或 youtu.be 的連結。")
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
        self.progress.setValue(0)
        self.status.setText("正在讀取影片資訊…")

        self.worker = DownloadWorker(url, save_path, self.quality.currentText())
        self.worker.progress.connect(self._on_progress)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
        self.worker.start()

    def _on_progress(self, percent: float, message: str) -> None:
        self.progress.setValue(int(percent))
        self.status.setText(message)

    def _on_success(self, title: str, folder: str) -> None:
        self._reset_download_button()
        self.progress.setValue(100)
        message = f"下載完成：{title}\n已存到 {folder}"
        self.status.setText(message)
        if self.open_after.isChecked():
            open_output_folder(Path(folder))
        QMessageBox.information(self, "完成", message)

    def _on_failure(self, message: str) -> None:
        self._reset_download_button()
        self.progress.setValue(0)
        self.status.setText(f"下載失敗：{message}")
        QMessageBox.critical(self, "失敗", message)

    def _reset_download_button(self) -> None:
        self.download_btn.setEnabled(True)
        self.download_btn.setText("開始下載")

    def _restore_settings(self) -> None:
        self.use_default_path.setChecked(self.settings.value("use_default_path", True, type=bool))
        self.path_edit.setText(self.settings.value("custom_path", "", type=str))
        quality = self.settings.value("quality", "1080p", type=str)
        if quality in QUALITIES:
            self.quality.setCurrentText(quality)
        self.open_after.setChecked(self.settings.value("open_after", True, type=bool))

    def _save_settings(self) -> None:
        self.settings.setValue("use_default_path", self.use_default_path.isChecked())
        self.settings.setValue("custom_path", self.path_edit.text().strip())
        self.settings.setValue("quality", self.quality.currentText())
        self.settings.setValue("open_after", self.open_after.isChecked())

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasText() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        text = event.mimeData().text().strip()
        if not text and event.mimeData().hasUrls():
            text = event.mimeData().urls()[0].toString()
        if text:
            self.url_edit.setText(text.split()[0])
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


def cli_download(url: str, quality: str, save_dir: Path) -> int:
    if not YOUTUBE_RE.search(url):
        print("請提供 youtube.com 或 youtu.be 的連結。", file=sys.stderr)
        return 1
    save_dir.mkdir(parents=True, exist_ok=True)
    opts = build_ydl_opts(save_dir, quality)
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
    parser.add_argument("-q", "--quality", choices=list(QUALITIES), default="1080p")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_DIR, help="儲存資料夾")
    args = parser.parse_args()
    DEFAULT_DIR.mkdir(parents=True, exist_ok=True)
    if args.url:
        try:
            raise SystemExit(cli_download(args.url, args.quality, args.output))
        except yt_dlp.utils.DownloadError as exc:
            print(f"下載失敗：{exc}", file=sys.stderr)
            raise SystemExit(1) from exc
    raise SystemExit(launch_gui())


if __name__ == "__main__":
    main()

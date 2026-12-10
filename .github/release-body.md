Windows 與 macOS 都可下載。合併影片或轉成 MP3 等格式需要本機已安裝 ffmpeg。

## 下載

- **Windows**：解壓 `VictorYoutubeDownloader-v1.4.1-windows.zip` 後執行 `VictorYoutubeDownloader.exe`。請保留整個資料夾（含 `_internal`），不要只複製 exe。本機可用 `winget install Gyan.FFmpeg`。
- **macOS（Apple Silicon）**：解壓 `VictorYoutubeDownloader-v1.4.1-macos.zip` 後打開 `VictorYoutubeDownloader.app`。本機可用 `brew install ffmpeg`。若系統提示無法驗證開發者，在程式圖示上按右鍵再選「打開」，或在終端機執行：
  `xattr -dr com.apple.quarantine VictorYoutubeDownloader.app`

## 這個版本

- 打包內建 yt-dlp 下限升至 2026.12.6，減少 YouTube 下載因過舊而失敗
- 文件改為要求 Python 3.11+（與目前 yt-dlp 一致）；已安裝的 v1.4.0 仍可在進階設定按「更新 yt-dlp」

Windows 與 macOS 都可下載。合併影片或轉成 MP3 等格式需要本機已安裝 ffmpeg。

## 下載

- **Windows**：解壓 `VictorYoutubeDownloader-v1.4.0-windows.zip` 後執行 `VictorYoutubeDownloader.exe`。請保留整個資料夾（含 `_internal`），不要只複製 exe。本機可用 `winget install Gyan.FFmpeg`。
- **macOS（Apple Silicon）**：解壓 `VictorYoutubeDownloader-v1.4.0-macos.zip` 後打開 `VictorYoutubeDownloader.app`。本機可用 `brew install ffmpeg`。若系統提示無法驗證開發者，在程式圖示上按右鍵再選「打開」，或在終端機執行：
  `xattr -dr com.apple.quarantine VictorYoutubeDownloader.app`

## 這個版本

- 新增 macOS 版（Apple Silicon），與 Windows 版一併放在 Releases
- Mac 會把設定存到「應用程式支援」、預設影片資料夾用「電影」，並可從 Safari／Chrome／Firefox 讀取 Cookies
- 從 Finder 開啟時仍會尋找 Homebrew 的 ffmpeg（`/opt/homebrew/bin`）

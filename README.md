# Victor Youtube 下載器

本機 Windows／macOS 桌面程式，把 YouTube 或其他 yt-dlp 支援網站的影片／音訊下載到電腦。預設存到桌面，支援單支下載與批量清單。

公開倉庫：https://github.com/victorsuen/VictorYoutubeDownloader

目前版本：**v1.4.1**

## 下載

請從 [GitHub Releases](https://github.com/victorsuen/VictorYoutubeDownloader/releases/latest) 下載：

- **Windows**：`VictorYoutubeDownloader-v1.4.1-windows.zip`。解壓後執行 `VictorYoutubeDownloader.exe`，請保留整個資料夾（含 `_internal`），不要只複製 exe。
- **macOS（Apple Silicon）**：`VictorYoutubeDownloader-v1.4.1-macos.zip`。解壓後打開 `VictorYoutubeDownloader.app`。若系統提示無法驗證開發者，在程式圖示上按右鍵再選「打開」，或執行 `xattr -dr com.apple.quarantine VictorYoutubeDownloader.app`。

本機需已安裝 ffmpeg，合併 MP4／MKV／WebM 與轉成 MP3／M4A／Opus／FLAC／WAV 才會成功。

- Windows：可用 `winget install Gyan.FFmpeg`
- macOS：可用 `brew install ffmpeg`

## 功能

- **單支下載**：貼上連結，預覽標題、時長、約略大小與縮圖後下載；可暫停／取消，再繼續會接續未完成檔案
- **批量清單**：可貼上一至多個連結（每行一個），按「加入清單」後可拖曳排序、單項改格式／畫質、暫停、跳過、打開檔案
- **匯入／匯出**：批量清單可存成 `.txt`，之後再匯入
- **自動擷取連結**：從整段文字抽出連結並去掉重複；播放清單會展開
- **頻道只取最新**：貼上頻道頁（`youtube.com/@名稱` 或 `/channel/...`），選要幾支後按加入清單，只加入最新那幾支
- **一次同時下載**：可選 2–5 支；未完成清單會記住，下次開程式可繼續
- **停止／暫停／跳過／重試**：可停整批或單支，失敗可一次重試全部
- **略過已下載**：同一支不會重複抓
- **格式**：影片 MP4／MKV／WebM；音訊 MP3／M4A／Opus／FLAC／WAV
- **畫質**：最佳、4K、1440p、1080p、720p、480p；MP4 可優先 H.264
- **音訊位元率**：128／192／320 kbps（適用 MP3／M4A／Opus）
- **字幕**：可下載 SRT（中文／英文／中英），影片可內嵌
- **縮圖、說明與資訊**：另存封面或影片說明，或寫入音訊封面／metadata
- **檔名**：標題、日期、頻道
- **限速**、**截取片段**（單支）、**依章節分割**、**略過贊助／片頭片尾**
- **Cookies**：Chrome／Edge／Firefox／cookies.txt；macOS 另支援 Safari（年齡限制／會員片）
- **代理**、強制 IPv4、直播／首播等待並錄製
- **紀錄**：最近下載可在紀錄分頁查看
- **系統列／選單列**：關閉可縮小到背景圖示；批量完成會通知
- **深色主題**；其他選項與進階設定可收合
- **視窗**：會記住大小、分隔條，以及上次開的分頁
- **更新**：可更新內建 yt-dlp，也可檢查本程式 GitHub 新版本

## 使用

1. 左方選擇格式、畫質、檔名與儲存路徑
2. **單支下載**：貼連結，需要時填開始／結束時間，按開始下載；進行中可暫停或取消
3. **批量下載**：
   - 貼上一至多個連結（每行一個）
   - 按 **加入清單**（播放清單會自動展開）
   - **下載整個頻道的最新幾支**：貼上頻道連結（例如 `https://www.youtube.com/@頻道名稱`），在 **頻道只取最新** 選 5／10／20／30／50 支，再按加入清單。只會加入最新那幾支，不會把整個頻道全抓下來
   - 可拖曳排序、單項改格式，或按「移走」刪掉
   - 確認清單後按 **開始批量下載**；可暫停後再繼續

## 從原始碼執行

需要 Python 3.11 或以上（與目前 yt-dlp 一致）。

Windows：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.bat
```

macOS：

```bash
chmod +x start.sh
./start.sh
```

或在 Finder 雙擊 `start.command`。

命令列單支下載：

```powershell
.\.venv\Scripts\python.exe app.py "https://www.youtube.com/watch?v=..." -q 1080p -f "影片 MP4"
```

```bash
.venv/bin/python app.py "https://www.youtube.com/watch?v=..." -q 1080p -f "影片 MP4"
```

## 打包

Windows EXE：

```powershell
.\build_exe.bat
```

完成後：

- 建置輸出：`C:\tmp\victor_yt_dist\VictorYoutubeDownloader\VictorYoutubeDownloader.exe`
- 桌面副本：`%USERPROFILE%\Desktop\Cursor Tools\Victor_Youtube_Downloader\`

請整包搬移 `VictorYoutubeDownloader.exe` 與 `_internal`。

macOS `.app`（須在 Mac 上執行）：

```bash
chmod +x build_mac.sh
./build_mac.sh
```

輸出：`dist/VictorYoutubeDownloader.app`

此套件不內建 ffmpeg，會使用電腦已安裝的版本。

## 注意

請只下載你有權保存的內容，並遵守各網站服務條款。此工具在本機執行，不會把影片上傳到其他服務。

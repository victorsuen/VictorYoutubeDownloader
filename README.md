# Victor Youtube 下載器

本機 Windows 桌面程式，把 YouTube 影片或音訊下載到電腦。預設存到桌面，支援單支下載與批量清單。

公開倉庫：https://github.com/victorsuen/VictorYoutubeDownloader

## 下載

請從 [GitHub Releases](https://github.com/victorsuen/VictorYoutubeDownloader/releases/latest) 下載最新 Windows 版，解壓後執行 `VictorYoutubeDownloader.exe`。請保留整個資料夾（含 `_internal`），不要只複製 exe。

本機需已安裝 [ffmpeg](https://www.gyan.dev/ffmpeg/builds/) 並加入 PATH，合併 MP4 與轉成 MP3 / M4A / WAV 才會成功。

## 功能

- **單支下載**：貼上連結，預覽標題後下載
- **批量清單**：可貼上一至多個連結（每行一個），按「加入清單」後可再加單項或移走，確認後才開始
- **自動擷取連結**：從整段文字抽出 YouTube 連結並去掉重複
- **播放清單**：貼上 playlist 連結會展開成多支再加入清單
- **同時下載**：可選 2–5 支
- **停止／跳過／重試**：可停整批、跳過單支，失敗可重試
- **略過已下載**：同一支不會重複抓
- **格式**：影片 MP4；音訊 MP3 / M4A / WAV
- **畫質**：最佳、4K、1080p、720p、480p
- **字幕**：可下載 SRT（中文／英文／中英），影片可內嵌
- **縮圖與資訊**：另存封面，或寫入音訊封面／metadata
- **檔名**：標題、日期、頻道
- **限速**、**截取片段**（單支）、**Cookies**（年齡限制／會員片）

## 使用

1. 上方選擇格式、畫質、檔名與儲存路徑
2. **單支下載**：貼連結，需要時填開始／結束時間，按開始下載
3. **批量下載**：
   - 貼上一至多個連結（每行一個）
   - 按 **加入清單**（播放清單會自動展開）
   - 可用「加入單項」再加，或按「移走」刪掉
   - 確認清單後按 **開始批量下載**

## 從原始碼執行

需要 Python 3.10 或以上。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.bat
```

或直接：

```powershell
.\.venv\Scripts\python.exe app.py
```

命令列單支下載：

```powershell
.\.venv\Scripts\python.exe app.py "https://www.youtube.com/watch?v=..." -q 1080p -f "影片 MP4"
```

## 打包 EXE

```powershell
.\build_exe.bat
```

完成後：

- 建置輸出：`C:\tmp\victor_yt_dist\VictorYoutubeDownloader\VictorYoutubeDownloader.exe`
- 桌面副本：`%USERPROFILE%\Desktop\Cursor Tools\Victor_Youtube_Downloader\`

請整包搬移 `VictorYoutubeDownloader.exe` 與 `_internal`。

## 注意

請只下載你有權保存的內容，並遵守 YouTube 服務條款。此工具在本機執行，不會把影片上傳到其他服務。

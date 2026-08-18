# Victor Youtube 下載器

本機 Windows 桌面程式，把 YouTube 影片或音訊下載到電腦。預設存到桌面，支援單支下載與批量下載。

公開倉庫：https://github.com/victorsuen/VictorYoutubeDownloader

## 下載

請從 [GitHub Releases](https://github.com/victorsuen/VictorYoutubeDownloader/releases/latest) 下載最新 Windows 版，解壓後執行 `VictorYoutubeDownloader.exe`。請保留整個資料夾（含 `_internal`），不要只複製 exe。

本機需已安裝 [ffmpeg](https://www.gyan.dev/ffmpeg/builds/) 並加入 PATH，合併 MP4 與轉成 MP3 / M4A / WAV 才會成功。

## 功能

- **單支下載**：貼上 `youtube.com` / `youtu.be` 連結，預覽標題後下載
- **批量下載**：每支影片有獨立進度條；一次最多同時下載 2 支，其餘排隊
- **聊天紀錄貼上**：可把 WhatsApp 等聊天內容整段貼上，程式會自動抽出 YouTube 連結並去掉重複
- **格式**：影片 MP4；音訊 MP3 / M4A / WAV
- **畫質**：最佳、1080p、720p、480p（音訊格式會停用畫質）
- 預設儲存路徑為桌面，也可改成自訂資料夾並記住
- 下載完成後可自動開啟資料夾
- 可把連結拖進視窗

## 使用

1. 打開程式，上方選擇格式、畫質與儲存路徑
2. **單支下載**：貼連結，按開始下載
3. **批量下載**：切到該分頁，貼上連結清單或聊天紀錄，確認已擷取連結後按開始批量下載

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

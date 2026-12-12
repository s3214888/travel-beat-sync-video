---
name: travel-beat-sync-video
description: 製作搭配日文歌曲（或其他音樂）的旅遊卡點剪輯影片。涵蓋 yt-dlp 下載音樂、librosa 節奏與強拍/副歌卡點偵測、Whisper 日文歌詞時間軸、PySceneDetect 精彩畫面切段，以及 FFmpeg / HyperFrames / Remotion 卡點轉場輸出。當使用者要剪輯旅遊 Vlog、Reels/Shorts、依歌曲節奏卡點切換轉場時使用。
---

# Travel Beat-Sync Video（旅遊卡點剪輯技能）

用於製作「旅遊素材 × 日文歌曲節奏卡點轉場」影片的端對端本機剪輯流程。

## 剪輯與審片交付

- 進行全片初剪、版本修訂、正式輸出或審片時，從 [剪輯、審核與交付流程](references/edit-and-review.md) 開始。該流程包括候選去重、逐格動作裁切、速度曲線、360 視角、逐鏡調色與原聲、歌詞、完整解碼及發布前確認。
- 首次部署或移交給其他機器／AI Agent（Antigravity、Codex、Claude Code）時，先讀取 [README.md](README.md) 並執行 `python scripts/check_env.py` 確認系統 CLI、Python 套件與配套外部 Skills（`heygen-com/hyperframes`、`remotion-dev/skills`）皆已就緒。
- 使用 `scripts/review_edit.py` 核對分鏡與事件格位、組裝已剪好的片段或驗收成片；需要 9:16 斜切雙格、4 格拉鍊直式條、雙視角同框、空中定格凍結幀、放射縮放模糊、動漫速度線、倒放縮時或 AI 人物發光描邊／3D 環繞光環時，呼叫 `scripts/vfx_effects.py` 渲染 Rec.709 段落。鏡頭挑選、動作切點與混音以實際播放和來源對照決定。
- 本使用者預設保留可用現場原聲。乾杯、碰杯、敲碗和類似碰撞都留接觸的一瞬，在分開前切。雪球等敘事動作要交代準備、出手、結果和反應。若下文提供一般性做法，以這些使用者偏好和該次要求為準。
- 先以手機版審閱，定稿後輸出至少 2560×1440／60 fps 的高畫質版本。使用者說先記錄時只核對及登記，等他通知再改片。


> **使用者個人旅遊剪輯風格檔案（必讀）**：剪輯本使用者的旅遊影片前，先讀取 [user-travel-style-20261208.md](references/user-travel-style-20261208.md)（7 支日本旅遊 YouTube 作品總量測），以及五份跨季節逐格內化實戰案例庫（共 70 招）：[case-kyoto-sakura-rhRFOe020ks.md](references/case-kyoto-sakura-rhRFOe020ks.md)（春櫻・靜景動拍×動景靜拍總綱與 24 招）、[case-hokkaido-2026p1-5jrnecabuko.md](references/case-hokkaido-2026p1-5jrnecabuko.md)（冬雪上集・12 招冷開場、跨景 360° 大回環、倒放縮時與飛越鏡頭）、[case-hokkaido-2026p2-9upGMFgO48I.md](references/case-hokkaido-2026p2-9upGMFgO48I.md)（冬雪下集・11 招跨地跳躍瞬移、17 連發回憶快閃與英雄慢動作）、[case-hiroshima-autumn-lOLdxlfZWGE.md](references/case-hiroshima-autumn-lOLdxlfZWGE.md)（秋楓海景・12 招拍掌／鬆葉／地標急推、超市到頂視角炙燒微故事與渡輪偽空拍），以及 [case-hokkaido-2024-_YXwEovLo8s.md](references/case-hokkaido-2024-_YXwEovLo8s.md)（快節奏冬雪・11 招 4 格拉鍊直式條、雙視角同框、乒乓交替、發光描邊、空中定格凍結幀與溫泉慢呼吸段）。

## 已安裝工具鏈

- **音樂下載**：`yt-dlp`（支援擷取高音質 `.m4a` / `.wav`）
- **節奏卡點偵測**：Python `librosa` + `scripts/analyze_beats.py`（偵測 BPM、每拍時間、每小節強拍、副歌高能量爆發點）
- **日文歌詞時間軸**：`faster-whisper` / `whisper`（`--language ja`，產出精準時間戳字幕與歌詞對位）
- **長片精彩段偵測**：`scenedetect`（PySceneDetect，從 GO 3S / DJI 長鏡頭自動切出畫面變化段）
- **環境自動健檢**：`scripts/check_env.py`（檢測 FFmpeg、Node、Python 套件與 HyperFrames / Remotion 配套 Skills，支援 `--json`）
- **後期特效與多格拼貼引擎**：`scripts/vfx_effects.py`（8 大子指令：`diag-split`、`dual-side`、`strip4`、`freeze-snap`、`zoom-warp`、`speed-lines`、`reverse-timelapse`、`glow-outline`，預設輸出 Rec.709 1440p60）
- **剪輯與渲染引擎（依需求擇一或混用）**：
  1. **FFmpeg (`ffmpeg` / `ffprobe`)**：最快速穩定的卡點硬切、速度變化、調色、`xfade` 轉場、音訊正規化（`loudnorm`）。
  2. **HyperFrames (`hyperframes`)**：HTML/CSS/JS 時間軸，適合加電影感日文/中文字卡、地點標註、照片與影片混剪（詳見 `hyperframes` / `media-use` / `slideshow` skills）。
  3. **Remotion (`remotion`)**：React 元件化動態片頭、歌詞動態卡點、地圖路線動畫（詳見 `remotion-best-practices` skills）。

---

## 標準製作流程

### 1. 取得歌曲音檔（若提供連結）
```powershell
yt-dlp -x --audio-format wav --audio-quality 0 -o "song.%(ext)s" "<URL>"
```
（若使用者已提供本機 `.mp3` / `.wav` / `.m4a`，直接使用。）

### 2. 分析歌曲節奏與卡點時間軸
執行本 skill 內建腳本：
```powershell
python scripts/analyze_beats.py "<song_path>" --out "beats.json" --min-gap 1.2
```
輸出 `beats.json` 包含：
- `bpm`：歌曲速度
- `beats`：全部節拍秒數
- `strong_cuts`：已依 `--min-gap`（預設 1.2 秒）過濾的建議卡點切點，含能量強度 `energy`（可自動區分「慢拍主歌長鏡頭」vs「副歌快剪卡點」）
- `high_energy_sections`：副歌／高潮爆發區間

### 3. （選用）日文歌詞時間軸辨識
若要在畫面壓日文歌詞或對歌詞換場，使用 `faster-whisper`（速度快）或 `whisper`：
```powershell
whisper "<song_path>" --model medium --language ja --output_format srt --word_timestamps True
```

### 4. 素材挑選與對位原則（旅遊卡點關鍵）
- **直橫向一致**：先確認目標輸出規格——橫式 Vlog（`1920x1080` / `3840x2160` 16:9）或直式 Reels/Shorts（`1080x1920` 9:16），優先從對應方向的資料夾挑片（參考 `素材總表_剪輯索引.csv`）。
- **節奏對應鏡頭長度**：
  - 前奏／主歌（低能量段）：每段 **2.0–4.0 秒**，適合風景大景、緩慢移動鏡頭、城市點燈。
  - 進副歌重拍（Drop）：用 **硬切（Hard Cut）或閃白／縮放轉場** 接最強視覺畫面（如雪景、美食特寫、全景旋轉）。
  - 副歌高能量段：每段 **0.8–1.8 秒**，依強拍或每 2 拍／4 拍精準卡點切換。
- **非線性交錯混剪（避免同場景乏味）**：不必硬性依照 Day 1→Day 5 時間順序；相鄰鏡頭主動錯開場景、景別（大景／特寫／互動）與機位（手機／DJI／GO 3S／X5），只保留開場鉤子與結尾合照的起承轉合。
- **長素材前／中／後段彈性截取**：不限「一支素材只取開頭或只用一次」。針對長鏡頭（如 GO 3S、DJI、X5 或 >10 秒手機片），可自動避開起錄／停錄晃動，依精彩度分別取 **前段、中段、後段** 多個不重疊的 1.5–3.0 秒精華段來配拍，提升畫面豐富度。
- **保留原音氛圍（選用）**：現場環境音（踩雪聲、鐵板燒滋滋聲、電車聲）可壓低至 `-18dB ~ -24dB` 與歌曲混音，比完全靜音更有旅遊臨場感。

### 5. 卡點合成與轉場策略
- **硬切（Beat Hard Cut）**：大多數日文快節奏／熱血／City Pop 旅遊片最俐落，精準對齊 `beats.json` 毫秒時間點（誤差 `< 1 frame`）。
- **FFmpeg `xfade` 轉場**：若使用 `fade` / `smoothleft` / `zoomin` / `wipeleft`（建議 0.15–0.30 秒短轉場），記得計算每段重疊偏移量 `offset = 累計時長 - 累計轉場時長`。
- **統一幀率與色彩**：混剪 iPhone `.MOV`（常為 VFR / HDR HLG）、Pixel `.mp4`、DJI、GO 3S 時，FFmpeg 強制統一輸出 `fps=30`（或 `60`）、`yuv420p`、必要時做 HDR→SDR 色調映射，避免音畫不同步或過曝。
- **Speed Ramp 與時間特效實作（依個人風格檔套用）**：
  - 支援 **蒙太奇 (Montage)**、**英雄時刻 (Hero Time)**、**子彈時間 (Bullet Time)**、**跳接 (Jump Cut)**、**閃進 (Flash In)**、**閃出 (Flash Out)**，以及 **Slow Motion / Speed Up / Freeze Frame / Reverse**。
  - FFmpeg 實作方式：以分段 `trim`＋平滑遞增/遞減 `setpts`（或 Python 產生精確幀時間重映射表）完成 Speed Ramp；`tpad=stop_mode=clone` 做 Freeze Frame；`reverse` 做倒放；60fps 原始素材優先做慢動作，30fps 需極度慢動作時加 `minterpolate` 補幀。
  - **閃出 (Flash Out) → 閃進 (Flash In)** 配對可落在歌曲重拍上，做出絲滑無縫的速度轉場。

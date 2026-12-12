# 旅遊卡點剪輯技能包（`travel-beat-sync-video`）

這是一套給 **Antigravity (AGY)、Codex、Claude Code** 等 AI Coding Agent 使用的端對端「日本旅遊多機位 × 音樂節奏卡點 MV」自動剪輯、後期特效渲染、分鏡核對與成片驗收技能包。

內含從 5 部跨季節日本旅遊代表作（春櫻京都、冬雪北海道 3 支、秋楓廣島宮島福岡）逐格拆解內化的 **70 招運鏡、物理轉場、毛片挑選與剪輯法則**，以及 **4 支可直接執行的本機自動化腳本**（含自動 10-bit HDR HLG→鮮豔 Rec.709 色調映射與 AI 人物發光描邊特效）。

---

## 一、給朋友看：收到這網址後怎麼 1 分鐘裝好？

### 方式 A：直接貼一句話給 AI（最推薦・免自己操作終端機）
打開你的 **Antigravity (AGY) / Codex / Claude Code**，直接複製貼上這段話：

> **「請幫我安裝 GitHub 上的旅遊卡點剪輯技能 `https://github.com/s3214888/travel-beat-sync-video`（優先用 `npx skills add s3214888/travel-beat-sync-video` 或 `git clone`），接著讀取其中的 `README.md` 與 `SKILL.md`，先執行 `scripts/check_env.py` 檢查我的電腦缺少哪些環境、Python 套件與配套 Skills，幫我全部自動安裝，裝完再重跑一次檢測確認全部就緒！」**

### 方式 B：自行在終端機一行安裝技能
```bash
npx skills add s3214888/travel-beat-sync-video
```
安裝後再請 AI 讀取 `README.md` 幫你補齊缺少的 FFmpeg / Python 套件與配套 Skills。

### 方式 C：若你拿到的是離線 `.zip` 檔
解壓縮到電腦任何位置（例如 `D:\travel-beat-sync-video\`），打開你的 AI Agent，把上述句子中的 GitHub 網址換成你解壓後的資料夾路徑即可。

AI 讀完下面的「給 AI Agent 的自動安裝 SOP」就會自己一步步裝好並驗收。

---

## 二、給 AI Agent 的自動安裝與部署 SOP（AGY / Codex / Claude Code 必讀）

當使用者將本技能包交給你初始化時，請依下列順序自動完成環境建置與技能安裝（執行系統安裝前簡要告知使用者即將安裝的項目，已存在的工具無需重複安裝）：

### Step 1：先執行環境檢測腳本
```bash
python scripts/check_env.py --json
```
依據輸出的 `cli`、`python_packages`、`companion_skills` 缺項，僅補裝缺少項目。

### Step 2：安裝必備系統 CLI 工具
- **Python 3.11+**（需支援 `hashlib.file_digest`）
- **FFmpeg & FFprobe**（剪輯組裝、調色、響度正規化、成片解碼驗收核心）：
  - Windows：`winget install Gyan.FFmpeg`（裝完請重開終端或重整 PATH）
  - macOS：`brew install ffmpeg`
- **Node.js 20+ & npm/npx**（安裝配套動畫字卡 Skills 用）：
  - Windows：`winget install OpenJS.NodeJS.LTS`
  - macOS：`brew install node`

### Step 3：安裝 Python 必備與特效套件
```bash
pip install yt-dlp librosa numpy scipy pillow opencv-python "scenedetect[opencv]" faster-whisper ultralytics
```
- **套件用途對照**：
  - `yt-dlp`：下載參考影片或合法授權音樂
  - `librosa`、`numpy`、`scipy`：分析歌曲 BPM、拍點、強拍與副歌高能量段（`analyze_beats.py`）
  - `opencv-python`、`pillow`：抽取多格影格審片、渲染斜切拼貼／4 格拉鍊條／空中定格／放射縮放模糊／動漫速度線（`vfx_effects.py`）
  - `scenedetect[opencv]`：自動偵測長片場景切點與分析參考影片切鏡節奏
  - `faster-whisper`（或 `openai-whisper`）：日文／中文歌詞時間軸辨識與對白檢索
  - `ultralytics`（含 PyTorch 依賴）：`vfx_effects.py glow-outline` 用於 AI 人物輪廓分割（霓虹發光描邊、3D 環繞光環、雷射橫掃）；首次執行會自動下載 `yolo11n-seg.pt` 權重檔（約 6 MB），免手動下載。

### Step 4：安裝配套外部 Skills（高質感片頭尾字卡與動態圖文）
本技能核心剪輯與特效靠 FFmpeg + Python 即可獨立運作；若需製作精緻向量片頭字卡、航空明信片開箱片頭、動態歌詞或旅遊地圖路線動畫，請替使用者自動安裝以下官方配套 Skills：

1. **HyperFrames（推薦・HTML/CSS 渲染 1440p60 向量字卡與片頭動畫）**：
   ```bash
   npm install -g hyperframes
   npx skills add heygen-com/hyperframes
   ```
   *(會一併安裝 `hyperframes`、`hyperframes-cli`、`media-use`、`slideshow`、`reverse-any-video` 等官方配套 skills)*
2. **Remotion（選用・React 元件化動態歌詞與地圖路線動畫）**：
   ```bash
   npm install -g @remotion/cli
   npx skills add remotion-dev/skills
   ```
   *(會一併安裝 `remotion-best-practices` 及其子技能)*

### Step 5：將本技能安裝至 AI Agent 的 Skills 目錄
請將整個 `travel-beat-sync-video/` 資料夾複製（或建立目錄連結）至當前環境對應的技能路徑：
- **通用／Codex／T3 Code**：`~/.agents/skills/travel-beat-sync-video/`（及 `~/.codex/skills/travel-beat-sync-video/`）
- **Claude Code**：`~/.claude/skills/travel-beat-sync-video/`
- **Antigravity (AGY)**：`~/.gemini/antigravity/skills/travel-beat-sync-video/`（若透過 T3 Code 執行，亦可同步至 `~/.t3/userdata/providers/antigravity/<hash>/config/skills/travel-beat-sync-video/`）

### Step 6：最終驗收
重跑一次：
```bash
python scripts/check_env.py
```
確認所有必備與選用元件皆顯示 `[OK]` 後，即可開始接收旅遊毛片與音樂進行剪輯！

---

## 三、技能包完整檔案地圖（共 13 個檔案）

| 檔案路徑 | 功能與用途 |
|---|---|
| `README.md` | 本說明檔：朋友上手指南、AI Agent 全自動安裝 SOP、工具與特效速查表 |
| `SKILL.md` | 技能主入口：定義工具鏈、標準剪輯流程、個人偏好優先權與所有參考庫索引 |
| `references/edit-and-review.md` | **核心實戰剪輯與驗收聖經**：毛片盤點、靜景動拍×動景靜拍總綱、8 大鏡頭切點法則、1.1–1.3x 微加速、HDR→Rec.709 調色、原聲保留混音、日文歌詞排版、兩階段交付（1080p60 審閱 → 1440p60 正式版） |
| `references/user-travel-style-20261208.md` | 7 支日本旅遊代表作量化節奏模型、字卡原則、6 種 Speed Ramp 速度曲線與高幀率慢動作規則 |
| `references/case-kyoto-sakura-rhRFOe020ks.md` | 案例庫①《櫻為有你．京都行旅》：靜景動拍×動景靜拍總綱＋24 招（物理遮擋、草莓移焦、鐵道交會／展望席、動物互動、料理三層次、第一人稱 POV） |
| `references/case-hokkaido-2026p1-5jrnecabuko.md` | 案例庫②《2026 北海道上集・煉獄開局》：12 招（紀實冷開場、放射縮放模糊轉場、9:16 斜切雙格、跨 5 景 360° 大回環、倒放壽司縮時、桌面仰角乾杯、飛越鏡頭） |
| `references/case-hokkaido-2026p2-9upGMFgO48I.md` | 案例庫③《2026 北海道下集・接著開心玩》：11 招（跨地跳躍瞬移＋光束掃描、系列前情提要、17 連發 1 秒回憶快閃、英雄慢動作砸雪球、雪地影子愛心、360° 環繞大結局） |
| `references/case-hiroshima-autumn-lOLdxlfZWGE.md` | 案例庫④《2024 福憩廣進楓日本》：12 招（拍掌轉場、鬆葉移焦、地標急推、18 秒超市購物籃→飯店頂視角噴槍炙燒微電影、硬幣比大小、路面電車／渡輪偽空拍） |
| `references/case-hokkaido-2024-_YXwEovLo8s.md` | 案例庫⑤《冬季到北海道來看雪 修正版》：11 招（4 格拉鍊直式條、左右非同步換景、人景乒乓交替、3rd+1st 雙視角同框、空中定格拍立得黑框、發光描邊特效、5 秒溫泉慢呼吸段） |
| `scripts/check_env.py` | 一鍵檢查本機 CLI 工具、Python 套件與配套 Skills 是否完整，並印出補裝指令 |
| `scripts/analyze_beats.py` | 使用 `librosa` 分析歌曲 BPM、全拍點、建議切點 `strong_cuts` 與副歌高能量區間 |
| `scripts/vfx_effects.py` | **後期特效與多格拼貼渲染引擎**（8 大子指令，自動偵測 iPhone 10-bit HDR HLG→鮮豔 Rec.709 色調映射，預設輸出 BT.709 1440p60） |
| `scripts/review_edit.py` | 分鏡 CSV 與事件切點檢查（`timeline`）、整數影格組裝（`assemble`）、全片解碼／凍結／響度驗收（`audit`） |

---

## 四、後期特效引擎 `scripts/vfx_effects.py` 8 大功能速查

所有子指令皆支援 `--width 2560 --height 1440 --fps 60 --encoder libx264|h264_qsv`：

1. **斜切白線動態雙格拼貼（9:16 × 2 → 16:9）**
   ```bash
   python scripts/vfx_effects.py diag-split left.mov right.mov out.mp4 --left-start 1.0 --right-start 0.5 --duration 3.0
   ```
2. **左右雙格並排／雙視角同框（第三人稱 × 第一人稱）**
   ```bash
   python scripts/vfx_effects.py dual-side third_person.mp4 first_person.mp4 out.mp4 --duration 3.0
   ```
3. **4 格垂直直式條拉鍊式展開／收合（9:16 × 4 → 16:9）**
   ```bash
   python scripts/vfx_effects.py strip4 f1.mov f2.mov f3.mov f4.mov out.mp4 --starts 1 0.5 2 0 --duration 2.5
   ```
4. **半空最高點定格凍結幀＋拍立得黑框閃拍**
   ```bash
   python scripts/vfx_effects.py freeze-snap jump.mp4 out.mp4 --start 2.0 --duration 2.2 --freeze-at 1.1 --hold 1.1
   ```
5. **放射狀吸進縮放模糊轉場（冷開場 → 正片主標爆發）**
   ```bash
   python scripts/vfx_effects.py zoom-warp clipA.mp4 clipB.mp4 out.mp4 --dur-a 1.5 --dur-b 2.5 --trans 0.6
   ```
6. **動漫放射狀速度線衝向鏡頭疊加**
   ```bash
   python scripts/vfx_effects.py speed-lines rush.mp4 out.mp4 --start 0.5 --duration 2.0 --density 70
   ```
7. **固定機位餐桌正放／倒放加速縮時（Reverse Timelapse）**
   ```bash
   python scripts/vfx_effects.py reverse-timelapse sushi.mp4 out.mp4 --start 0 --duration 24 --speed 8 --reverse
   ```
8. **AI 人物霓虹發光描邊 / 3D 環繞光環 / 水平雷射橫掃**（`--mode outline|ring|laser|both`、`--color gold|red|purple|cyan|pink|green`）
   ```bash
   python scripts/vfx_effects.py glow-outline snow.mp4 out.mp4 --start 1.0 --duration 2.5 --mode both --color gold
   ```

---

## 五、搭配音樂製作方式（原創無版權歌曲）

若想避免 YouTube 版權聲明、為每一趟旅程打造專屬日文／中文主題曲：
- 可使用 **Google Flow Music**（`https://www.flowmusic.app`，Lyria 模型）輸入旅程關鍵字、歌詞與目標曲風生成原創歌曲。
- 若需將單次生成（約 2:58）延展成 4 分鐘以上完整版，可讓 AI 用 FFmpeg 在樂句邊界做增益匹配＋等功率 crossfade 拼接，並做 `-14 LUFS` 響度正規化。
- 若使用既有合法音檔，直接放進專案資料夾並執行 `analyze_beats.py` 即可自動對拍。

---

## 六、給朋友的客製化小提醒

- 本技能包的預設風格源自原作者的個人日本旅遊偏好（明亮鮮豔通透調色、最低 1440p60 正式畫質、保留現場原聲、碰杯切在分開前、70 招運鏡與剪法）。
- 你完全可以直接套用；如果你有自己偏愛的色調（例如日系低飽和底片風）或片長，只需在剪輯前跟 AI 說明，或丟 1–2 支你自己的舊旅遊片讓 AI 參考微調即可！

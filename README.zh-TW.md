# FuseBead Pattern Forge（拼豆圖紙工坊）

語言：[English](./README.md) | [简体中文](./README.zh-CN.md) | **繁體中文**

**開源 AI Agent Skill 與獨立 Python 拼豆圖紙生成工具箱**：將一句話創意或平塗插畫，轉化為**像素畫師級、精準貼合真實豆板尺寸、物理結構防斷裂**的拼豆圖紙，原生內建 **Perler 5mm**、**Artkal S/C**、**Hama Midi** 與 **MARD 2.6mm** 四大品牌真實色卡。

相容 **Antigravity**、**Claude Code**、**Codex** 與獨立命令列——**100% 獨立零外部儲存庫依賴**（僅需 Python 3.9+、`numpy` 與 `Pillow`，不需 `scipy`）。

> **一句話快速開始（直接複製貼給你的 AI Agent，不需手動安裝）：**
>
> ```text
> 幫我安裝 https://github.com/cloudcreate-ai/fusebead-pattern-forge 這個拼豆圖紙 skill，然後用它幫我生成一張 29×29 單板 Perler 5mm 可愛橘貓頭像拼豆圖紙，跑完 4-鄰接防斷質檢並匯出可直接匯入 fusebeads.io 的 .fusebeads.io.json 檔案。
> ```
>
> *（給 AI Agent / 終端機參考：`npx skills add cloudcreate-ai/fusebead-pattern-forge`）*

---

## 為什麼直接叫 AI 畫「拼豆像素圖」總是翻車？

- 直接請生圖模型畫「29×29 拼豆圖」，模型會畫出大小不一的假像素方塊與大量模糊過渡雜色；
- 若把高清插畫直接縮小，小眼睛、眼神高光、鼻孔與微笑嘴都會糊成一團雜豆。

**FuseBead Pattern Forge** 自 [0x0funky/agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge)（MIT）提煉核心像素引擎，並針對拼豆物理特性重構四段式管線：

1. **無描邊平塗底圖 → 豆板安全標尺（`bead_redraw.py ask`）**：以 8×8 多數投票降取樣（絕不做雙線性模糊平均），自動依豆板預留 2–4 格頭飾安全餘量（`29×29` 單板用 `≤27×26` 標尺、`52×52` 單板用 `≤50×48` 標尺）。
2. **左側標尺對照重繪 → 100% 嚴格格點鎖定（`bead_redraw.py read`）**：讓生圖模型照著左側標尺的格子大小在右側重繪像素版（自動補回 **1px 眼神高光、連貫 `ω` 微笑嘴與層次陰影**），再透過 9 點嚴格標尺比對 + 25 點子像素相位對齊精準 1:1 讀回。
3. **真實品牌 OKLab 1:1 對應 + 拼豆物理質檢（`bead_qa.py`）**：直出 **Perler / Artkal / Hama / MARD** 真實色號（支援 `starter-24` / `kit-48` 入門套組限制），並自動檢查 **4-鄰接連通性（防熨燙後散架）**、斜角易斷橋、單鄰接易斷尖角與冷門雜色。
4. **文字字元矩陣逐格精修（`bead_edit.py`）**：輸出帶 1-indexed 座標標尺的字元網格，讓 Agent 或手動精準修改單顆豆子、統一描邊或自動補透明豆（`CLEAR`）加固，並產出前後對比圖。

---

## 實測成圖效果（全程零手工修豆）

### 1. 2.6mm 迷你豆單板（`52×52`）— 水豚頂橘子全身（`37×50`，9 色 MARD）

> 左：純降取樣標尺（眼神呆板、嘴巴斷成兩點）；右：標尺對照重繪讀回（`rulerMatch = 100.0%`，`1267/1267` 格鎖定）→ 1:1 對應 **MARD 2.6mm**（1,269 顆豆，單塊 52×52 板成品 `9.6 × 13.0 cm`，全項物理 QA 通過）。

<p align="center">
  <img src="./docs/showcase/capybara-redraw-compare.webp" alt="水豚標尺與重繪讀回對比" width="540" />
</p>
<p align="center">
  <img src="./docs/showcase/capybara-mard-review.webp" alt="水豚 37x50 MARD 拼豆圖紙與中燙預覽" width="880" />
</p>

可直接匯入工作台的範例專案：[`examples/capybara-yuzu-37x50-mard.fusebeads.io.json`](./examples/capybara-yuzu-37x50-mard.fusebeads.io.json)

---

### 2. 5mm 標準豆單板（`29×29`）— 草莓小熊大頭特寫（暖棕 `P12` 描邊，8 色 Perler）

> 以溫柔的深巧克力棕 `P12` 取代生硬純黑描邊，`bead_redraw.py` 鎖定 `567/567` 標尺格（`100.0%`），自動補齊 1px 眼神高光、腮紅、`ω` 微笑嘴與帶奶油籽的小草莓。

<p align="center">
  <img src="./docs/showcase/strawberry-bear-redraw-compare.webp" alt="草莓小熊標尺與重繪讀回對比" width="600" />
</p>
<p align="center">
  <img src="./docs/showcase/strawberry-bear-perler-review.webp" alt="草莓小熊 Perler 圖紙與中燙預覽" width="880" />
</p>

可直接匯入工作台的範例專案：[`examples/strawberry-bear-head-perler.fusebeads.io.json`](./examples/strawberry-bear-head-perler.fusebeads.io.json)

---

## 豆板尺寸與題材適配速查

| 目標豆板 | 預設參數 | 安全標尺尺寸 | 最適合的題材 | 建議色數 |
| --- | --- | --- | --- | --- |
| `14×14` 吊飾 / 鑰匙圈 | `keychain-14` | `≤12×13` (`cell=30`) | 極簡小圖示（愛心、星星、貓掌） | 4–6 色 |
| `20×8` 5.2cm 髮夾 | `hairclip-20x8` | 直出 `20×8` | 橫向趴趴貓、蝴蝶結、水果條 | 5–7 色 |
| **`29×29` 5mm 單板** | **`midi-29`** | **`≤27×26` (`cell=22`)** | **大頭特寫頭像、單顆水果/美食、粗線條 Emoji** | **6–9 色** |
| **`52×52` 2.6mm 單板** | **`mini-52`** | **`≤50×48` (`cell=12`)** | **全身 Q 版萌寵、帶配飾角色、精緻甜點** | **8–12 色** |
| `58×58` 2×2 5mm 板 | `midi-2x2` | `≤56×54` (`cell=11`) | 大幅細節角色與裝飾掛畫 | 10–15 色 |

---

## 快速上手

### 1. 複製一句話貼給你的 AI Agent（推薦）
```text
幫我安裝 https://github.com/cloudcreate-ai/fusebead-pattern-forge 這個拼豆圖紙 skill，然後用它幫我生成一張 29×29 Perler 5mm 單板的戴草莓貝雷帽柴犬大頭拼豆圖，用深棕 P12 描邊、最多 9 色，跑完 4-鄰接物理連通性質檢並匯出可匯入 fusebeads.io 的 .fusebeads.io.json 檔案。
```

### 2. Agent / 終端機參考指令
- **通用 Skills CLI（Antigravity / Claude Code / Codex / Cursor）**：
  ```bash
  npx skills add cloudcreate-ai/fusebead-pattern-forge
  ```
- **Python 依賴（Python 3.9+）**：
  ```bash
  python3 -m pip install -r requirements.txt
  # 僅依賴 numpy 與 Pillow，零 scipy、零外部儲存庫依賴
  ```
- **手動安裝**：將 `skills/fusebead-pattern-forge/` 複製到專案的 `.agents/skills/` 或全域 `~/.agents/skills/` 目錄即可。

---

## 配套免費工作台（匯入跟拼 / 跨品牌換色 / 1:1 列印 PDF）

本工具匯出的 `.fusebeads.io.json` 檔案可直接拖進以下免費本機工具使用（免註冊、圖片不離機）：

- **[FuseBeads.io（繁體中文）](https://fusebeads.io/zh-tw)** — 免費線上拼豆工作台、原創圖紙庫、四大品牌色卡平替與豆板尺寸計算機；
- **[studio.fusebeads.io](https://studio.fusebeads.io)** — 可安裝離線 PWA 工作台，支援 **Play Mode 分板跟拼（連續同色計數氣泡）** 與 **1:1 實寸列印 PDF**；
- **[cloudcreate-ai/fusebeads-studio](https://github.com/cloudcreate-ai/fusebeads-studio)** — 開源工作台引擎與桌面版安裝檔（Windows / macOS）。

---

## 開源授權與致謝

- 採用 **MIT License**（見 [`LICENSE`](./LICENSE)）。
- 標尺對照重繪（Ruler + Side-by-Side Redraw）、9 點嚴格格點鎖定、子像素相位對齊與文字矩陣精修思路提煉並改編自 **[0x0funky/agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge)**（MIT License）。

# FuseBead Pattern Forge（拼豆图纸工坊）

语言：[English](./README.md) | **简体中文** | [繁體中文](./README.zh-TW.md)

**开源 AI Agent Skill 与独立 Python 拼豆图纸生成工具箱**：将一句话创意或平涂插画，转化为**像素画师级、严卡真实豆板尺寸、物理结构防断落**的拼豆图纸，原生内置 **Perler 5mm**、**Artkal S/C**、**Hama Midi** 与 **MARD 2.6mm** 四大品牌真实色卡。

兼容 **Antigravity**、**Claude Code**、**Codex** 与独立命令行——**100% 独立零外部仓依赖**（仅需 Python 3.9+、`numpy` 与 `Pillow`，无需 `scipy`）。

> **一句话快速开始（直接复制发给你的 AI Agent，无需手动安装）：**
>
> ```text
> 帮我安装 https://github.com/cloudcreate-ai/fusebead-pattern-forge 这个拼豆图纸 skill，然后用它帮我生成一张 29×29 单板 Perler 5mm 可爱橘猫头像拼豆图纸，跑完 4-邻接防断质检并导出可直接导入 fusebeads.io 的 .fusebeads.io.json 文件。
> ```
>
> *（给 AI Agent / 终端参考：`npx skills add cloudcreate-ai/fusebead-pattern-forge`）*

---

## 为什么直接让 AI 画「拼豆像素图」总翻车？

- 直接要求生图模型画「29×29 拼豆图」，模型会画出大小不一的假像素方块和大量模糊过渡色；
- 如果把高清插画直接缩小，小眼睛、眼神高光、鼻孔和微笑嘴都会糊成一团杂色。

**FuseBead Pattern Forge** 从 [0x0funky/agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge)（MIT）提炼核心像素引擎，并针对拼豆物理特性做了四段式重构：

1. **无描边平涂底图 → 豆板安全标尺（`bead_redraw.py ask`）**：用 8×8 多数投票降采样（绝不双线性糊边），自动按豆板预留 2–4 格头饰安全余量（`29×29` 单板用 `≤27×26` 标尺、`52×52` 单板用 `≤50×48` 标尺）。
2. **左侧标尺对照重绘 → 100% 严格网格锁定（`bead_redraw.py read`）**：让生图模型照着左侧标尺的格子大小在右侧手绘像素版（自动画回 **1px 眼神高光、连贯 `ω` 微笑嘴与层次阴影**），再通过 9 点严格标尺匹配 + 25 点子像素相位对齐精确 1:1 读回。
3. **真实品牌 OKLab 1:1 映射 + 拼豆物理质检（`bead_qa.py`）**：直出 **Perler / Artkal / Hama / MARD** 真实色号（支持 `starter-24` / `kit-48` 入门套装约束），并自动检查 **4-邻接连通性（防烫后散架）**、斜角易断桥、单邻接易断尖角与冷门杂色。
4. **文本字符矩阵逐格精修（`bead_edit.py`）**：输出带 1-indexed 坐标标尺的字符网格，方便 Agent 或人类精准修改单颗豆子、统一描边或自动补透明豆（`CLEAR`）加固，并输出修改前后对比图。

---

## 实测成图效果（全程零手工修豆）

### 1. 2.6mm 迷你豆单板（`52×52`）— 卡皮巴拉顶橘子全身（`37×50`，9 色 MARD）

> 左：纯降采样标尺（眼睛无神、嘴巴断成两点）；右：标尺对照重绘读回（`rulerMatch = 100.0%`，`1267/1267` 格锁定）→ 1:1 映射 **MARD 2.6mm**（1,269 颗豆，单块 52×52 板成品 `9.6 × 13.0 cm`，全项物理 QA 通过）。

<p align="center">
  <img src="./docs/showcase/capybara-redraw-compare.webp" alt="卡皮巴拉标尺与重绘读回对比" width="540" />
</p>
<p align="center">
  <img src="./docs/showcase/capybara-mard-review.webp" alt="卡皮巴拉 37x50 MARD 拼豆图纸与中烫预览" width="880" />
</p>

可直接导入工作台的示例工程：[`examples/capybara-yuzu-37x50-mard.fusebeads.io.json`](./examples/capybara-yuzu-37x50-mard.fusebeads.io.json)

---

### 2. 5mm 标准豆单板（`29×29`）— 草莓小熊大头特写（暖棕 `P12` 描边，8 色 Perler）

> 用温柔的深巧克力棕 `P12` 替代生硬纯黑描边，`bead_redraw.py` 锁定 `567/567` 标尺格（`100.0%`），自动补齐 1px 眼神高光、腮红、`ω` 微笑嘴与带奶油籽的小草莓。

<p align="center">
  <img src="./docs/showcase/strawberry-bear-redraw-compare.webp" alt="草莓小熊标尺与重绘读回对比" width="600" />
</p>
<p align="center">
  <img src="./docs/showcase/strawberry-bear-perler-review.webp" alt="草莓小熊 Perler 图纸与中烫预览" width="880" />
</p>

可直接导入工作台的示例工程：[`examples/strawberry-bear-head-perler.fusebeads.io.json`](./examples/strawberry-bear-head-perler.fusebeads.io.json)

---

## 豆板尺寸与题材适配速查

| 目标豆板 | 预设参数 | 安全标尺尺寸 | 最适合的题材 | 推荐色数 |
| --- | --- | --- | --- | --- |
| `14×14` 挂件 | `keychain-14` | `≤12×13` (`cell=30`) | 极简小图标（爱心、星星、猫爪） | 4–6 色 |
| `20×8` 5.2cm 发夹 | `hairclip-20x8` | 直出 `20×8` | 横向趴趴猫、蝴蝶结、水果条 | 5–7 色 |
| **`29×29` 5mm 单板** | **`midi-29`** | **`≤27×26` (`cell=22`)** | **大头特写头像、单颗水果/美食、粗线条 Emoji** | **6–9 色** |
| **`52×52` 2.6mm 单板** | **`mini-52`** | **`≤50×48` (`cell=12`)** | **全身 Q 版萌宠、带配饰角色、精致甜品** | **8–12 色** |
| `58×58` 2×2 5mm 板 | `midi-2x2` | `≤56×54` (`cell=11`) | 大幅细节角色与装饰挂画 | 10–15 色 |

---

## 快速上手

### 1. 复制一句话发给你的 AI Agent（推荐）
```text
帮我安装 https://github.com/cloudcreate-ai/fusebead-pattern-forge 这个拼豆图纸 skill，然后用它帮我生成一张 29×29 Perler 5mm 单板的戴草莓贝雷帽柴犬大头拼豆图，用深棕 P12 描边、最多 9 色，跑完 4-邻接物理连通性质检并导出可导入 fusebeads.io 的 .fusebeads.io.json 文件。
```

### 2. Agent / 终端参考命令
- **通用 Skills CLI（Antigravity / Claude Code / Codex / Cursor）**：
  ```bash
  npx skills add cloudcreate-ai/fusebead-pattern-forge
  ```
- **Python 依赖（Python 3.9+）**：
  ```bash
  python3 -m pip install -r requirements.txt
  # 仅依赖 numpy 和 Pillow，零 scipy、零外部仓库依赖
  ```
- **手动安装**：将 `skills/fusebead-pattern-forge/` 复制到项目的 `.agents/skills/` 或全局 `~/.agents/skills/` 目录即可。

---

## 配套免费工作台（导入跟拼 / 跨品牌换色 / 1:1 打印 PDF）

本工具导出的 `.fusebeads.io.json` 文件可直接拖进以下免费本地工具使用（零注册、数据不上传）：

- **[FuseBeads.io](https://fusebeads.io/zh)** — 免费在线拼豆工作台、原创图纸库、四大品牌色卡平替与豆板尺寸计算器；
- **[studio.fusebeads.io](https://studio.fusebeads.io)** — 可安装离线 PWA 工作台，支持 **Play Mode 分板跟拼（连续同色计数气泡）** 与 **1:1 实寸打印 PDF**；
- **[cloudcreate-ai/fusebeads-studio](https://github.com/cloudcreate-ai/fusebeads-studio)** — 开源工作台引擎与桌面端（Windows / macOS）。

---

## 开源协议与致谢

- 采用 **MIT License**（见 [`LICENSE`](./LICENSE)）。
- 标尺对照重绘（Ruler + Side-by-Side Redraw）、9 点严格网格锁定、子像素相位对齐与文本矩阵精修思路提炼并改编自 **[0x0funky/agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge)**（MIT License）。

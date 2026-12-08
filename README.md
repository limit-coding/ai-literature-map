# AI Literature Evolution Atlas (1948–2026)

> **AI 系统文献演进全景图** —— 覆盖 **296 篇里程碑与前沿论文**、**564 条有向技术演进连线**、**8 大领域 × 30 个细分研究方向**、**Ilya Sutskever Top 30** 与 **36 篇顶会获奖论文**的离线交互式 HTML 图谱 + Zotero 无重复同步工具链。

🌐 **在线交互预览 (GitHub Pages)**: [https://limit-coding.github.io/ai-literature-map/](https://limit-coding.github.io/ai-literature-map/)

---

## ✨ 核心特性 (Features)

- **全景演进图谱（零外部 CDN、单文件离线可用）**：
  - 固定 **100% 清晰画布**（防误拖、防滚轮乱缩放），支持顶部年代快捷跳转与自然滚动浏览。
  - **点击任意节点 → 原地展开「← 前面（前置奠基）｜● 当前节点｜后面（后续演进） →」三栏脉络面板**，支持逐步前后追溯，并可一键切换 **「只看前后脉络」** 聚焦模式。
- **8 大领域 × 30 个细分研究方向（Sub-tracks）**：
  - 坚持 **“早期历史只留里程碑、2023–2026 尽可能详尽”** 的收录原则；
  - 点选任意领域即可按细分研究方向进一步钻取；支持 `⭐ Ilya 30`、`🏅 顶会获奖 (Best Paper)`、`🏆 核心里程碑`、`🚀 2025–2026 前沿`、`📥 待补清单` 快捷筛选。
- **Zotero 本地去重匹配 & 一键安全同步**：
  - 无损只读扫描本地 `~/Zotero/zotero.sqlite` 与本地 PDF 目录，自动去重，绝不重复下载已有文献；
  - 支持将缺失的 arXiv / 开放获取 PDF 增量下载并安全写入 Zotero 分类树（自动备份原库 + SQLite 完整性与外键校验），图谱中点击任意节点即可通过 `zotero://select/...` 直达 Zotero 条目。
- **三视图与阅读进度持久化**：
  - `全景演进图` / `领域阅读路线（按细分方向分组）` / `待补清单（一键导出 BibTeX / Markdown）`，个人阅读状态（未读 / 在读 / 已读）自动保存在浏览器 `localStorage`。

---

## 🗺️ 文献覆盖范围 (296 Papers · 564 Edges)

| 领域 (Domain) | 细分研究方向 (Sub-tracks) | 代表性演进主线 |
| :--- | :--- | :--- |
| **基础理论与架构** | 信息论与早期网络 · 循环与生成基石 · Transformer 与缩放律 · 高效架构与系统原语 | Shannon 1948 → Backprop → LSTM → VAE/GAN → **Transformer** → Scaling Laws → FlashAttention → Mamba → Attention Residuals |
| **计算机视觉与多模态** | 经典检测分割与跟踪 · 多模态与视觉基座 · 图像与视频生成 · 3D 重建与几何视觉 | LeNet → AlexNet → ResNet → ViT / CLIP → DDPM / DiT / ControlNet → SAM / SAM 2 / DINOv2 → NeRF / 3DGS / VGGT → Qwen2.5-VL |
| **预训练与语言模型** | 基座模型演进 · 稀疏 MoE 与长上下文 · 训练系统与推理加速 · 数据工程与评估基准 | Word2Vec → BERT / GPT-1–3 → Chinchilla / LLaMA 1–3 → Megatron / ZeRO / vLLM / FlashAttn-2/3 / FineWeb / Dolma → DeepSeek-V3 / Qwen2.5 / Kimi K2–K3 |
| **后训练与推理** | 对齐与偏好优化 · 高效微调与蒸馏 · 推理与可验证强化学习 (RLVR) | LoRA / QLoRA → InstructGPT / DPO / SimPO / ORPO → CoT / PRM → DeepSeekMath (GRPO) / o1 / **DeepSeek-R1** / Kimi k1.5 / s1 / DAPO / Dr. GRPO |
| **强化学习** | 深度 RL 算法基石 · 树搜索与博弈规划 · 离线、上下文与物理控制 RL | Sutton & Barto → DQN / TRPO / **PPO** / SAC / FlashSAC → AlphaGo / AlphaZero / MuZero → Decision Transformer / AMAGO |
| **智能体与 Agentic RL** | 经典 Agent 与工具范式 · 编程与软件工程 Agentic RL · 搜索与深度研究 Agentic RL · GUI/多轮与自演化 Agent | ReAct / Toolformer / Voyager → SWE-bench / SWE-agent / AppWorld / OSWorld / MCP → **Search-R1** / **SWE-RL** / **RAGEN / RAGEN-2** / UI-TARS / verl |
| **世界模型** | 模型强化学习 (Dreamer/TD-MPC) · 表征世界模型 (JEPA) · 视频与物理世界模型 | World Models (2018) → PlaNet / Dreamer v1–v3 / TD-MPC2 → LeCun JEPA / I-JEPA / V-JEPA 2 → Genie / Genie 2 / Sora / Cosmos / **DreamZero** |
| **具身智能与 VLA** | VLA 通用策略 · 扩散与模仿操作策略 · 动作重定向与人形全身控制 · 灵巧手与遥操作 (UMI/Dex) · 仿真基准与机器人绘画 | ALVINN → RT-1 / RT-2 / ACT / Diffusion Policy → UMI / FastUMI / OpenVLA / **π0 / π0.5** / RDT-1B / GR00T N1 / Helix → OmniRetarget / TWIST2 / SuperMimic / **AW-0** |

---

## 🚀 快速开始 (Quick Start)

项目仅依赖 Python 3.10+ 标准库，无需安装任何第三方依赖：

### 1. 生成公开离线 HTML 图谱（无需 Zotero）
```bash
python3 scripts/build_dataset.py --public --output-graph data/public_graph.json
python3 scripts/render_html.py --input data/public_graph.json --output docs/index.html
open docs/index.html
```

### 2. 结合你自己的 Zotero 库（去重匹配 + 跳转链接）
```bash
# 1) 只读扫描你的 Zotero 数据库与本地 PDF（不修改 Zotero）
python3 scripts/scan_local.py

# 2) 构建文献图谱并与本地库去重匹配，同时生成待补 BibTeX / Markdown
python3 scripts/build_dataset.py

# 3) 渲染带 Zotero 直达链接的单文件离线 HTML
python3 scripts/render_html.py
open dist/ai_literature_map.html
```

### 3. 可选：将缺失的开放获取论文自动整理进 Zotero
> ⚠️ 请先退出 Zotero 客户端再运行，脚本会自动创建时间戳备份并执行 `PRAGMA integrity_check` 与外键校验。
```bash
python3 scripts/sync_zotero.py --dry-run   # 先演练
python3 scripts/sync_zotero.py             # 增量下载缺失 PDF 并安全写入 Zotero
```

---

## 🧪 运行测试 (Tests)

```bash
python3 -m unittest discover -s tests -v
```

---

## 📁 项目结构

```text
ai-literature-map/
├── CONTRACTS.md              # 共享图谱 JSON Schema 契约
├── data/
│   ├── papers_catalog.py     # 核心基础文献目录与细分方向定义
│   └── papers_expansion.py   # V2 深度扩充文献（2023–2026 前沿 & 顶会 Best Paper）
├── scripts/
│   ├── scan_local.py         # 只读扫描 Zotero SQLite 与本地 PDF
│   ├── build_dataset.py      # 校验 DAG、匹配本地馆藏、生成图谱与待补清单
│   ├── render_html.py        # 注入 JSON 生成单文件离线 HTML
│   └── sync_zotero.py        # 增量下载 arXiv PDF 并安全同步至 Zotero
├── web/
│   └── template.html         # 零依赖离线交互式可视化前端
├── docs/
│   └── index.html            # GitHub Pages 公开版在线图谱（不含本地隐私路径）
└── tests/
    ├── test_dataset.py       # Schema / DAG / 去重匹配单测
    └── test_render.py        # HTML 注入 / 转义 / 结构单测
```

## 📄 License

[MIT](LICENSE)

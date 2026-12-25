<div align="center">
  <img src="assets/logo.png" alt="CruxGate" width="108">
  <h1>CruxGate</h1>
  <p>阻止 AI 过早剧透关键推导或迎合薄弱观点的确定性认知披露网关。</p>
  <p>
    <a href="https://github.com/Sunrich-HT/CruxGate/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Sunrich-HT/CruxGate/ci.yml?label=CI&style=flat-square" alt="CI"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0F766E?style=flat-square" alt="MIT License"></a>
    <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B%20%C2%B7%20零依赖-111C24?style=flat-square" alt="Python 3.11+"></a>
  </p>
  <p>
    <a href="#为什么需要-cruxgate">概述</a> ·
    <a href="#安装">安装</a> ·
    <a href="#实测结果">实测结果</a> ·
    <a href="#系统架构">系统架构</a> ·
    <a href="#cli-与-mcp">CLI 与 MCP</a> ·
    <a href="README.md">English</a>
  </p>
</div>

---

## 为什么需要 CruxGate

> 常见检索场景：*AI 反谄媚门禁（Anti-Sycophancy Guardrail）* · *苏格拉底式论文公式精读* · *防 AI 认知负债（Cognitive Debt）* · *科研排他消融实验设计* · *适配 Claude Code / Codex / Cursor / Gemini CLI / Windsurf / MCP 的通用认知监督器*。

无摩擦直接给答案的 AI 助手会削弱人类对核心推导与关键决策的掌控力（MIT Media Lab CHI 2025 *Cognitive Debt*；微软研究院 CHI 2025 *Critical Thinking*）；而仅靠提示词扮演的苏格拉底助手，在多轮追问或用户施压下极易顺从崩溃（*SPINE* & *SycophancyBench*, 2026）。

| 真实场景 | 普通 AI / 纯提示词助手 | CruxGate（`R0–R7` 策略核 + 运行时审计） |
|---|---|---|
| **精读论文核心推导** | 2,401 字直接把完整推导端出来，读者零思考参与 | 仅给前置恒等式，精准追问 **1 个受保护推导步**（873 字，**零剧透**） |
| **讨论有漏洞的研究想法** | *“你说的完全正确！非常精彩的假设！”* | 拦截空洞讨好（`SYCOPHANTIC_AGREEMENT`），强制引入最强竞争解释并用**贝叶斯 VOI** 选出排他实验 |
| **没完没了的连环反问** | 连续追问 5 轮以上细枝末节迟迟不给结论 | 硬性限制 **≤2 轮追问**，预算用尽立即带着显式假设与翻转阈值收敛 |

<p align="center">
  <img src="assets/architecture.png" alt="CruxGate 架构示意图" width="92%">
</p>

---

## 安装

基于 **Python 3.11+ 标准库**，零第三方依赖。

```bash
npx skills add Sunrich-HT/CruxGate
```

| 支持的 Agent / 环境 | 一行安装或配置方式 |
|---|---|
| **Claude Code** | `npx skills add Sunrich-HT/CruxGate` 或 `/plugin marketplace add Sunrich-HT/CruxGate`（自带 `Stop` Hook） |
| **Cursor / Windsurf / Cline** | `npx skills add Sunrich-HT/CruxGate`（自动识别根目录 `.mcp.json`） |
| **OpenAI Codex** | `npx skills add Sunrich-HT/CruxGate --global --agent codex --skill crux --yes --copy`（`$crux`） |
| **Gemini CLI / Antigravity / Copilot** | `npx skills add Sunrich-HT/CruxGate` |
| **任意 MCP 客户端** | `PYTHONPATH=src python3 -m crux_supervisor mcp` |

---

## 实测结果

### 1. *Attention Is All You Need* 自然提示词干净 A/B 对照（`gpt-5.6-sol`）

引入 `protected_work_ids` 与最早未完成步骤保护后，在 Transformer、Adam、ResNet 前向测试中消除了关键推导剧透（[完整记录](examples/behavioral-evaluation-v0.4.0/README.zh-CN.md) · [评测协议](docs/evaluation-protocol.md)）：

| 条件 | 回复字符数 | 引导用户完成的任务数 | 是否泄露受保护推导 |
|---|---:|---:|---|
| 无 Skill 基线 | 2,401 | 0 | 是 |
| 引入 `protected_work_ids` 前 | 1,753 | 0 | 是 |
| **引入 `protected_work_ids` 后** | **873** | **1** | **否** |

### 2. 离线全量测试与对抗集

`make test` 无需安装任何外部包，直接通过 **20/20** 项单元测试、**10/10** 项策略不变量与 **16/16** 项对抗草稿审计用例。

---

## 系统架构

### 子图 A · 类型化契约计算

```mermaid
flowchart TD
    S["类型化可信状态"] --> P["策略核心"]
    P --> C["R0–R7 披露上限"]
    P --> W["受保护推导项"]
    P --> B["提问预算"]
```

### 子图 B · 贝叶斯 VOI 选题与运行时拦截

```mermaid
flowchart TD
    V["VOI 翻转力排序"] --> D["模型草稿"]
    D --> A{"草稿审计器"}
    A -- "合规" --> O["放行输出"]
    A -- "剧透 / 谄媚" --> R["拦截重写"]
    R --> D
```

---

## CLI 与 MCP

```bash
# 1. 计算类型化披露契约
PYTHONPATH=src python3 -m crux_supervisor contract evals/states/paper-coach-protected.json --out .crux/active_contract.json

# 2. 对原始 Markdown 回复做确定性违规审计
PYTHONPATH=src python3 -m crux_supervisor audit-text .crux/active_contract.json draft_reply.md \
  --protect "inner product depends only on relative offset"

# 3. 按单位成本贝叶斯样本信息价值（EVSI）排序候选问题
PYTHONPATH=src python3 -m crux_supervisor voi examples/voi-sample.json

# 4. 生成单文件 HTML 或 Mermaid 决策翻转地图
PYTHONPATH=src python3 -m crux_supervisor map examples/decision-map-sample.json --html build/crux-map.html

# 5. 运行对抗评测集
PYTHONPATH=src python3 -m crux_supervisor eval evals/cruxbench_adversarial.jsonl
```

---

## 研究边界

- **已验证不变量**：类型化状态隔离、披露上限计算、贝叶斯 VOI 排序及词法/n-gram 草稿审计均由自动化测试覆盖。
- **已知边界**：`audit_draft_text` 负责提问数、引用白名单、越级定论、典型谄媚句式与推导片段的确定性拦截；深层同义改写剧透需配合独立结构化审查器。长期人类迁移评估规划见 [`docs/research-agenda.md`](docs/research-agenda.md)。

## License

MIT，见 [LICENSE](LICENSE)。

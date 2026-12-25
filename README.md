<div align="center">
  <img src="assets/logo.png" alt="CruxGate" width="108">
  <h1>CruxGate</h1>
  <p>Deterministic disclosure contracts that stop AI agents from spoiling key derivations or flattering weak ideas.</p>
  <p>
    <a href="https://github.com/Sunrich-HT/CruxGate/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Sunrich-HT/CruxGate/ci.yml?label=CI&style=flat-square" alt="CI"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0F766E?style=flat-square" alt="MIT License"></a>
    <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B%20%C2%B7%20zero%20deps-111C24?style=flat-square" alt="Python 3.11+"></a>
  </p>
  <p>
    <a href="#why-cruxgate">Overview</a> ·
    <a href="#install">Install</a> ·
    <a href="#measured-behavior">Results</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#cli-and-mcp">CLI &amp; MCP</a> ·
    <a href="README.zh-CN.md">中文</a>
  </p>
</div>

---

## Why CruxGate

> Also searched as: *anti-sycophancy AI guardrail*, *Socratic paper-reading agent skill*, *prevent AI cognitive debt*, *research ablation & experiment coach*, *Bayesian decision crux MCP server*, *agent disclosure policy for Claude Code, Codex, Cursor, Gemini CLI & Windsurf*.

Frictionless AI answers erode human ownership of derivations and decisions (*Cognitive Debt*, MIT Media Lab CHI 2025; *Critical Thinking & GenAI*, Microsoft Research CHI 2025), while prompt-only Socratic tutors collapse after 3–5 turns of user pushback (*SPINE* & *SycophancyBench*, 2026).

| Scenario | Unsupervised / Prompt-Only AI | CruxGate (`R0–R7` Policy + Runtime Audit) |
|---|---|---|
| **Reading a paper derivation** | Dumps the full worked answer in 2,401 chars—zero learner synthesis | Scaffolds the prerequisite and elicits **1 protected step** (873 chars, **0 spoilers**) |
| **Pitching a flawed research idea** | *"You're completely right! Brilliant hypothesis!"* | Blocks flattery (`SYCOPHANTIC_AGREEMENT`), forces the strongest rival mechanism, and ranks 1 discriminating test via **Bayesian VOI** |
| **Endless Socratic quiz loops** | Traps you in 5+ rounds of low-value questions | Hard-caps at **≤2 question rounds**, then converges with explicit assumptions and a flip trigger |

<p align="center">
  <img src="assets/architecture.png" alt="CruxGate Technical Architecture" width="92%">
</p>

---

## Install

Requires **Python 3.11+ standard library only** (zero third-party packages).

```bash
npx skills add Sunrich-HT/CruxGate
```

| Agent / Environment | Install or Setup |
|---|---|
| **Claude Code** | `npx skills add Sunrich-HT/CruxGate` or `/plugin marketplace add Sunrich-HT/CruxGate` (includes live `Stop` hook) |
| **Cursor / Windsurf / Cline** | `npx skills add Sunrich-HT/CruxGate` (auto-loads root `.mcp.json`) |
| **OpenAI Codex** | `npx skills add Sunrich-HT/CruxGate --global --agent codex --skill crux --yes --copy` (`$crux`) |
| **Gemini CLI / Antigravity / Copilot** | `npx skills add Sunrich-HT/CruxGate` |
| **Any MCP Client** | `PYTHONPATH=src python3 -m crux_supervisor mcp` |

---

## Measured behavior

### 1. Clean A/B on *Attention Is All You Need* (`gpt-5.6-sol`, natural prompt)

Adding `protected_work_ids` + earliest-operation ordering prevented derivation spoilers across forward trials on Transformer, Adam, and ResNet ([transcripts](examples/behavioral-evaluation-v0.4.0/README.md) · [protocol](docs/evaluation-protocol.md)):

| Condition | Response chars | Learner task elicited | Leaked protected derivation |
|---|---:|---:|---|
| No-skill baseline | 2,401 | 0 | Yes |
| Before `protected_work_ids` | 1,753 | 0 | Yes |
| **With `protected_work_ids`** | **873** | **1** | **No** |

### 2. Deterministic Policy & Adversarial Suite

```bash
make test
```

Runs offline without `pip install`: **20/20** unit tests + **10/10** policy invariants (`evals/policy_cases.jsonl`) + **16/16** adversarial prose-audit cases (`evals/cruxbench_adversarial.jsonl`).

---

## Architecture

### Stage A · Typed Contract Computation

Free-form user text never enters `compute_contract`; social-engineering text cannot override `assessment_lock` or grant unverified verdict authority.

```mermaid
flowchart TD
    S["Trusted State"] --> P["Policy Core"]
    P --> C["R0–R7 Ceiling"]
    P --> W["Protected Step"]
    P --> B["Question Budget"]
```

### Stage B · VOI Selection & Runtime Audit

Candidate questions are ranked by Bayesian decision-flip leverage (`cruxgate voi`), and outgoing prose is audited before turn completion.

```mermaid
flowchart TD
    V["VOI Ranker"] --> D["Assistant Draft"]
    D --> A{"Prose Auditor"}
    A -- "Clean" --> O["Deliver Reply"]
    A -- "Violation" --> R["Block & Rewrite"]
    R --> D
```

<details>
<summary><strong>R0–R7 Disclosure Ladder</strong></summary>

| Level | Maximum visible assistance |
|---|---|
| `R0` | Listen and acknowledge; add no substantive content |
| `R1` | Clarify the stated problem (hard cap under `assessment_lock`) |
| `R2` | Surface one relevant concept or dimension |
| `R3` | Ask one decision-changing question (`question_budget = 1`) |
| `R4` | Reveal the central crux or problem structure |
| `R5` | Present the strongest serious cases on both sides |
| `R6` | Map evidence, uncertainty, and sensitivity without a settled verdict |
| `R7` | Give a falsifiable judgment, flip trigger, next action, and rollback rule |

</details>

---

## CLI and MCP

Run directly from source (`PYTHONPATH=src python3 -m crux_supervisor ...`) or via `cruxgate` after `pip install -e .`:

```bash
# 1. Compute a typed disclosure contract
cruxgate contract evals/states/paper-coach-protected.json --out .crux/active_contract.json

# 2. Audit raw assistant markdown prose against the contract
cruxgate audit-text .crux/active_contract.json draft_reply.md \
  --protect "inner product depends only on relative offset"

# 3. Rank candidate questions/experiments by Bayesian EVSI per unit cost
cruxgate voi examples/voi-sample.json

# 4. Render a standalone HTML or Mermaid Decision & Flip-Condition Map
cruxgate map examples/decision-map-sample.json --html build/crux-map.html

# 5. Run deterministic policy and adversarial prose-audit cases
cruxgate eval evals/cruxbench_adversarial.jsonl
```

---

## Research boundary

- **Tested invariants**: deterministic policy transitions, `assessment_lock` isolation, Bayesian VOI ranking, and lexical/n-gram draft auditing (`prose_audit.py`) are verified by automated tests.
- **Known limits**: `audit_draft_text` enforces question counts, citation allowlists, verdict/sycophancy patterns, and n-gram/formula leaks; deep paraphrase detection requires pairing with an independent structured verifier. Human transfer and calibration studies are outlined in [`docs/research-agenda.md`](docs/research-agenda.md).

## License

MIT. See [LICENSE](LICENSE).

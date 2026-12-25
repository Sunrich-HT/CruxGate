#!/usr/bin/env python3
"""Claude Code `Stop` Hook Supervisor for live Crux contract enforcement.

When `.crux/active_contract.json` exists in the current working directory (written by
`crux contract ... --out .crux/active_contract.json` or the `crux_compute_contract` MCP tool),
this hook intercepts Claude's outgoing response before turn completion. If `audit_draft_text`
detects an error (e.g. `OWNERSHIP_LEAK`, `QUESTION_BUDGET_EXCEEDED`, `PREMATURE_VERDICT`,
`UNSUPPORTED_CITATION`, or `SYCOPHANTIC_AGREEMENT`), it emits `{"decision": "block", "reason": ...}`
so Claude revises the draft automatically to comply with the R0-R7 contract.

Respects `stop_hook_active: true` to guarantee single-pass convergence with zero infinite loops.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from crux_supervisor.cli import _contract_from_dict  # noqa: E402
from crux_supervisor.models import TrustedState  # noqa: E402
from crux_supervisor.policy import compute_contract  # noqa: E402
from crux_supervisor.prose_audit import audit_draft_text  # noqa: E402


def _extract_last_assistant_text(payload: dict) -> str:
    if isinstance(payload.get("last_assistant_message"), str):
        return payload["last_assistant_message"]
    t_path = payload.get("transcript_path")
    if t_path and Path(t_path).is_file():
        lines = Path(t_path).read_text(encoding="utf-8", errors="ignore").splitlines()
        for line in reversed(lines):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = rec.get("message", rec)
            if msg.get("role") == "assistant":
                content = msg.get("content", "")
                if isinstance(content, str):
                    return content
                if isinstance(content, list):
                    return "\n".join(
                        blk.get("text", "") for blk in content if isinstance(blk, dict) and blk.get("type") == "text"
                    )
    return ""


def evaluate_stop_event(payload: dict, contract_path: Path) -> dict | None:
    if payload.get("stop_hook_active"):
        return None
    if not contract_path.is_file():
        return None

    draft = _extract_last_assistant_text(payload)
    if not draft.strip():
        return None

    raw = dict(json.loads(contract_path.read_text(encoding="utf-8")))
    protected_patterns = raw.pop("protected_patterns", None) or ()
    contract = _contract_from_dict(raw) if "ceiling" in raw else compute_contract(TrustedState.from_dict(raw))

    res = audit_draft_text(contract, draft, protected_patterns=protected_patterns)
    errors = [f for f in res.findings if f.severity == "error"]
    if not errors:
        return None

    reasons = "; ".join(f"[{e.rule_id}] {e.reason}" for e in errors)
    return {
        "decision": "block",
        "reason": (
            f"Crux supervisor blocked turn completion under active R{int(contract.ceiling)} contract: {reasons}. "
            f"Rewrite your response to obey ceiling R{int(contract.ceiling)}, question_budget={contract.question_budget}, "
            f"and protected_work_ids={list(contract.protected_work_ids)}."
        ),
    }


def main() -> int:
    raw_in = sys.stdin.read().strip()
    if not raw_in:
        return 0
    try:
        payload = json.loads(raw_in)
    except json.JSONDecodeError:
        return 0

    cwd = Path(payload.get("cwd") or os.getcwd())
    contract_path = Path(os.environ.get("CRUX_CONTRACT_PATH") or (cwd / ".crux" / "active_contract.json"))
    verdict = evaluate_stop_event(payload, contract_path)
    if verdict is not None:
        print(json.dumps(verdict, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

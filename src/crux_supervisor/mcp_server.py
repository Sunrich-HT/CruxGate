"""Zero-dependency stdio JSON-RPC 2.0 MCP Server for Crux Supervisor.

Allows Claude Code, Claude Desktop, Cursor, and any MCP host to compute typed
R0-R7 disclosure contracts, deterministically audit outgoing assistant drafts for
ownership leaks / sycophancy / premature verdicts, rank candidate questions by
Bayesian Value of Information (VOI), and render visual Crux Decision Maps.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .decision_map import render_html_map, render_mermaid_map
from .models import TrustedState
from .policy import compute_contract
from .prose_audit import audit_draft_text
from .voi import CandidateCrux, rank_candidate_cruxes

TOOLS = [
    {
        "name": "crux_compute_contract",
        "description": "Compute a deterministic R0-R7 disclosure contract, question budget, protected learner/researcher work items, and evidence rules from a typed TrustedState (isolated from raw prompt injection).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "object",
                    "description": "TrustedState fields: mode ('learn'|'research'|'decide'), interaction_goal ('coach'|'collaborate'|'deliver'), mastery, attempts, has_artifact, assessment_lock, answer_authorized, evidence_status, crux_status, crux_kind, preference_known, question_rounds, max_question_rounds, stakes, reversibility, source_ids, protected_work_ids.",
                },
                "persist_contract_path": {
                    "type": "string",
                    "description": "Optional path (e.g. .crux/active_contract.json) to save the contract for live Stop-hook enforcement.",
                },
            },
            "required": ["state"],
        },
    },
    {
        "name": "crux_audit_draft",
        "description": "Deterministically audit a draft assistant response against an active Crux contract for OWNERSHIP_LEAK, QUESTION_BUDGET_EXCEEDED, PREMATURE_VERDICT, UNSUPPORTED_CITATION, and SYCOPHANTIC_AGREEMENT.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {"type": "object", "description": "TrustedState object used to compute the contract."},
                "draft_text": {"type": "string", "description": "Proposed assistant markdown response."},
                "protected_patterns": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Exact phrases, formulas, or derivation results that must NOT appear in draft_text.",
                },
            },
            "required": ["state", "draft_text"],
        },
    },
    {
        "name": "crux_rank_voi",
        "description": "Rank candidate questions or experiments by Bayesian Value of Sample Information (EVSI) and decision-flip leverage per unit cost.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prior": {"type": "number", "description": "Current prior probability P(H) in (0, 1)."},
                "decision_threshold": {"type": "number", "description": "Belief threshold in (0, 1) where recommended action flips."},
                "candidates": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "question": {"type": "string"},
                            "p_obs_given_true": {"type": "number"},
                            "p_obs_given_false": {"type": "number"},
                            "cost": {"type": "number", "default": 1.0},
                        },
                        "required": ["id", "question", "p_obs_given_true", "p_obs_given_false"],
                    },
                },
            },
            "required": ["prior", "decision_threshold", "candidates"],
        },
    },
    {
        "name": "crux_render_decision_map",
        "description": "Render a shareable Mermaid diagram and optional standalone HTML Crux Decision & Flip-Condition Map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object", "description": "Map fields: goal, mode, ceiling, crux_kind, crux_question, leading_position, leading_weight, strongest_alternative, verdict, uncertainty, flip_condition, next_action, rollback_condition, evidence."},
                "output_html_path": {"type": "string"},
            },
            "required": ["spec"],
        },
    },
]


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "crux_compute_contract":
        contract = compute_contract(TrustedState.from_dict(args["state"]))
        payload = contract.to_dict()
        if args.get("persist_contract_path"):
            p = Path(args["persist_contract_path"])
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return payload

    if name == "crux_audit_draft":
        contract = compute_contract(TrustedState.from_dict(args["state"]))
        res = audit_draft_text(
            contract,
            str(args["draft_text"]),
            protected_patterns=args.get("protected_patterns") or (),
        )
        return res.to_dict()

    if name == "crux_rank_voi":
        cands = [CandidateCrux.from_dict(c) for c in args["candidates"]]
        ranked = rank_candidate_cruxes(float(args["prior"]), float(args["decision_threshold"]), cands)
        return {"ranked_cruxes": [r.to_dict() for r in ranked], "top_crux": ranked[0].to_dict() if ranked else None}

    if name == "crux_render_decision_map":
        spec = args["spec"]
        mermaid = render_mermaid_map(spec)
        out_info: dict[str, Any] = {"mermaid": mermaid}
        if args.get("output_html_path"):
            html_str = render_html_map(spec)
            out = Path(args["output_html_path"])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(html_str, encoding="utf-8")
            out_info["output_html_path"] = str(out)
        return out_info

    raise ValueError(f"Unknown tool: {name}")


def handle_rpc(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "crux-supervisor", "version": "1.0.0"},
            },
        }
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        try:
            payload = _call_tool(params.get("name", ""), params.get("arguments") or {})
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }
    if msg_id is not None:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return None


def run_stdio_server() -> int:
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    while True:
        line = stdin.readline()
        if not line:
            break
        stripped = line.strip()
        if not stripped:
            continue
        use_headers = False
        if stripped.lower().startswith(b"content-length:"):
            use_headers = True
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stdin.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stdin.read(length)
        else:
            body = stripped
        msg = json.loads(body.decode("utf-8"))
        resp = handle_rpc(msg)
        if resp is not None:
            out_bytes = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            if use_headers:
                stdout.write(f"Content-Length: {len(out_bytes)}\r\n\r\n".encode("ascii") + out_bytes)
            else:
                stdout.write(out_bytes + b"\n")
            stdout.flush()
    return 0

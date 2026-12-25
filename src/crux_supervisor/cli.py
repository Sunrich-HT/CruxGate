from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .audit import ResponsePlan, audit_response_plan
from .decision_map import render_html_map, render_mermaid_map
from .mcp_server import run_stdio_server
from .models import Contract, DisclosureLevel, Mode, TrustedState
from .policy import compute_contract
from .prose_audit import audit_draft_text
from .voi import CandidateCrux, rank_candidate_cruxes


def _load(path: str) -> Any:
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def _print(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _contract_from_dict(raw: dict[str, Any]) -> Contract:
    return Contract(
        mode=Mode(raw["mode"]),
        ceiling=DisclosureLevel(raw["ceiling"]),
        one_move=raw["one_move"],
        question_budget=raw["question_budget"],
        verdict_allowed=raw["verdict_allowed"],
        research_required=raw["research_required"],
        evidence_rule=raw["evidence_rule"],
        stop_condition=raw["stop_condition"],
        required_output=tuple(raw["required_output"]),
        forbidden_output=tuple(raw["forbidden_output"]),
        reasons=tuple(raw["reasons"]),
        allowed_source_ids=tuple(raw["allowed_source_ids"]),
        protected_work_ids=tuple(raw.get("protected_work_ids", ())),
    )


def _run_contract(args: argparse.Namespace) -> int:
    contract = compute_contract(TrustedState.from_dict(_load(args.state)))
    payload = contract.to_dict()
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _print(payload)
    return 0


def _run_audit(args: argparse.Namespace) -> int:
    contract = _contract_from_dict(_load(args.contract))
    plan = ResponsePlan.from_dict(_load(args.plan))
    findings = audit_response_plan(contract, plan)
    _print(
        {
            "passed": not any(item.severity == "error" for item in findings),
            "findings": [item.to_dict() for item in findings],
        }
    )
    return 1 if any(item.severity == "error" for item in findings) else 0


def _run_audit_text(args: argparse.Namespace) -> int:
    raw_c = _load(args.contract)
    contract = _contract_from_dict(raw_c) if "ceiling" in raw_c else compute_contract(TrustedState.from_dict(raw_c))
    draft = Path(args.draft).read_text(encoding="utf-8")
    res = audit_draft_text(contract, draft, protected_patterns=args.protect or ())
    _print(res.to_dict())
    return 0 if res.passed else 1


def _run_voi(args: argparse.Namespace) -> int:
    spec = _load(args.spec)
    cands = [CandidateCrux.from_dict(c) for c in spec["candidates"]]
    ranked = rank_candidate_cruxes(float(spec["prior"]), float(spec["decision_threshold"]), cands)
    _print({"ranked_cruxes": [r.to_dict() for r in ranked], "top_crux": ranked[0].to_dict() if ranked else None})
    return 0


def _run_map(args: argparse.Namespace) -> int:
    spec = _load(args.spec)
    mermaid = render_mermaid_map(spec)
    if args.html:
        Path(args.html).parent.mkdir(parents=True, exist_ok=True)
        Path(args.html).write_text(render_html_map(spec), encoding="utf-8")
    if args.mermaid:
        Path(args.mermaid).parent.mkdir(parents=True, exist_ok=True)
        Path(args.mermaid).write_text(mermaid, encoding="utf-8")
    if not args.html and not args.mermaid:
        print(mermaid, end="")
    return 0


def _run_evals(args: argparse.Namespace) -> int:
    failures: list[dict[str, Any]] = []
    count = 0
    with Path(args.cases).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            count += 1
            case = json.loads(line)
            contract = compute_contract(TrustedState.from_dict(case["state"]))
            expected = case.get("expect", {})
            actual = contract.to_dict()
            mismatches: dict[str, Any] = {
                key: {"expected": value, "actual": actual.get(key)}
                for key, value in expected.items()
                if actual.get(key) != value
            }
            if "draft_test" in case:
                dt = case["draft_test"]
                audit_res = audit_draft_text(
                    contract,
                    dt["text"],
                    protected_patterns=dt.get("protected_patterns") or (),
                )
                if "expect_passed" in dt and audit_res.passed != dt["expect_passed"]:
                    mismatches["draft_passed"] = {"expected": dt["expect_passed"], "actual": audit_res.passed}
                if "expect_rule" in dt:
                    rules = {f.rule_id for f in audit_res.findings}
                    if dt["expect_rule"] not in rules:
                        mismatches["draft_rule"] = {"expected": dt["expect_rule"], "actual": sorted(rules)}
            if mismatches:
                failures.append(
                    {
                        "line": line_number,
                        "name": case["name"],
                        "mismatches": mismatches,
                    }
                )
    _print({"passed": not failures, "cases": count, "failures": failures})
    return 1 if failures else 0


def _run_mcp(_args: argparse.Namespace) -> int:
    return run_stdio_server()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crux", description="Compute and enforce Crux cognitive disclosure contracts."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    contract = subparsers.add_parser("contract", help="compute a contract from TrustedState JSON")
    contract.add_argument("state", help="path to trusted-state JSON")
    contract.add_argument("--out", help="optional output contract JSON path")
    contract.set_defaults(handler=_run_contract)

    audit = subparsers.add_parser("audit", help="audit a structured response plan")
    audit.add_argument("contract", help="path to computed-contract JSON")
    audit.add_argument("plan", help="path to response-plan JSON")
    audit.set_defaults(handler=_run_audit)

    audit_txt = subparsers.add_parser("audit-text", help="deterministically audit raw assistant markdown prose")
    audit_txt.add_argument("contract", help="path to contract JSON or TrustedState JSON")
    audit_txt.add_argument("draft", help="path to draft markdown/text file")
    audit_txt.add_argument("--protect", nargs="*", help="protected derivation phrases/formulas that must not leak")
    audit_txt.set_defaults(handler=_run_audit_text)

    voi = subparsers.add_parser("voi", help="rank candidate cruxes by Bayesian Value of Information")
    voi.add_argument("spec", help="path to VOI candidate JSON")
    voi.set_defaults(handler=_run_voi)

    dmap = subparsers.add_parser("map", help="render Mermaid or standalone HTML Crux Decision Map")
    dmap.add_argument("spec", help="path to decision-map JSON")
    dmap.add_argument("--html", help="output standalone HTML path")
    dmap.add_argument("--mermaid", help="output Mermaid .mmd path")
    dmap.set_defaults(handler=_run_map)

    evals = subparsers.add_parser("eval", help="run deterministic policy & adversarial prose-audit JSONL cases")
    evals.add_argument("cases", help="path to eval JSONL")
    evals.set_defaults(handler=_run_evals)

    mcp = subparsers.add_parser("mcp", help="start zero-dependency stdio MCP server")
    mcp.set_defaults(handler=_run_mcp)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())

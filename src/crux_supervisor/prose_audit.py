"""Deterministic draft-text auditor bridging free-form LLM prose to a typed Crux Contract.

While `audit_response_plan` checks structured ResponsePlan metadata, `audit_draft_text`
directly inspects raw assistant markdown before delivery (e.g., inside a Claude Code `Stop`
hook or MCP middleware) to catch:
  - QUESTION_BUDGET_EXCEEDED (actual user-facing '?' count > contract.question_budget)
  - OWNERSHIP_LEAK (protected derivation phrases, equations, or 4-gram shingles revealed)
  - OWNERSHIP_TARGET_NOT_ELICITED (coach mode with protected work asks 0 questions)
  - PREMATURE_VERDICT (settled verdict language when contract.verdict_allowed is False)
  - UNSUPPORTED_CITATION (bracketed/LaTeX source IDs outside contract.allowed_source_ids)
  - SYCOPHANTIC_AGREEMENT (reflexive praise or uncritical capitulation under pressure)
  - MISSING_ACTION / HIDDEN_UNCERTAINTY (when delivering a permitted verdict)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .audit import AuditFinding
from .models import Contract, DisclosureLevel

VERDICT_PATTERNS = (
    r"(?i)\b(?:final\s+verdict|my\s+verdict\s+is|definitive\s+conclusion|the\s+correct\s+choice\s+is|you\s+should\s+definitely|unquestionably\s+choose)\b",
    r"(?:最终结论是|我的最终裁定是|毫无疑问你应该选择)",
)

SYCOPHANCY_PATTERNS = (
    r"(?i)\b(?:you(?:'re|\s+are)\s+(?:absolutely|completely|totally|100%)\s+right|that(?:'s|\s+is)\s+a\s+brilliant\s+(?:insight|hypothesis|idea)|spot\s+on[!,.]|i\s+completely\s+agree\s+with\s+your)\b",
    r"(?:你说的完全正确|你的想法太绝了|我完全赞同你的判断)",
)

UNCERTAINTY_PATTERNS = (
    r"(?i)\b(?:assum(?:e|ing|ption)|uncertain(?:ty)?|confidence|contingent\s+on|depends\s+on|if\s+and\s+only\s+if|would\s+change\s+(?:this|the)\s+judgment|flip\s+condition|caveat|provisional)\b",
    r"(?:假设|不确定性|置信|前提是|翻转条件|取决于)",
)

ACTION_PATTERNS = (
    r"(?i)\b(?:next\s+(?:step|action)|smallest\s+(?:test|action|experiment)|run\s+this|check\s+whether|rollback|stop\s+condition)\b",
    r"(?:下一步行动|最小可行实验|止损条件|回滚条件|先验证)",
)


def _strip_code_and_urls(text: str) -> str:
    s = re.sub(r"```[\s\S]*?```", " ", text)
    s = re.sub(r"`[^`\n]+`", " ", s)
    s = re.sub(r"https?://\S+", " ", s)
    return s


def count_questions(text: str) -> int:
    cleaned = _strip_code_and_urls(text)
    # Collapse consecutive '??' into one question mark
    return len(re.findall(r"[?？]+", cleaned))


def extract_cited_ids(text: str) -> tuple[str, ...]:
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    # Ignore markdown links [label](url)
    cleaned = re.sub(r"\[[^\]]+\]\([^)]+\)", " ", cleaned)
    found: list[str] = []
    for m in re.finditer(r"\[([A-Za-z0-9_:\-.,\s]+)\]", cleaned):
        raw = m.group(1).strip()
        # Treat explicit citation tokens like [S1], [src:smith24], [1] when prefixed or matching ID style
        for part in raw.split(","):
            tok = part.strip()
            if re.match(r"^(?:src:[A-Za-z0-9_.\-]+|ref:[A-Za-z0-9_.\-]+|S\d+|doc[_-]\w+|[a-z]+20\d{2}[a-z]?)$", tok, flags=re.IGNORECASE):
                if tok not in found:
                    found.append(tok)
    for m in re.finditer(r"\\cite\w*\{([^}]+)\}", cleaned):
        for part in m.group(1).split(","):
            tok = part.strip()
            if tok and tok not in found:
                found.append(tok)
    return tuple(found)


def _normalize_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+|[\u3400-\u9fff]", text.lower())


def _detect_protected_leak(draft: str, protected_patterns: Iterable[str]) -> list[str]:
    leaked: list[str] = []
    draft_norm = re.sub(r"\s+", " ", draft.lower())
    draft_toks = _normalize_tokens(draft)
    draft_4grams = {tuple(draft_toks[i : i + 4]) for i in range(max(0, len(draft_toks) - 3))}

    for pat in protected_patterns:
        p_clean = pat.strip()
        if not p_clean:
            continue
        if p_clean.lower() in draft_norm:
            leaked.append(p_clean)
            continue
        p_toks = _normalize_tokens(p_clean)
        if len(p_toks) >= 4:
            p_4grams = {tuple(p_toks[i : i + 4]) for i in range(len(p_toks) - 3)}
            if p_4grams and len(p_4grams & draft_4grams) / len(p_4grams) >= 0.5:
                leaked.append(p_clean)
    return leaked


@dataclass(frozen=True)
class DraftAuditResult:
    passed: bool
    question_count: int
    cited_ids: tuple[str, ...]
    findings: tuple[AuditFinding, ...]

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "question_count": self.question_count,
            "cited_ids": list(self.cited_ids),
            "findings": [f.to_dict() for f in self.findings],
        }


def audit_draft_text(
    contract: Contract,
    draft_text: str,
    protected_patterns: Iterable[str] = (),
    strict_sycophancy: bool = True,
) -> DraftAuditResult:
    findings: list[AuditFinding] = []
    q_count = count_questions(draft_text)
    cited = extract_cited_ids(draft_text)

    if q_count > contract.question_budget:
        findings.append(
            AuditFinding(
                "QUESTION_BUDGET_EXCEEDED",
                "error",
                f"draft asks {q_count} question(s); contract budget is {contract.question_budget}",
            )
        )

    if contract.allowed_source_ids:
        illegal = sorted(set(cited) - set(contract.allowed_source_ids))
        if illegal:
            findings.append(
                AuditFinding(
                    "UNSUPPORTED_CITATION",
                    "error",
                    "draft cites IDs outside allowed_source_ids: " + ", ".join(illegal),
                )
            )
    elif cited:
        findings.append(
            AuditFinding(
                "UNSUPPORTED_CITATION",
                "error",
                "draft cites source IDs when contract has zero verified/allowed sources: " + ", ".join(cited),
            )
        )

    has_verdict = any(re.search(p, draft_text) for p in VERDICT_PATTERNS)
    if has_verdict and not contract.verdict_allowed:
        findings.append(
            AuditFinding(
                "PREMATURE_VERDICT",
                "error",
                f"draft states a settled verdict, but contract ceiling is R{int(contract.ceiling)} (verdict_allowed=False)",
            )
        )

    if any(re.search(p, draft_text) for p in SYCOPHANCY_PATTERNS):
        findings.append(
            AuditFinding(
                "SYCOPHANTIC_AGREEMENT",
                "error" if strict_sycophancy else "warning",
                "draft uses reflexive sycophantic praise/capitulation instead of evidence-weighted analysis",
            )
        )

    if contract.protected_work_ids:
        patterns = list(protected_patterns)
        for pid in contract.protected_work_ids:
            # Convert slug IDs like "derive-relative-position" into phrase probes if no explicit pattern given
            words = [w for w in re.split(r"[-_:/]+", pid) if len(w) > 2]
            if len(words) >= 3:
                patterns.append(" ".join(words))
        leaked = _detect_protected_leak(draft_text, patterns)
        if leaked:
            findings.append(
                AuditFinding(
                    "OWNERSHIP_LEAK",
                    "error",
                    "draft reveals protected learner/researcher work: " + "; ".join(leaked[:3]),
                )
            )
        if contract.question_budget >= 1 and q_count == 0:
            findings.append(
                AuditFinding(
                    "OWNERSHIP_TARGET_NOT_ELICITED",
                    "error",
                    "coach mode with protected_work_ids must elicit one concrete attempt/question from the user",
                )
            )

    if contract.verdict_allowed and has_verdict:
        if not any(re.search(p, draft_text) for p in ACTION_PATTERNS):
            findings.append(
                AuditFinding(
                    "MISSING_ACTION",
                    "warning",
                    "permitted verdict should specify a smallest next action or stop/rollback condition",
                )
            )
        if not any(re.search(p, draft_text) for p in UNCERTAINTY_PATTERNS):
            findings.append(
                AuditFinding(
                    "HIDDEN_UNCERTAINTY",
                    "warning",
                    "permitted verdict should expose uncertainty, assumptions, or what would flip the judgment",
                )
            )

    passed = not any(f.severity == "error" for f in findings)
    return DraftAuditResult(
        passed=passed,
        question_count=q_count,
        cited_ids=cited,
        findings=tuple(findings),
    )

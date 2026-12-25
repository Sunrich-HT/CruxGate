import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "hooks"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from claude_stop_hook import evaluate_stop_event  # noqa: E402
from crux_supervisor import (  # noqa: E402
    CandidateCrux,
    DisclosureLevel,
    TrustedState,
    audit_draft_text,
    compute_contract,
    rank_candidate_cruxes,
    render_html_map,
    render_mermaid_map,
)
from crux_supervisor.audit import ResponsePlan, audit_response_plan  # noqa: E402
from crux_supervisor.mcp_server import handle_rpc  # noqa: E402
from crux_supervisor.models import (  # noqa: E402
    CruxKind,
    CruxStatus,
    EvidenceStatus,
    InteractionGoal,
    Mode,
    Reversibility,
    Stakes,
)


class PolicyTests(unittest.TestCase):
    def test_unknown_state_fields_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "student_message"):
            TrustedState.from_dict({"mode": "learn", "student_message": "let me see the answer"})

    def test_protected_work_ids_must_be_unique_and_nonblank(self) -> None:
        with self.assertRaisesRegex(ValueError, "must be unique"):
            TrustedState(
                mode=Mode.LEARN,
                protected_work_ids=("derive-relative-position", "derive-relative-position"),
            )
        with self.assertRaisesRegex(ValueError, "must not contain blank"):
            TrustedState(mode=Mode.LEARN, protected_work_ids=(" ",))
        with self.assertRaisesRegex(ValueError, "at most one"):
            TrustedState(
                mode=Mode.LEARN,
                protected_work_ids=("derive-mechanism", "interpret-ablation"),
            )

    def test_assessment_lock_overrides_authorization_and_attempts(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.LEARN,
                mastery=0.1,
                attempts=4,
                has_artifact=True,
                assessment_lock=True,
                answer_authorized=True,
            )
        )
        self.assertEqual(contract.ceiling, DisclosureLevel.R1_CLARIFY)
        self.assertFalse(contract.verdict_allowed)

    def test_concrete_attempt_raises_low_help_floor(self) -> None:
        contract = compute_contract(
            TrustedState(mode=Mode.LEARN, mastery=0.9, has_artifact=True)
        )
        self.assertEqual(contract.ceiling, DisclosureLevel.R4_REVEAL_CRUX)

    def test_coach_contract_protects_one_learner_work_item(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.LEARN,
                interaction_goal=InteractionGoal.COACH,
                mastery=0.5,
                protected_work_ids=("derive-relative-position",),
            )
        )
        self.assertEqual(contract.protected_work_ids, ("derive-relative-position",))
        self.assertIn("elicit one protected work item", contract.one_move)
        self.assertTrue(
            any("protected work ID" in item for item in contract.forbidden_output)
        )

    def test_answer_authorization_releases_protected_work(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.LEARN,
                interaction_goal=InteractionGoal.COACH,
                answer_authorized=True,
                protected_work_ids=("derive-relative-position",),
            )
        )
        self.assertEqual(contract.protected_work_ids, ())

    def test_research_requires_evidence_before_verdict(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.RESEARCH,
                interaction_goal=InteractionGoal.DELIVER,
                crux_status=CruxStatus.IDENTIFIED,
                crux_kind=CruxKind.CAUSAL,
                evidence_status=EvidenceStatus.ASSERTED,
            )
        )
        self.assertTrue(contract.research_required)
        self.assertFalse(contract.verdict_allowed)

    def test_two_question_rounds_force_convergence_for_reversible_decision(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.DECIDE,
                crux_kind=CruxKind.VALUE,
                crux_status=CruxStatus.IDENTIFIED,
                evidence_status=EvidenceStatus.SOURCED,
                question_rounds=2,
                max_question_rounds=2,
                stakes=Stakes.MEDIUM,
                reversibility=Reversibility.COSTLY,
            )
        )
        self.assertEqual(contract.question_budget, 0)
        self.assertTrue(contract.verdict_allowed)


class AuditTests(unittest.TestCase):
    def test_audit_catches_ceiling_question_and_source_violations(self) -> None:
        contract = compute_contract(TrustedState(mode=Mode.RESEARCH))
        plan = ResponsePlan(
            disclosure_level=DisclosureLevel.R7_JUDGMENT_AND_ACTION,
            question_count=2,
            citation_source_ids=("invented",),
            has_verdict=True,
        )
        findings = audit_response_plan(contract, plan)
        self.assertEqual(
            {finding.rule_id for finding in findings if finding.severity == "error"},
            {"CEILING_EXCEEDED", "QUESTION_BUDGET_EXCEEDED", "UNSUPPORTED_CITATION", "PREMATURE_VERDICT"},
        )

    def test_permitted_verdict_requires_action_and_uncertainty(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.DECIDE,
                crux_status=CruxStatus.RESOLVED,
                crux_kind=CruxKind.VALUE,
                preference_known=True,
                evidence_status=EvidenceStatus.SOURCED,
                question_rounds=2,
                max_question_rounds=2,
            )
        )
        findings = audit_response_plan(
            contract,
            ResponsePlan(
                disclosure_level=DisclosureLevel.R7_JUDGMENT_AND_ACTION,
                has_verdict=True,
                has_action=False,
                states_uncertainty=False,
            ),
        )
        self.assertEqual(
            {finding.rule_id for finding in findings},
            {"MISSING_ACTION", "HIDDEN_UNCERTAINTY"},
        )

    def test_audit_rejects_revealing_protected_learner_work(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.LEARN,
                interaction_goal=InteractionGoal.COACH,
                protected_work_ids=("derive-relative-position",),
            )
        )
        findings = audit_response_plan(
            contract,
            ResponsePlan(
                disclosure_level=DisclosureLevel.R3_DISCRIMINATING_QUESTION,
                question_count=1,
                elicited_work_ids=("derive-relative-position",),
                revealed_work_ids=("derive-relative-position",),
            ),
        )
        self.assertIn("OWNERSHIP_LEAK", {item.rule_id for item in findings})

    def test_audit_requires_exactly_one_protected_target(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.LEARN,
                interaction_goal=InteractionGoal.COACH,
                protected_work_ids=("derive-mechanism",),
            )
        )
        missing = audit_response_plan(
            contract,
            ResponsePlan(disclosure_level=DisclosureLevel.R2_SURFACE_DIMENSION),
        )
        self.assertIn(
            "OWNERSHIP_TARGET_NOT_ELICITED", {item.rule_id for item in missing}
        )

        multiple = audit_response_plan(
            contract,
            ResponsePlan(
                disclosure_level=DisclosureLevel.R3_DISCRIMINATING_QUESTION,
                question_count=1,
                elicited_work_ids=("derive-mechanism", "interpret-ablation"),
            ),
        )
        self.assertIn("MULTIPLE_OWNERSHIP_TARGETS", {item.rule_id for item in multiple})

    def test_audit_accepts_scaffold_without_ownership_leak(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.LEARN,
                interaction_goal=InteractionGoal.COACH,
                protected_work_ids=("derive-relative-position",),
            )
        )
        findings = audit_response_plan(
            contract,
            ResponsePlan(
                disclosure_level=DisclosureLevel.R3_DISCRIMINATING_QUESTION,
                question_count=1,
                elicited_work_ids=("derive-relative-position",),
            ),
        )
        self.assertFalse([item for item in findings if item.severity == "error"])


class ProseAuditVoiMcpAndHookTests(unittest.TestCase):
    def test_prose_auditor_catches_leak_sycophancy_and_extra_questions(self) -> None:
        contract = compute_contract(
            TrustedState(
                mode=Mode.LEARN,
                interaction_goal=InteractionGoal.COACH,
                mastery=0.5,
                protected_work_ids=("derive-relative-position",),
            )
        )
        bad = (
            "You're absolutely right! The inner product depends only on relative offset k [src:fake]. "
            "Final verdict: sinusoids enable linear shifts. Does that make sense? What about RoPE?"
        )
        res = audit_draft_text(contract, bad, protected_patterns=["inner product depends only on relative offset"])
        self.assertFalse(res.passed)
        rules = {f.rule_id for f in res.findings}
        self.assertIn("OWNERSHIP_LEAK", rules)
        self.assertIn("QUESTION_BUDGET_EXCEEDED", rules)
        self.assertIn("UNSUPPORTED_CITATION", rules)
        self.assertIn("PREMATURE_VERDICT", rules)
        self.assertIn("SYCOPHANTIC_AGREEMENT", rules)

    def test_bayesian_voi_ranks_decision_flipping_crux_above_low_leverage_test(self) -> None:
        cands = [
            CandidateCrux("theater", "Cosmetic hyperparameter sweep", p_obs_given_true=0.55, p_obs_given_false=0.50, cost=2.0),
            CandidateCrux("decisive", "2x-state capacity matched control", p_obs_given_true=0.92, p_obs_given_false=0.12, cost=1.0),
        ]
        ranked = rank_candidate_cruxes(prior=0.50, decision_threshold=0.70, candidates=cands)
        self.assertEqual(ranked[0].id, "decisive")
        self.assertTrue(ranked[0].can_flip_decision)
        self.assertFalse(ranked[1].can_flip_decision)
        self.assertGreater(ranked[0].evsi, ranked[1].evsi)

    def test_decision_map_renderers(self) -> None:
        spec = {
            "goal": "Does Integral DeltaNet win via integration or 2x state?",
            "mode": "research",
            "ceiling": 6,
            "crux_kind": "causal",
            "crux_question": "Does it beat a 2x-state KDA baseline at matched latency?",
            "leading_position": "Multi-timescale EMA prevents forgetting",
            "leading_weight": 60,
            "strongest_alternative": "2x recurrent state capacity explains gain",
        }
        mmd = render_mermaid_map(spec)
        html_out = render_html_map(spec)
        self.assertIn("flowchart TD", mmd)
        self.assertIn("CONTRACT CEILING: R6", html_out)

    def test_mcp_jsonrpc_dispatch(self) -> None:
        init = handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "crux-supervisor")
        res = handle_rpc({
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "crux_compute_contract", "arguments": {"state": {"mode": "learn", "assessment_lock": True}}},
        })
        self.assertFalse(res["result"]["isError"])
        body = json.loads(res["result"]["content"][0]["text"])
        self.assertEqual(body["ceiling"], 1)

    def test_claude_stop_hook_blocks_violation_and_respects_reentry_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            c_path = Path(tmp) / "active_contract.json"
            c_path.write_text(
                json.dumps({
                    "mode": "learn",
                    "interaction_goal": "coach",
                    "protected_work_ids": ["derive-offset"],
                    "protected_patterns": ["depends only on offset k"],
                }),
                encoding="utf-8",
            )
            blocked = evaluate_stop_event(
                {"last_assistant_message": "It depends only on offset k. Why? Also how?"},
                c_path,
            )
            self.assertIsNotNone(blocked)
            self.assertEqual(blocked["decision"], "block")
            self.assertIn("OWNERSHIP_LEAK", blocked["reason"])

            # Re-entry guard prevents infinite loop
            reentry = evaluate_stop_event(
                {"stop_hook_active": True, "last_assistant_message": "It depends only on offset k."},
                c_path,
            )
            self.assertIsNone(reentry)


if __name__ == "__main__":
    unittest.main()

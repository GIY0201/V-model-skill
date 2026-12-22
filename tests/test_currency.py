# SPDX-License-Identifier: MPL-2.0
"""Schema 4 evidence currency and regression checks using synthetic fixtures."""

from copy import deepcopy
import os
from pathlib import Path
import test_preflight as _preflight_helpers
import tempfile
import unittest
from unittest.mock import patch

from test_management import Example, core, engine, stamp, ui

evaluation = core.load_module("evaluation")
records = core.reader


def pin(a):
    report = a.evaluate()
    a.state["schema"] = 4
    a.state["criteria"] = {
        k: dict(
            basis=a.doc["results"][k]["basis"],
            by="owner",
            at=stamp,
            depends=sorted(a.doc["items"][k].get("refs", [])),
            dependsDigest=report["criteriaDigest"][k],
        )
        for k in a.doc["results"]
    }
    a.capture_bindings()
    return report


class Currency(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vmodel-currency-")
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, VMODEL_HOME=str(Path(self.tmp.name) / "home"))
        self.env.start()
        self.addCleanup(self.env.stop)
        self.a = Example("handover")

    def test_T01_revision_only_keeps_pinned_passes(self):
        a = self.a
        pin(a)
        before = a.evaluate()
        a.doc["rev"] = "r2"
        a.state["designRev"] = "r2"
        after = a.evaluate()
        self.assertEqual(len(after["counts"]["required"]["pass"]), 5)
        self.assertEqual(after["counts"]["required"]["pass"], before["counts"]["required"]["pass"])
        self.assertFalse(after["impact"]["changed"])
        self.assertFalse(after["drift"])

    def test_T02_new_definition_does_not_invent_evidence(self):
        a = self.a
        pin(a)
        a.doc["items"]["V-new"] = dict(text="new", level="unit", refs=["D-01"])
        r = a.evaluate()
        self.assertIn(r["verdicts"]["V-new"]["status"], {"pending", "unknown"})

    def test_T02_blocked_without_prior_judgment_is_forecast_unrun(self):
        a = Example("irrigation")
        k0 = next(iter(a.doc["results"]))
        a.doc["results"][k0]["status"] = "blocked"
        r = a.evaluate()
        self.assertEqual(r["verdicts"][k0]["recorded"], "blocked")
        self.assertEqual(r["forecast"][k0]["group"], "미실행")
        self.assertIn("blocked", r["forecast"][k0]["why"])

    def test_T03_criterion_digest_is_stable_for_same_basis(self):
        a = self.a
        pin(a)
        k = next(iter(a.state["criteria"]))
        self.assertEqual(a.evaluate()["criteriaDigest"][k], a.state["criteria"][k]["dependsDigest"])

    def test_T04_retired_artifact_and_revision_parent_are_historical(self):
        a = self.a
        m = next(k for k in a.doc["items"] if k.startswith("M-"))
        key = next(k for k, e in a.ev.items() if e.get("kind") == "artifact" and e.get("task") == m)
        a.state["tasks"][m]["outputs"] = {"renamed": {}}
        a.state["schema"] = 4
        a.ev[key]["historical"] = True
        a.facts["records"][key]["entry"] = deepcopy(a.ev[key])
        a.state["revision"] = dict(parentRev="r0")
        parsed, notes = records.management(a.render(), a.doc)
        self.assertEqual(parsed["revision"]["parentRev"], "r0")
        self.assertFalse(any("오류" in n for n in notes))
        r = a.evaluate()
        self.assertEqual(r["work"][m]["outputs"], {"renamed": "미확인"})
        b = deepcopy(a)
        b.state["revision"]["parentRev"] = "r9"
        p2, _ = records.management(b.render(), b.doc)
        self.assertNotEqual(parsed["revision"]["parentRev"], p2["revision"]["parentRev"])

    def test_T05_unknown_schema_is_read_only_diagnostic(self):
        a = self.a
        a.state["schema"] = 99
        r = a.evaluate()
        self.assertTrue(r["diagnostics"])
        self.assertFalse(r["completion"]["complete"])

    def test_T06_artifact_scope_filters_bindings_and_warns_outside(self):
        a = self.a
        pin(a)
        k = next(iter(a.state["criteria"]))
        c = a.state["criteria"][k]
        c["artifacts"] = ["M-01/build"]
        rows, kinds, notes = evaluation.binding_rows(
            a.doc, a.state, a.facts, core.impact, a.state["criteria"]
        )
        self.assertEqual(set(rows[k]), {"M-01/build"})
        c["artifacts"] = ["M-01/untracked"]
        rows, kinds, notes = evaluation.binding_rows(
            a.doc, a.state, a.facts, core.impact, a.state["criteria"]
        )
        self.assertGreater(len(rows[k]), 0)
        self.assertTrue(any("산출물 범위가 추적된 출력 밖" in str(x) for x in a.evaluate()["diagnostics"]))
        c["artifacts"] = ["M-01/build"]
        a.facts["outputs"]["M-01/build"] = "2"
        unpinned = next(
            v for v in a.state["criteria"] if a.state["criteria"][v].get("artifacts") != ["M-01/build"]
        )
        self.assertEqual(a.evaluate()["verdicts"][unpinned]["status"], "stale")

    def test_T07_target_identity_is_part_of_observation_identity(self):
        e = dict(kind="observation", refs=["V-01"], target="A", env="lab", basis="r1", case="x")
        self.assertNotEqual(evaluation.identity(e), evaluation.identity(dict(e, target="B")))

    def test_T07_components_and_artifact_unknown_are_distinguished(self):
        a = self.a
        k = next(iter(a.doc["results"]))
        a.doc["items"][k]["target"] = "L-41"
        row = a.facts["records"][a.doc["results"][k]["source"]]
        row["entry"]["target"] = "L-41"
        row["bindings"] = {k: engine.bindings(a.doc, a.state, a.facts, core.impact)[k]}
        sample = row["samples"][k]
        sample["definition"] = engine.fingerprint(a.doc["items"][k], a.facts["rules"][k])
        a.facts["components"] = ["L-41"]
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "pass")
        a.doc["items"][k]["target"] = "L-41-sub"
        row["entry"]["target"] = "L-41-sub"
        a.ev[a.doc["results"][k]["source"]]["target"] = "L-41-sub"
        a.doc["results"][k]["target"] = "L-41-sub"
        a.facts["rules"][k]["basis"] = core.expectation(a.doc, a.doc["items"][k])["basis"]
        row["bindings"] = {k: engine.bindings(a.doc, a.state, a.facts, core.impact)[k]}
        sample["definition"] = engine.fingerprint(a.doc["items"][k], a.facts["rules"][k])
        a.capture_bindings()
        a.facts["components"] = ["L-41-sub"]
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "pass")
        a.facts["components"] = []
        self.assertIn("현 구성에 포함된 대상인지 미확인", str(a.evaluate()["verdicts"][k]))

    def test_T08_reference_order_does_not_change_contract_fingerprint(self):
        a = self.a
        k = "V-01" if "V-01" in a.doc["items"] else next(iter(a.doc["results"]))
        it = a.doc["items"][k]
        rule = a.facts["rules"][k]
        self.assertEqual(
            engine.fingerprint(it, rule),
            engine.fingerprint(dict(it, refs=list(reversed(it.get("refs", [])))), rule),
        )

    def test_T08_policy_change_stales_observation_and_keeps_open_changes(self):
        a = self.a
        pin(a)
        old = a.evaluate()
        policy = next((x for x in a.doc["items"] if x.startswith("R-")), None)
        self.assertIsNotNone(policy)
        a.state["revision"] = dict(parentRev="r0", openChanges=[policy])
        a.doc["items"][policy]["text"] += " 변경"
        for k, criterion in a.state["criteria"].items():
            criterion["dependsDigest"] = old["criteriaDigest"][k]
        report = a.evaluate()
        self.assertTrue(report["drift"])
        self.assertTrue(any(v["status"] == "stale" for v in report["verdicts"].values()))
        parsed, _ = records.management(a.render(), a.doc)
        self.assertEqual(parsed["revision"]["openChanges"], [policy])

    def test_T09_numeric_boundary_rejudges_and_preserves_history(self):
        a = Example()
        k = "V-code"
        rule = a.facts["rules"][k]
        rule.update(measure="time", unit="ms", boundary=dict(op="<=", value=120))
        item = a.doc["items"][k]
        sample = a.facts["records"]["E-V-code"]["samples"][k]
        sample.update(value=105, unit="ms", rule=deepcopy(rule), definition=engine.fingerprint(item, rule))
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "pass")
        rule["boundary"]["value"] = 90
        changed = a.evaluate()
        self.assertEqual(changed["verdicts"][k]["status"], "stale")
        self.assertEqual(changed["forecast"][k]["group"], "수치 재판정 가능")
        review_row = a.add(
            "E-rj",
            "review",
            refs=["E-V-code", k],
            outcome="rejudge",
            summary="측정 재판정",
            **core.expectation(a.doc, item),
        )
        review_row.update(criteria={k: engine.fingerprint(item, rule)}, equivalent=True)
        a.doc["results"][k].update(source="E-rj", status="fail")
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "fail")
        sample.pop("value")
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "stale")
        original = deepcopy(a.doc["results"][k])
        core.adopt(a.doc, k, dict(original, source="E-rj2", status="fail"), {}, [])
        self.assertIn({"id": k, "result": original}, a.doc["history"])

    def test_T10_changing_only_evidence_id_does_not_create_proof(self):
        a = self.a
        k = next(iter(a.doc["results"]))
        a.doc["results"][k]["source"] = "E-new-id"
        self.assertNotEqual(a.evaluate()["verdicts"][k]["status"], "pass")

    def test_T11_intake_digest_changes_with_original_report(self):
        row = {"report": {"pass": True}, "samples": {"V": {"status": "pass"}}}
        self.assertNotEqual(
            evaluation.intake_digest(row), evaluation.intake_digest({**row, "report": {"pass": False}})
        )

    def test_T12_adopt_order_and_correction_provenance(self):
        a = self.a
        k = next(iter(a.doc["results"]))
        old = deepcopy(a.doc["results"][k])
        fail = dict(old, source="E-fail", status="fail")
        skip = dict(old, source="E-skip", status="skipped")
        a.doc["results"][k] = fail
        second = core.adopt(a.doc, k, skip, a.state.get("criteria", {}), [])
        self.assertEqual(second, "history")
        self.assertEqual(a.doc["results"][k]["status"], "fail")
        correction = dict(old, source="E-fix", status="pass")
        outcome = core.adopt(a.doc, k, correction, a.state.get("criteria", {}), ["E-fail"])
        self.assertEqual(outcome, "applied")
        self.assertEqual(a.doc["results"][k]["status"], "pass")
        conflict = dict(old, source="E-unrelated", status="fail")
        self.assertEqual(core.adopt(a.doc, k, conflict, {}, []), "conflict")

    def test_T13_original_observation_remains_available(self):
        a = self.a
        k = next(iter(a.doc["results"]))
        source = a.doc["results"][k]["source"]
        self.assertTrue(a.evaluate()["verdicts"][k]["effective"])
        self.assertIn(source, a.ev)
        missing = core.evaluate(a.doc, raw=a.render(), facts=None)
        self.assertEqual(missing["verdicts"][k]["status"], "stale")
        self.assertTrue(missing["verdicts"][k]["availability"])
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "pass")
        a.doc["results"][k]["status"] = "stale"
        a.doc.setdefault("history", []).append({"id": k, "result": dict(a.doc["results"][k], status="pass")})
        restored = a.evaluate()
        self.assertEqual(restored["verdicts"][k]["recoverable"], "pass")
        self.assertEqual(restored["forecast"][k]["group"], "유지 가능")

    def test_T14_identity_ignores_run_retry_counter(self):
        e = dict(kind="observation", refs=["V-01"], target="T", env="sim", basis="r1", case="c", run="1")
        self.assertEqual(evaluation.identity(e), evaluation.identity(dict(e, run="2")))

    def test_T15_dashboard_matches_report_without_writing(self):
        a = self.a
        path = a.write(Path(self.tmp.name))
        facts_path = Path(self.tmp.name) / "facts.json"
        before_doc, before_facts = path.read_bytes(), facts_path.read_bytes()
        direct = a.evaluate()
        shown = ui.snapshot(path, facts_path)
        self.assertEqual(
            {k: v["display"] for k, v in direct["verdicts"].items()},
            {k: v["display"] for k, v in shown["verdicts"].items()},
        )
        self.assertEqual(direct["counts"], shown["counts"])
        self.assertEqual(direct["next"], shown["next"])
        self.assertEqual(path.read_bytes(), before_doc)
        self.assertEqual(facts_path.read_bytes(), before_facts)

    def test_T16_partial_parse_reports_degradation(self):
        a = self.a
        raw = a.render().replace('"schema": 3', '"schema": [', 1)
        parsed = records.parse(raw, a.doc, partial=True)
        self.assertTrue(any("읽기 제한" in note for note in parsed[1]))

    def test_T17_group_constants_are_seven_named_groups(self):
        self.assertEqual(len(evaluation.GROUPS), 7)

    def test_T18_blocked_tasks_returns_collection(self):
        progress = core.load_module("progress")
        doc = {
            "items": {
                "M-one": {"refs": ["D-one"]},
                "M-two": {"refs": ["D-two"]},
                "D-one": {"refs": []},
                "D-two": {"refs": []},
            }
        }
        config = {
            "attempts": {"a": {"task": "M-one", "phase": "running"}},
            "scope": {"M-one/build": ["/tmp/shared"], "M-two/build": ["/tmp/shared"]},
        }
        self.assertEqual(progress.blocked_tasks(config, doc), ["M-one", "M-two"])
        config["scope"]["M-two/build"] = ["/tmp/other"]
        self.assertEqual(progress.blocked_tasks(config, doc), ["M-one"])

    def test_T19_management_schema_four_round_trip(self):
        a = self.a
        pin(a)
        parsed, _ = records.management(a.render(), a.doc)
        self.assertEqual(parsed["schema"], 4)
        self.assertEqual(set(parsed["criteria"]), set(a.state["criteria"]))

    def test_T20_no_completion_without_required_evidence(self):
        a = self.a
        k = next(iter(a.doc["results"]))
        a.doc["results"][k]["status"] = "fail"
        failed = a.evaluate(completion=True)
        self.assertFalse(failed["completion"]["complete"])
        a = Example()
        a.release()
        a.state["schema"] = 4
        a.doc["items"]["H-test"] = dict(
            text="risk", refs=["D-01"], open=False, cause="x", effect="y", control="stop", residual="none"
        )
        vk = next(v for v in a.doc["results"] if v.startswith("V-"))
        a.doc["items"][vk]["refs"].append("H-test")
        riskless = a.evaluate(completion=True)
        self.assertFalse(riskless["completion"]["complete"])
        self.assertTrue(any("위험 종료 근거 미확인" in e for e in riskless["errors"]))
        self.assertTrue(any("종료 근거 미확인" in x for x in riskless["completion"]["reasons"]))
        a = Example()
        a.release()
        del a.ev["E-sign"]
        del a.facts["records"]["E-sign"]
        unaccepted = a.evaluate(completion=True)
        self.assertFalse(unaccepted["completion"]["complete"])
        self.assertNotIn(unaccepted["acceptance"], ("수락", "면제 확인"))
        accepted = Example()
        accepted.release()
        self.assertTrue(accepted.evaluate(completion=True)["completion"]["complete"])


class ExecutionCurrency(unittest.TestCase):
    """Real progress.py child processes with Candidate's temporary proof store."""

    def setUp(self):
        _preflight_helpers.Candidate.setUp(self)

    call = _preflight_helpers.Candidate.call
    connect = _preflight_helpers.Candidate.connect
    step = _preflight_helpers.Candidate.step

    def test_T16_pause_survives_unreadable_record_and_blocks_restart(self):
        self.connect()
        self.step("j", "M-01", "reserved")
        self.record.write_text(
            self.record.read_text(encoding="utf-8").replace("|---", "|x--", 1), encoding="utf-8"
        )
        readable_pause = self.call("pause")
        self.assertTrue(readable_pause["stopRequested"])
        self.assertFalse(readable_pause["stopConfirmed"])
        self.assertEqual(readable_pause["documentUnreadable"], "")
        denied = self.step("later", "M-01", "running", ok=False)
        self.assertFalse(denied.get("permit", False))
        raw = self.record.read_text(encoding="utf-8").replace('"items": {', '"items": [', 1)
        self.record.write_text(raw, encoding="utf-8")
        unreadable_pause = self.call("pause")
        self.assertTrue(unreadable_pause["documentUnreadable"])
        self.assertTrue(unreadable_pause["stopRequested"])
        self.assertFalse(unreadable_pause["stopConfirmed"])

    def test_T17_partial_effect_needs_explicit_reconciliation(self):
        self.connect()
        self.step("partial-run", "M-01", "running")
        self.step("partial-run", "M-01", "settled", effect="partial", stopped=True, queueEmpty=True)
        self.step("retry", "M-01", "reserved", ok=False)
        self.step("bad-reconcile", "M-01", "reserved", ok=False, reconciles=["not-an-attempt"])
        proof = self.step("reconciled", "M-01", "reserved", reconciles=["partial-run"])
        self.assertEqual(proof["phase"], "reserved")
        self.assertEqual(len(proof["residual"]), 1)
        resumed = self.step("reconciled", "M-01", "running", reconciles=["partial-run"])
        self.assertTrue(resumed["permit"])
        self.assertEqual(resumed["residual"], [])

    def test_T18_same_external_effect_blocks_disjoint_task(self):
        self.connect()
        first = self.step("effect-a", "M-01", "running", effects="shared-external-operation")
        self.assertTrue(first["permit"])
        second = self.step("effect-b", "M-local", "running", ok=False, effects="shared-external-operation")
        self.assertIn("같은 외부 효과 실행·잔여 대조 필요", second["error"])

    def test_T19_example_and_target_mismatch_never_permit(self):
        # Keep Candidate's fixture synthesis but connect without changing its example marker.
        extra = _preflight_helpers.extra
        extra(self.a, "local")
        extra(self.a, "queue")
        self.a.doc["results"] = {}
        self.a.write(self.root)
        self.store.write_text("{}")
        self.call("connect", "--facts", "facts.json", "--control", "proof.json", "--exclusive")
        self.pause_id = None
        self.receipts = {}
        denied = self.step("virtual", "M-01", "running", ok=False)
        self.assertIn("예시·가상 자료로 실제 착수 불가", denied["error"])

        fresh = tempfile.TemporaryDirectory(prefix="vmodel-target-mismatch-")
        self.addCleanup(fresh.cleanup)
        self.root = Path(fresh.name).resolve()
        self.store = self.root / "proof.json"
        a = Example("handover").as_real()
        a.facts["target"] = "L-other"
        a.facts.update(outputs={}, reviewed=True, example=False)
        self.a = a
        extra(self.a, "local")
        extra(self.a, "queue")
        self.a.doc["results"] = {}
        self.record = self.a.write(self.root)
        self.store.write_text("{}")
        self.call("connect", "--facts", "facts.json", "--control", "proof.json", "--exclusive")
        self.pause_id = None
        self.receipts = {}
        denied = self.step("wrong-target", "M-01", "running", ok=False)
        self.assertIn("원자료 대상 불일치 · 실제 허가 없음", denied["error"])

    def test_T19_control_is_required_and_proof_is_single_use(self):
        extra = _preflight_helpers.extra
        extra(self.a, "local")
        extra(self.a, "queue")
        self.a.doc["results"] = {}
        self.a.as_real()
        self.a.facts.update(outputs={}, reviewed=True, example=False)
        self.a.write(self.root)
        self.store.write_text("{}")
        self.call("connect", "--facts", "facts.json", "--exclusive")
        self.pause_id = None
        self.receipts = {}
        no_control = self.step("no-control", "M-01", "running")
        self.assertFalse(no_control.get("permit", False))

        fresh = tempfile.TemporaryDirectory(prefix="vmodel-control-proof-")
        self.addCleanup(fresh.cleanup)
        self.root = Path(fresh.name).resolve()
        self.store = self.root / "proof.json"
        a = Example("handover").as_real()
        self.a = a
        extra(a, "local")
        extra(a, "queue")
        a.doc["results"] = {}
        a.facts.update(outputs={}, reviewed=True, example=False)
        self.record = a.write(self.root)
        self.store.write_text("{}")
        self.call("connect", "--facts", "facts.json", "--control", "proof.json", "--exclusive")
        self.pause_id = None
        self.receipts = {}
        permitted = self.step("once", "M-01", "running")
        self.assertTrue(permitted["permit"])
        # Replaying the same proof ID must fail even when the event name differs.
        replay = self.call(
            "attempt", "--phase", "running", "--proof", "1", "--ref", "M-01", "--event", "replay", ok=False
        )
        self.assertIn("이미 사용한 확인 ID", replay["error"])

    def test_T16_deleted_record_stopping_uses_prior_attempt_and_revision(self):
        import json

        self.connect()
        event = "delete-stop"
        started = self.step(event, "M-01", "running")
        self.record.unlink()
        paused = self.call("pause")
        self.assertTrue(paused["documentUnreadable"])
        self.assertIn(event, paused["stopRequested"])

        self.receipts["stop-no-ref"] = dict(
            project=self.a.doc["project"],
            rev="r1",
            target="L-41",
            by="fixture",
            authorized=True,
            documentHash=started["start"]["documentHash"],
            pauseId=paused["pauseId"],
            action="구현",
            effects="effect-M-01",
            environment="sandbox",
            exclusive=True,
            runner="fixture",
            request="req-delete-stop",
            event=event,
            task="M-01",
            phase="stopping",
            mode="step",
            scope=["M-01"],
        )
        self.store.write_text(json.dumps(self.receipts), encoding="utf-8")
        stopped = self.call("attempt", "--phase", "stopping", "--event", event, "--proof", "stop-no-ref")
        self.assertEqual(stopped["phase"], "stopping")

        self.a.doc["rev"] = "r2"
        self.a.state["designRev"] = "r2"
        self.record = self.a.write(self.root)
        settled = self.step(event, "M-01", "stopped", stopped=True, queueEmpty=True)
        self.assertEqual(settled["phase"], "stopped")

        self.receipts["wrong-rev"] = dict(
            project=self.a.doc["project"],
            rev="r2",
            target="L-41",
            by="fixture",
            authorized=True,
            documentHash="current",
            pauseId=paused["pauseId"],
            action="구현",
            effects="effect-M-01",
            environment="sandbox",
            exclusive=True,
            runner="fixture",
            request="req-delete-stop",
            event=event,
            task="M-01",
            phase="settled",
            mode="step",
            scope=["M-01"],
            stopped=True,
            queueEmpty=True,
        )
        self.store.write_text(json.dumps(self.receipts), encoding="utf-8")
        wrong = self.call("attempt", "--phase", "settled", "--event", event, "--proof", "wrong-rev", ok=False)
        self.assertIn("확인 범위·권한·담당 불일치", wrong["error"])
        self.step(event, "M-01", "settled", stopped=True, queueEmpty=True, effect="none")

    def test_T16_retired_task_still_accepts_stopping_intent(self):
        self.connect()
        event = "retired-task-stop"
        self.step(event, "M-local", "running")
        self.a.doc["retired"] = ["M-local", "V-local", "D-local"]
        for k in self.a.doc["retired"]:
            del self.a.doc["items"][k]
        del self.a.state["tasks"]["M-local"]
        self.a.write(self.root)
        self.assertFalse(self.a.evaluate()["errors"])
        stopped = self.call("attempt", "--phase", "stopping", "--event", event)
        self.assertEqual(stopped["phase"], "stopping")
        self.assertEqual(stopped["documentUnreadable"], "")
        self.step(event, "M-local", "stopped", stopped=True, queueEmpty=True)
        done = self.step(event, "M-local", "settled", stopped=True, queueEmpty=True, effect="none")
        self.assertTrue(done["stopConfirmed"])

    def test_T17_residual_survives_reconnect_and_independent_work_runs(self):
        self.connect()
        self.step("partial-task", "M-01", "running", effects="partial-effect-M-01")
        self.step(
            "partial-task",
            "M-01",
            "settled",
            effect="partial",
            stopped=True,
            queueEmpty=True,
            effects="partial-effect-M-01",
        )
        duplicate = self.step(
            "duplicate-effect", "M-local", "running", ok=False, effects="partial-effect-M-01"
        )
        self.assertIn("같은 외부 효과", duplicate["error"])
        independent = self.step(
            "independent-task", "M-local", "running", effects="independent-effect-M-local"
        )
        self.assertTrue(independent["permit"])
        self.step(
            "independent-task",
            "M-local",
            "settled",
            effect="applied",
            stopped=True,
            queueEmpty=True,
            effects="independent-effect-M-local",
        )
        before = self.call("status")
        self.assertEqual([r["attempt"] for r in before["residual"]], ["partial-task"])
        self.call("disconnect")
        self.call("connect", "--facts", "facts.json", "--control", "proof.json", "--exclusive")
        after = self.call("status")
        self.assertEqual([r["attempt"] for r in after["residual"]], ["partial-task"])
        wrong_task = self.step(
            "wrong-task-reconcile", "M-local", "reserved", ok=False, reconciles=["partial-task"]
        )
        self.assertIn("정산 대상 시도 ID 확인", wrong_task["error"])

    def test_T19_control_without_facts_rejects_running(self):
        extra = _preflight_helpers.extra
        extra(self.a, "local")
        extra(self.a, "queue")
        self.a.doc["results"] = {}
        self.a.as_real()
        self.a.facts.update(outputs={}, reviewed=True, example=False)
        self.a.write(self.root)
        self.store.write_text("{}")
        self.call("connect", "--control", "proof.json", "--exclusive")
        self.pause_id = None
        self.receipts = {}
        denied = self.step("missing-facts", "M-01", "running", ok=False)
        self.assertIn("원자료", denied["error"])


class LegacyFirstObservation(unittest.TestCase):
    """Schema 3 first observations when a verification case is introduced."""

    def fixture(self, result_status="pass", *, invalid=None, prior_case=False, prior_result=False):
        a = Example("handover")
        key = "V-01"
        old_source = a.doc["results"].pop(key)["source"]
        a.ev.pop(old_source)
        a.facts["records"].pop(old_source)
        before = deepcopy(a)
        item = a.doc["items"][key]
        item.update(case="Order#first", basis=a.doc["rev"])
        rule = a.facts["rules"][key]
        rule["case"] = item["case"]
        want = core.expectation(a.doc, item)
        source = "E-first"
        row = a.add(
            source, "observation", refs=[key], method=rule["allowedMethods"][0],
            summary="first mapped case observation", case=item["case"], run="ci/2/1", **want,
        )
        row["bindings"] = {key: engine.bindings(a.doc, a.state, a.facts, core.impact)[key]}
        sample = dict(status=result_status, case=item["case"], run="ci/2/1", rule=deepcopy(rule))
        sample["definition"] = engine.fingerprint(item, rule)
        row["samples"] = {key: sample}
        a.doc["results"][key] = dict(source=source, status=result_status, **want)
        if prior_case:
            # Keep the old ID exclusively in the previous document. The current
            # snapshot alone must look valid, with no duplicate-run conflict.
            before.ev["E-old-case"] = dict(row["entry"], source="fixture/E-old-case")
            if prior_result:
                before.doc["results"][key] = dict(a.doc["results"][key], source="E-old-case")
        if invalid == "missing-sample":
            row["samples"] = {}
        elif invalid == "missing-definition":
            sample.pop("definition")
        elif invalid == "wrong-case":
            sample["case"] = "Order#other"
        elif invalid == "wrong-entry-case":
            row["entry"]["case"] = a.ev[source]["case"] = "Order#other"
        elif invalid == "wrong-binding":
            row["bindings"][key] = "earlier-build"
        elif invalid == "unauthorized":
            row["authorized"] = False
        elif invalid == "missing":
            del a.facts["records"][source]
        return a, key, before.doc, before.render()

    def test_schema3_valid_new_case_first_pass_is_effective(self):
        a, key, old, old_raw = self.fixture("pass")
        report = a.evaluate(old=old, old_raw=old_raw)
        self.assertEqual(report["verdicts"][key]["status"], "pass")
        self.assertIn(key, report["counts"]["required"]["pass"])

    def test_schema3_valid_first_failure_stays_fail_without_pass_credit(self):
        a, key, old, old_raw = self.fixture("fail")
        report = a.evaluate(old=old, old_raw=old_raw)
        self.assertEqual(report["verdicts"][key]["status"], "fail")
        self.assertNotIn(key, report["counts"]["required"]["pass"])

    def test_schema3_bad_or_missing_first_observation_has_zero_valid_passes(self):
        for invalid in (
            "missing-sample", "missing-definition", "wrong-case", "wrong-entry-case",
            "wrong-binding", "unauthorized", "missing",
        ):
            with self.subTest(invalid=invalid):
                a, key, old, old_raw = self.fixture("pass", invalid=invalid)
                report = a.evaluate(old=old, old_raw=old_raw)
                self.assertNotEqual(report["verdicts"][key]["status"], "pass")
                self.assertNotIn(key, report["counts"]["required"]["pass"])

    def test_first_observation_requires_previous_ledger_and_no_pending_change(self):
        a, key, old, old_raw = self.fixture()
        for args in (dict(), dict(old_raw=old_raw, changed=[key]),
                     dict(old_raw=old_raw.replace('"schema": 3', '"schema": ['))):
            with self.subTest(inputs=tuple(args)):
                self.assertFalse(a.evaluate(old=old, **args)["verdicts"][key]["effective"])
        a.doc["history"] = [dict(id=key, result=deepcopy(a.doc["results"][key]))]
        self.assertFalse(a.evaluate(old=old, old_raw=old_raw)["verdicts"][key]["effective"])

    def test_renamed_old_observation_does_not_release_changed_case(self):
        a, key, old, old_raw = self.fixture(prior_case=True, prior_result=True)
        self.assertTrue(a.evaluate()["verdicts"][key]["effective"])
        report = a.evaluate(old=old, old_raw=old_raw)
        self.assertNotEqual(report["verdicts"][key]["status"], "pass")
        self.assertNotIn(key, report["counts"]["required"]["pass"])

    def test_old_run_case_without_old_result_still_cannot_be_replayed_as_new(self):
        a, key, old, old_raw = self.fixture(prior_case=True)
        self.assertTrue(a.evaluate()["verdicts"][key]["effective"])
        report = a.evaluate(old=old, old_raw=old_raw)
        self.assertNotEqual(report["verdicts"][key]["status"], "pass")
        self.assertNotIn(key, report["counts"]["required"]["pass"])


class Recheck(unittest.TestCase):
    """Focused rechecks for artifacts, first-output watches, and legacy residuals."""

    def setUp(self):
        _preflight_helpers.Candidate.setUp(self)

    call = _preflight_helpers.Candidate.call
    connect = _preflight_helpers.Candidate.connect
    step = _preflight_helpers.Candidate.step

    def block_start(self, source):
        a = self.a
        _preflight_helpers.extra(a, "local")
        condition = dict(
            text="artifact required", release="ready", blocks=[dict(id="M-local", phase="start")],
            owner="owner",
        )
        a.state["conditions"] = {"B-art": condition}
        a.facts["records"][source]["releases"] = {"B-art": engine.digest(condition)}
        condition["resolvedBy"] = source
        self.assertEqual(a.state["schema"], 3)

    def test_recheck_2_legacy_artifact_mismatch_keeps_B_blocked(self):
        a = self.a
        self.block_start("E-M-01build")
        a.facts["outputs"]["M-01/build"] = "new-build"
        blocked = a.evaluate()
        self.assertFalse(blocked["errors"])
        self.assertEqual(blocked["conditions"][0]["resolution"], "확인 대기")
        self.assertEqual(blocked["work"]["M-local"]["status"], "차단")
        self.assertNotIn("M-local", [job["id"] for job in blocked["next"]])

        a.facts["outputs"]["M-01/build"] = a.ev["E-M-01build"]["identity"]
        released = a.evaluate()
        self.assertFalse(released["errors"])
        self.assertEqual(released["conditions"][0]["resolution"], "해제 확인")
        self.assertEqual(released["work"]["M-local"]["status"], "착수 가능")
        self.assertIn("M-local", [job["id"] for job in released["next"]])

    def test_recheck_6_schema3_retired_artifact_is_read_but_does_not_release_B(self):
        a = self.a
        a.doc["retired"] = ["M-old"]
        a.add("E-old-art", "artifact", task="M-old", output="bin", identity="old", target="L-41")
        # The obsolete identity can still be present in the export.
        a.facts["outputs"]["M-old/bin"] = "old"
        self.block_start("E-old-art")
        doc, raw, _ = core.read_record(a.write(self.root))
        self.assertNotIn("M-old", doc["items"])
        self.assertIn("E-old-art", records.parse(raw, doc)[0]["evidence"])
        report = core.evaluate(doc, raw=raw, facts=a.facts)
        self.assertFalse(report["errors"])
        self.assertFalse(report["context"]["degraded"])
        self.assertEqual(report["conditions"][0]["resolution"], "확인 대기")
        self.assertEqual(report["work"]["M-local"]["status"], "차단")

    def test_recheck_3_first_output_watch_baseline_none_vs_deleted_or_built(self):
        watch = "out/local.bin"

        def prepare(name, *, existing_file=False, built=False):
            root = self.root / name
            root.mkdir()
            a = Example("handover").as_real()
            _preflight_helpers.extra(a, "local")
            a.doc["results"] = {}
            a.state["tasks"]["M-local"]["outputs"]["out"]["watch"] = [watch]
            a.facts.update(outputs={}, reviewed=True, example=False)
            if built:
                a.facts["outputs"]["M-local/out"] = "built-id"
            if existing_file:
                (root / watch).parent.mkdir()
                (root / watch).write_bytes(b"before")
            self.a, self.record, self.store = a, a.write(root), root / "proof.json"
            self.store.write_text("{}", encoding="utf-8")
            self.receipts = {}
            self.pause_id = None
            self.call("connect", "--facts", "facts.json", "--control", "proof.json", "--exclusive", "--allow", watch)
            return root / watch

        prepare("first")
        self.assertTrue(self.step("first-output", "M-local", "running")["permit"])

        prepare("deleted", existing_file=True).unlink()
        deleted = self.step("deleted-existing", "M-local", "running", ok=False)
        self.assertIn("미반영 변경 대조 필요", deleted["error"])
        self.call("sync")
        after_sync = self.step("deleted-synced", "M-local", "running", ok=False)
        self.assertIn("감시 파일 누락", after_sync["error"])

        prepare("built", built=True)
        built_missing = self.step("built-missing", "M-local", "running", ok=False)
        self.assertIn("감시 파일 누락", built_missing["error"])

    def test_recheck_4_legacy_residual_requires_consumed_original_receipt(self):
        import json

        self.connect()
        self.step("legacy-partial", "M-01", "running", effects="residual-effect")
        self.step("legacy-partial", "M-01", "settled", effect="partial", stopped=True,
                  queueEmpty=True, effects="residual-effect")
        config_path = _preflight_helpers.progress.local(self.record) / "connection.json"
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        cfg["attempts"]["legacy-partial"].pop("start")
        for name in ("target", "environment", "action"):
            del cfg["residual"]["legacy-partial"][name]
        config_path.write_text(json.dumps(cfg), encoding="utf-8")

        scope = dict(reconciles=["legacy-partial"], effects="residual-effect")
        original = self.receipts["1"]["by"]
        self.receipts["1"]["by"] = "changed"
        denied = self.step("reconcile-tampered", "M-01", "reserved", ok=False, **scope)
        self.assertIn("정산 대상 시도 ID 확인", denied["error"])
        self.assertEqual(json.loads(config_path.read_text(encoding="utf-8")), cfg)

        self.receipts["1"]["by"] = original
        reserved = self.step("reconcile-legacy", "M-01", "reserved", **scope)
        self.assertEqual(reserved["residual"][0]["attempt"], "legacy-partial")
        running = self.step("reconcile-legacy", "M-01", "running", **scope)
        self.assertTrue(running["permit"])
        self.assertEqual(running["residual"], [])


if __name__ == "__main__":
    unittest.main()

# SPDX-License-Identifier: MPL-2.0
"""Cross-check original evidence, reader agreement and the two collection paths."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_currency import pin
from test_management import Example, SCRIPTS, core, engine, ui

progress = core.load_module("progress")


class EvidenceRegression(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.facts = self.root / "facts.json"
        env = patch.dict(os.environ, VMODEL_HOME=str(self.root / "state"))
        env.start()
        self.addCleanup(env.stop)
        self.a = Example("handover")

    def cli(self, path, *args, code=0):
        command = [
            sys.executable,
            "-IB",
            str(SCRIPTS / "check_design.py"),
            str(path),
            "--json",
            "--facts",
            str(self.facts),
            *map(str, args),
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, code, (result.stdout + result.stderr)[-700:])
        return json.loads(result.stdout)

    def report(self, row, result=""):
        entry = row["entry"]
        props = dict(
            project=self.a.doc["project"],
            **{k: entry[k] for k in ("target", "basis", "env", "run", "method")},
        )
        raw = (
            '<testsuite tests="1"><properties>'
            + "".join(f'<property name="{k}" value="{v}"/>' for k, v in props.items())
            + f'</properties><testcase classname="Order" name="version">{result}</testcase></testsuite>'
        )
        path = self.root / "run.xml"
        path.write_bytes(raw.encode())
        row["report"] = "sha256:" + hashlib.sha256(raw.encode()).hexdigest()
        return path

    def test_T01_T02_synthetic_91_plus_7_then_10(self):
        a = self.a
        for i in range(86):
            k = f"V-check-{i}"
            it = a.doc["items"][k] = dict(text=f"check {i}", refs=["D-01", "M-01"], level="unit")
            rule = a.facts["rules"][k] = dict(
                project=a.doc["project"],
                verification=k,
                basis="r1",
                level="unit",
                allowedMethods=["simulation"],
                expected=it["text"],
            )
            row = a.add(
                "E-" + k,
                "observation",
                method="simulation",
                summary=k,
                refs=[k],
                **core.expectation(a.doc, it),
            )
            row["samples"] = {k: dict(status="pass", definition=engine.fingerprint(it, rule))}
            a.doc["results"][k] = dict(a.doc["results"]["V-05"], source="E-" + k)
        for i in range(11):
            key = f"H-risk-{i}"
            a.doc["items"][key] = dict(
                text=key,
                refs=["D-01"],
                open=True,
                cause="late",
                effect="lost",
                control="hold",
                residual="open",
            )
            a.doc["items"][f"V-check-{i}"]["refs"].append(key)
            k = f"V-check-{i}"
            a.facts["records"]["E-" + k]["samples"][k]["definition"] = engine.fingerprint(
                a.doc["items"][k], a.facts["rules"][k]
            )
        pin(a)
        for i in range(7):
            a.doc["items"][f"V-pending-{i}"] = dict(text="not yet", refs=["D-01"], level="unit")
        baseline = deepcopy(a.doc)
        before = a.render()
        original = deepcopy(a.facts["records"])
        a.doc["rev"] = a.state["designRev"] = "r2"
        path = a.write(self.root)
        after = self.cli(path)
        self.assertEqual(len(after["verdicts"]), 98)
        self.assertEqual(len(after["counts"]["required"]["pass"]), 91)
        self.assertNotEqual(after["acceptance"], "수락")
        self.assertEqual(after["impact"]["changed"], [])
        for i in range(10):
            a.doc["items"][f"V-pending-{i}"] = dict(text="revised", refs=["D-01"], level="unit")
        a.doc["items"]["R-01"]["text"] += " policy change"
        report = a.evaluate(old=baseline, old_raw=before)
        self.assertEqual(len(report["verdicts"]), 101)
        self.assertEqual(len(report["counts"]["required"]["pending"]), 10)
        self.assertEqual(len(report["risks"]), 11)
        self.assertIn("D-02", report["reviewCandidates"])
        self.assertTrue(
            all(
                v["reasons"] and not v["effective"]
                for v in report["verdicts"].values()
                if v["recorded"] == "pass"
            )
        )
        self.assertEqual(original, a.facts["records"])
        self.assertEqual(a.doc["results"], baseline["results"])

    def test_T03_legacy_definition_preserved_only_with_review(self):
        a = self.a
        key = "V-05"
        item = a.doc["items"][key]
        original = a.facts["records"]["E-V-05"]
        sample = original["samples"][key]
        rule = a.facts["rules"][key]
        sample.update(item=deepcopy(item), rule=deepcopy(rule))
        self.assertNotIn("basis", sample["item"])
        frozen = deepcopy(original)
        item["basis"] = "r1"
        self.assertFalse(a.evaluate()["verdicts"][key]["effective"])
        a.state["schema"] = 4
        current = engine.bindings(a.doc, a.state, a.facts, core.impact)
        review = a.add(
            "E-review",
            "review",
            refs=[key, "E-V-05"],
            summary="retained original item",
            difference="inherited basis made explicit",
            reviewedContracts=item["refs"],
            outcome="reuse",
            **core.expectation(a.doc, item),
        )
        review.update(
            criteria={key: engine.fingerprint(item, rule)},
            equivalent=True,
            bindings={key: current[key]},
            originalBindings=deepcopy(original["bindings"]),
        )
        a.doc["results"][key]["source"] = "E-review"
        self.assertTrue(a.evaluate()["verdicts"][key]["effective"])
        self.assertEqual(original, frozen)
        sample.pop("item")
        self.assertFalse(a.evaluate()["verdicts"][key]["effective"])

    def test_T04_parent_hash_and_historical_artifact(self):
        a = self.a
        pin(a)
        old = deepcopy(a.doc)
        raw = a.render()
        a.state["revision"] = dict(parentRev="r1", parent=hashlib.sha256(raw.encode()).hexdigest())
        self.assertFalse(a.evaluate(old=old, old_raw=raw)["errors"])
        self.assertTrue(a.evaluate(old=old, old_raw=raw + " ")["context"]["degraded"])
        key = "E-M-01build"
        a.ev[key]["historical"] = a.facts["records"][key]["entry"]["historical"] = True
        self.assertEqual(a.evaluate()["work"]["M-01"]["outputs"]["build"], "미확인")
        del a.state["tasks"]["M-01"]["outputs"]["build"]
        a.state["tasks"]["M-01"]["outputs"]["new"] = {}
        self.assertFalse(a.evaluate()["context"]["degraded"])
        self.assertIn(key, a.ev)

    def test_T05_T13_T15_read_only_and_restored_copy(self):
        a = self.a
        xml = self.report(a.facts["records"]["E-V-05"])
        draft = self.root / "copy.md"
        for schema in (1, 2, 99):
            a.state["schema"] = schema
            path = a.write(self.root)
            frozen = path.read_bytes()
            self.cli(path, "--junit", xml, "--save-as", draft, code=2)
            self.assertFalse(draft.exists())
            self.assertEqual(path.read_bytes(), frozen)
        a.state["schema"] = 3
        held = a.facts["records"].pop("E-V-01")
        path = a.write(self.root)
        frozen = path.read_bytes()
        report = self.cli(path, "--junit", xml, "--save-as", draft)
        self.assertTrue(report["verdicts"]["V-01"]["availability"])
        self.assertEqual(core.read_record(draft)[0]["results"], a.doc["results"])
        a.facts["records"]["E-V-01"] = held
        self.facts.write_text(json.dumps(a.facts), encoding="utf-8")
        self.assertEqual(len(self.cli(draft)["counts"]["required"]["pass"]), 5)
        reopened = self.cli(draft, "--final", code=1)
        self.assertEqual(reopened["errors"], ["행동 검증 계획 필요"])
        self.assertFalse(reopened["completion"]["complete"])
        self.assertEqual(len(reopened["counts"]["required"]["pass"]), 5)
        shown = ui.snapshot(draft, self.facts)
        for key in ("verdicts", "counts", "forecast", "next", "verification", "completion"):
            self.assertEqual(reopened[key], shown[key])
        self.assertEqual(path.read_bytes(), frozen)

    def test_T06_T07_five_outputs_and_component(self):
        a = self.a
        k = "V-05"
        for i in range(3):
            a.state["tasks"]["M-02"]["outputs"][f"extra-{i}"] = {}
            a.facts["outputs"][f"M-02/extra-{i}"] = "1"
        item = a.doc["items"][k]
        item["target"] = "piece-1"
        a.facts["components"] = ["piece-1"]
        row = a.facts["records"]["E-V-05"]
        a.ev["E-V-05"]["target"] = row["entry"]["target"] = a.doc["results"][k]["target"] = "piece-1"
        row["samples"][k]["definition"] = engine.fingerprint(item, a.facts["rules"][k])
        pin(a)
        self.assertEqual(len(engine.binding_rows(a.doc, a.state, a.facts, core.impact)[0][k]), 5)
        a.state["criteria"][k]["artifacts"] = ["M-01/build"]
        self.assertFalse(a.evaluate()["verdicts"][k]["effective"])
        a.capture_bindings()
        a.facts["outputs"]["M-02/extra-2"] = "2"
        report = a.evaluate(changed=["M-02"])
        self.assertTrue(report["verdicts"][k]["effective"])
        self.assertFalse(report["verdicts"]["V-04"]["effective"])
        self.assertIn("V-04", report["impact"]["affected"])
        a.doc["target"] = a.facts["target"] = "L-42"
        self.assertTrue(a.evaluate()["verdicts"][k]["effective"])
        a.facts["components"] = []
        self.assertFalse(a.evaluate()["verdicts"][k]["effective"])
        a.facts["components"] = ["piece-1"]
        a.doc["env"] = "changed"
        self.assertFalse(a.evaluate()["verdicts"][k]["effective"])

    def test_T07_unknown_empty_and_exempt(self):
        a = self.a
        a.state["tasks"] = {}
        for k in list(a.ev):
            if a.ev[k]["kind"] == "artifact":
                del a.ev[k]
        pin(a)
        self.assertFalse(any(v["effective"] for v in a.evaluate()["verdicts"].values()))
        a.state["criteria"]["V-01"].update(artifacts="none", note="approved inspection of written procedure")
        a.capture_bindings()
        self.assertTrue(a.evaluate()["verdicts"]["V-01"]["effective"])
        self.assertIsNone(a.facts["records"]["E-V-02"]["bindings"]["V-02"])

    def test_T08_policy_and_interface_forged_current_pin(self):
        a = self.a
        signal = dict(payload="length", unit="mm", onFailure="stop", **{"from": "D-02"})
        a.state["architecture"] = {"flows": {"I-01": [signal, dict(signal, **{"from": "D-01"})]}}
        pin(a)
        old = deepcopy(a.doc)
        raw = a.render()
        a.doc["items"]["V-02"]["refs"].reverse()
        a.doc["items"]["V-02"]["need"] = "proposed"
        self.assertFalse(a.evaluate(old=old, old_raw=raw, final=True)["errors"])
        for target, field in ((signal, "unit"), (signal, "onFailure"), (a.doc["items"]["R-01"], "text")):
            saved = target[field]
            target[field] = "changed"
            a.state["criteria"]["V-02"]["depends"] = ["M-02"]
            for key, c in a.state["criteria"].items():
                c["dependsDigest"] = a.evaluate()["criteriaDigest"][key]
            for r in (a.evaluate(), a.evaluate(old=old, old_raw=raw)):
                self.assertFalse(r["verdicts"]["V-05"]["effective"])
                self.assertFalse(r["verdicts"]["V-02"]["effective"])
            target[field] = saved

    def test_T08_legacy_first_case_is_diagnostic_and_respects_peer_changes(self):
        a = self.a
        before = deepcopy(a)
        key = "V-05"
        del before.doc["results"][key], before.ev["E-V-05"], before.doc["items"][key]["case"]
        raw = before.render()
        report = a.evaluate(old=before.doc, old_raw=raw)
        self.assertTrue(report["verdicts"][key]["effective"])
        self.assertTrue(any(key in note and "첫 관측" in note for note in report["diagnostics"]))
        before.doc["items"]["D-02"]["text"] += " previous"
        report = a.evaluate(old=before.doc, old_raw=before.render())
        self.assertFalse(report["verdicts"][key]["effective"])

    def test_T08_peer_contract_change_outlives_previous_document(self):
        a = self.a
        pin(a)
        k = "V-05"
        before, raw = deepcopy(a.doc), a.render()
        self.assertTrue(a.evaluate()["verdicts"][k]["effective"])
        a.doc["items"]["D-02"]["text"] += " changed peer"
        report = a.evaluate(old=before, old_raw=raw)
        self.assertEqual(report["impact"]["paths"][k], ["D-02", "I-01", "D-01", k])
        self.assertEqual(report["verdicts"][k]["status"], "stale")
        self.assertFalse(report["verdicts"][k]["artifactMismatch"])
        self.assertIn("D-02", report["drift"][k])
        # Replacing an editable pin cannot make the old receipt valid again.
        a.state["criteria"][k]["dependsDigest"] = report["criteriaDigest"][k]
        reopened = a.evaluate()["verdicts"][k]
        self.assertFalse(reopened["effective"])
        self.assertTrue(reopened["bindingMismatch"])
        self.assertFalse(reopened["artifactMismatch"])

    def test_T13_saved_draft_distinguishes_missing_evidence_from_invalid_definition(self):
        a = self.a
        xml = self.report(a.facts["records"]["E-V-05"])
        a.facts["records"]["E-V-01"]["samples"]["V-01"]["definition"] = "mismatched"
        del a.facts["records"]["E-V-02"]
        path = a.write(self.root)
        original = path.read_bytes()
        draft = self.root / "draft.md"
        data = self.cli(path, "--junit", xml, "--save-as", draft)
        self.assertTrue(data["verdicts"]["V-01"]["persistChange"])
        self.assertTrue(data["verdicts"]["V-02"]["availability"])
        saved = core.read_record(draft)[0]
        self.assertEqual(saved["results"]["V-01"]["status"], "stale")
        self.assertEqual(saved["results"]["V-02"]["status"], "pass")
        self.assertEqual(saved["history"], [dict(id="V-01", result=a.doc["results"]["V-01"])])
        self.assertEqual(path.read_bytes(), original)
        refused = self.root / "forecast.md"
        problem = self.cli(path, "--forecast", "--save-as", refused, code=2)
        self.assertIn("--forecast", str(problem))
        self.assertFalse(refused.exists())

    def test_T09_T14_numeric_review_shows_both_results(self):
        a = self.a
        k = "V-05"
        item = a.doc["items"][k]
        rule = a.facts["rules"][k]
        rule.update(measure="duration", unit="ms", boundary={"op": "<=", "value": 120})
        original = a.facts["records"]["E-V-05"]
        sample = original["samples"][k]
        sample.update(value=105, unit="ms", rule=deepcopy(rule), definition=engine.fingerprint(item, rule))
        pin(a)
        prior = deepcopy(a.doc["results"][k])
        rule["boundary"]["value"] = 90
        row = a.add(
            "E-review",
            "review",
            refs=["E-V-05", k],
            outcome="rejudge",
            summary="checked",
            difference="limit 120 to 90",
            reviewedContracts=item["refs"],
            **core.expectation(a.doc, item),
        )
        row.update(
            criteria={k: engine.fingerprint(item, rule)},
            equivalent=True,
            originalBindings=original["bindings"],
            bindings=deepcopy(original["bindings"]),
        )
        core.adopt(a.doc, k, dict(prior, source="E-review", status="fail"), a.state["criteria"], ["E-V-05"])
        self.assertIn(dict(id=k, result=prior), a.doc["history"])
        r = ui.snapshot(a.write(self.root), self.facts)
        v = r["verdicts"][k]
        self.assertEqual(
            (v["observed"]["status"], v["display"], v["observed"]["method"]), ("pass", "fail", "simulation")
        )
        self.assertEqual(r["forecast"][k]["group"], "유지 가능")
        for f in ("value", "unit"):
            val = sample.pop(f)
            self.assertEqual(a.evaluate()["verdicts"][k]["status"], "stale")
            sample[f] = val
        rule["allowedMethods"] = ["physical"]
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "stale")
        rule["allowedMethods"] = ["simulation"]
        a.facts["components"] = ["other"]
        a.doc["results"][k]["target"] = a.ev["E-review"]["target"] = row["entry"]["target"] = item[
            "target"
        ] = "other"
        row["criteria"][k] = engine.fingerprint(item, rule)
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "stale")

    def test_T10_copy_cannot_reopen_but_fresh_receipt_can(self):
        a = self.a
        pin(a)
        k = "V-05"
        old = deepcopy(a.doc)
        a.facts["outputs"]["M-01/build"] = "2"
        row = deepcopy(a.facts["records"]["E-V-05"])
        row["entry"].update(source="new", supersedes=["E-V-05"])
        a.ev["E-new"] = row["entry"]
        a.facts["records"]["E-new"] = row
        a.doc["results"][k]["source"] = "E-new"
        self.assertFalse(a.evaluate(old=old, changed=["M-01"])["verdicts"][k]["effective"])
        row["samples"][k]["run"] = row["entry"]["run"] = "ci/18/2"
        row["bindings"][k] = engine.bindings(a.doc, a.state, a.facts, core.impact)[k]
        self.assertTrue(a.evaluate(changed=["M-01"])["verdicts"][k]["effective"])

    def test_T11_replay_and_changed_payload(self):
        a = self.a
        pin(a)
        key = "E-V-05"
        old = a.ev.pop(key)
        row = a.facts["records"][key]
        row["collect"] = True
        row["report"] = "sha256:one"

        def ingest():
            return progress.ingest(a.doc, a.state, a.facts, core)

        self.assertEqual(ingest(), [key])
        self.assertEqual(ingest(), [])
        mirror = a.facts["records"]["E-mirror"] = deepcopy(row)
        mirror["entry"]["source"] = "elsewhere"
        self.assertEqual(ingest(), [])
        self.assertEqual(old, row["entry"])
        for field in ("samples", "bindings", "report"):
            value = row[field]
            row[field] = "other" if field == "report" else {}
            with self.assertRaises(ValueError):
                ingest()
            self.assertFalse(a.evaluate()["verdicts"]["V-05"]["effective"])
            row[field] = value

    def test_T12_junit_and_collector_use_same_correction(self):
        a = self.a
        pin(a)
        k = "V-05"
        source = "E-" + k
        old = a.facts["records"][source]
        a.doc["results"][k]["status"] = old["samples"][k]["status"] = "fail"
        replay = self.report(old, "<failure/>").rename(self.root / "failed.xml")
        new = a.facts["records"]["E-corrected"] = deepcopy(old)
        new["entry"].update(source="fix", supersedes=[source], run="ci/20/1")
        new["samples"][k].update(status="pass", run="ci/20/1")
        new["collect"] = True
        xml = self.report(new)
        b = deepcopy(a)
        a.ev["E-corrected"] = new["entry"]
        self.assertTrue(a.evaluate(junit=[xml])["verdicts"][k]["effective"])
        self.assertEqual(progress.ingest(b.doc, b.state, b.facts, core), ["E-corrected"])
        self.assertTrue(b.evaluate()["verdicts"][k]["effective"])
        self.assertEqual(a.doc["history"], b.doc["history"])
        self.assertEqual(a.doc["results"], b.doc["results"])
        # Re-delivering a superseded XML after its correction must match re-syncing the source.
        self.assertTrue(a.evaluate(junit=[replay])["verdicts"][k]["effective"])
        old["collect"] = True
        self.assertEqual(progress.ingest(b.doc, b.state, b.facts, core), [])
        self.assertEqual(a.doc["results"], b.doc["results"])
        self.assertEqual(a.doc["history"], b.doc["history"])
        for paths in ([replay, xml], [xml, replay]):
            self.assertTrue(a.evaluate(junit=paths)["verdicts"][k]["effective"])
        replay.write_text(replay.read_text().replace("ci/17/1", "ci/23/1"))
        self.assertEqual(a.evaluate(junit=[replay])["verdicts"][k]["status"], "conflict")

    def test_T14_partial_linked_record_no_draft(self):
        a = self.a
        pin(a)
        xml = self.report(a.facts["records"]["E-V-05"])
        path = a.write(self.root)
        subprocess.run(
            [
                sys.executable,
                "-IB",
                str(SCRIPTS / "progress.py"),
                "connect",
                str(path),
                "--facts",
                "facts.json",
            ],
            check=True,
            capture_output=True,
        )
        for raw in (
            a.render().replace("상황 | 주체", "상황 | 오타", 1),
            a.render().replace('"schema": 4', '"schema": [', 1),
            a.render().replace('"R-01",', '"R-404",', 1),
            a.render().replace("| - | V-01 |", "| - | V-05 |", 1),
        ):
            self.assertNotEqual(raw, a.render())
            path.write_text(raw, encoding="utf-8")
            data = ui.snapshot(path, self.facts, partial=True)
            self.assertTrue(data["context"]["degraded"])
            self.assertFalse(any(v["effective"] for v in data["verdicts"].values()))
            draft = self.root / "bad.md"
            self.cli(path, "--junit", xml, "--save-as", draft, code=2)
            self.assertFalse(draft.exists())

    def test_T20_completion_requires_current_release_and_acceptance(self):
        a = self.a
        pin(a)
        rows = a.facts["records"]
        release = dict(text="ready", blocks=[dict(id="G-01", phase="close")], release="current build")
        a.state["conditions"] = {"B-build": release}
        rows["E-M-01build"]["releases"] = {"B-build": engine.digest(release)}
        release["resolvedBy"] = "E-M-01build"
        rows["E-scope"]["scopeDigest"] = engine.scope_digest(a.doc, a.state)
        rows["E-sign"]["configuration"] = engine.configuration(a.doc, a.state, a.facts)
        self.assertTrue(a.evaluate()["completion"]["complete"])
        a.facts["outputs"]["M-01/build"] = "2"
        changed = a.evaluate()
        self.assertFalse(changed["conditions"][0]["resolved"])
        self.assertFalse(changed["completion"]["complete"])
        self.assertEqual(changed["acceptance"], "변경 후 인수 재확인")
        a.facts["outputs"]["M-01/build"] = "1"
        a.ev["E-sign"]["outcome"] = rows["E-sign"]["entry"]["outcome"] = "conditional"
        self.assertFalse(a.evaluate()["completion"]["complete"])
        a.ev["E-scope"]["acceptance"] = rows["E-scope"]["entry"]["acceptance"] = "not_required"
        self.assertTrue(a.evaluate()["completion"]["complete"])
        rows["E-scope"]["authorized"] = False
        self.assertFalse(a.evaluate()["completion"]["complete"])
        rows["E-scope"]["authorized"] = True
        a.facts["residual"] = [dict(task="M-01", request="partial")]
        self.assertFalse(a.evaluate()["completion"]["complete"])
        del a.facts["residual"]
        a.doc["results"]["V-05"]["status"] = rows["E-V-05"]["samples"]["V-05"]["status"] = "fail"
        self.assertFalse(a.evaluate()["completion"]["complete"])

    def test_T20_reviewed_closure_binds_scope_and_control(self):
        a = self.a
        item = a.doc["items"]["H-x"] = dict(
            text="lost",
            refs=["D-01"],
            cause="timeout",
            effect="lost",
            control="stop",
            residual="reviewed",
            open=False,
        )
        a.doc["items"]["V-05"]["refs"].append("H-x")
        a.facts["records"]["E-V-05"]["samples"]["V-05"]["definition"] = engine.fingerprint(
            a.doc["items"]["V-05"], a.facts["rules"]["V-05"]
        )
        pin(a)
        self.assertNotEqual(a.evaluate()["work"]["M-01"]["status"], "종료")
        self.assertEqual(a.evaluate()["work"]["M-02"]["status"], "차단")
        row = a.add("E-check", "review", refs=["H-x"], outcome="confirm", summary="covered")
        record = dict(scope="all", controlDigest=engine.control_digest(item, "all"), reopenIf="timeout")
        a.state["risks"] = {"H-x": dict(record, acceptedBy="E-check")}
        row["risks"] = {"H-x": dict(record, complete=True)}
        self.assertEqual(a.evaluate()["work"]["M-01"]["status"], "종료")
        item["control"] = "ignore"
        a.state["risks"]["H-x"]["controlDigest"] = engine.control_digest(item, "all")
        self.assertIn("H-x", a.evaluate()["unreviewedClosures"])

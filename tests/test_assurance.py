# SPDX-License-Identifier: MPL-2.0
"""The gold standard is the same managed record with and without a discriminating control."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_management import Example, SCRIPTS, engine


def fixture():
    a = Example("handover")
    cases = {}
    for n, owner in enumerate(("G-01", "R-01", "R-02"), 1):
        cases[f"V-0{n}"] = dict(
            owner=owner,
            case="user#" + owner,
            steps=["opened", "taught", "recall"],
            forbid=["title", "empty"],
            fault="title",
        )
    a.doc["assurance"] = dict(cases=cases, holds={})
    return a


def evidence(a):
    a.facts["records"]["E-scope"]["scopeDigest"] = engine.scope_digest(a.doc, a.state)
    a.facts["records"]["E-sign"]["configuration"] = engine.configuration(
        a.doc, a.state, a.facts
    )
    r = a.evaluate()
    a.facts["checks"] = {
        key: dict(
            source="E-" + key,
            contract=case["contract"],
            run="positive-" + key,
            events=["opened", "taught", "recall"],
            control=dict(
                run="negative-" + key,
                contract=case["contract"],
                detected="title",
                change="remove selector",
                events=["opened", "title"],
            ),
        )
        for key, case in r["assurance"]["cases"].items()
    }
    return a


class Assurance(unittest.TestCase):
    def test_ancient_pass_does_not_prove_behavior(self):
        a = fixture()
        r = a.evaluate(final=True)
        self.assertTrue(r["errors"])
        self.assertFalse(r["verdicts"]["V-02"]["effective"])
        self.assertFalse(r["completion"]["complete"])

    def test_legacy_and_explicit_good_pair(self):
        self.assertTrue(Example("handover").evaluate()["completion"]["complete"])
        a = evidence(fixture())
        r = a.evaluate(completion=True)
        self.assertEqual(r["errors"], [])
        self.assertTrue(r["completion"]["complete"])
        self.assertEqual(r["assurance"]["cases"]["V-02"]["status"], "verified")

    def test_bad_evidence(self):
        for delta in (
            {"events": ["opened", "recall", "taught", "recall"]},
            {"events": ["opened", "empty", "taught", "recall"]},
            {"events": ["opened"]},
            {"contract": "other"},
            {"source": "other"},
        ):
            a = evidence(fixture())
            a.facts["checks"]["V-02"].update(delta)
            r = a.evaluate(final=True)
            self.assertFalse(r["verdicts"]["V-02"]["effective"], delta)
            self.assertTrue(r["verdicts"]["V-03"]["effective"])
            self.assertEqual(r["verdicts"]["V-02"]["recorded"], "pass")
            self.assertTrue(r["errors"])
            self.assertNotEqual(r["work"]["M-02"]["status"], "종료")

    def test_survivor_wrong_fault_and_replay(self):
        for delta in (
            dict(events=["opened", "taught", "recall"]),
            dict(events=["empty"]),
            dict(run="positive-V-02"),
        ):
            a = evidence(fixture())
            a.facts["checks"]["V-02"]["control"].update(delta)
            self.assertFalse(a.evaluate()["completion"]["complete"], delta)

    def test_pins_and_no_promotions(self):
        a = evidence(fixture())
        a.doc["assurance"]["cases"]["V-02"]["steps"].reverse()
        r = a.evaluate()
        self.assertFalse(r["verdicts"]["V-02"]["effective"])
        self.assertTrue(r["verdicts"]["V-03"]["effective"])
        self.assertNotEqual(r["acceptance"], "수락")
        for status in ("skipped", "pending", "blocked", "fail", "conflict", "stale"):
            a = evidence(fixture())
            a.doc["results"]["V-02"]["status"] = status
            self.assertFalse(a.evaluate()["verdicts"]["V-02"]["effective"])

    def test_missing_or_wrong_links(self):
        a = fixture()
        del a.doc["assurance"]["cases"]["V-02"]
        with self.assertRaisesRegex(ValueError, "R-01"):
            a.evaluate()
        a = fixture()
        a.doc["assurance"]["cases"]["V-02"]["owner"] = "R-02"
        with self.assertRaises(ValueError):
            a.evaluate()

    def test_hold_does_not_expand(self):
        a = fixture()
        a.doc["assurance"]["holds"]["M-02"] = "request-5"
        a = evidence(a)
        r = a.evaluate()
        self.assertEqual(r["work"]["M-02"]["status"], "차단")
        self.assertEqual(r["work"]["M-01"]["status"], "종료")
        self.assertIn("사용자 보류", str(r["work"]["M-02"]["reasons"]))
        self.assertFalse(r["completion"]["complete"])
        self.assertNotIn("M-02", [j["id"] for j in r["next"]])

    def test_recovery_and_transitive_block(self):
        a = evidence(fixture())
        a.facts["toolBlocks"] = {
            "M-01": dict(
                tool="solver",
                reason="missing",
                recovery="checked archive",
                next="restore",
            )
        }
        r = a.evaluate()
        self.assertIn("도구 차단", str(r["work"]["M-01"]["reasons"]))
        self.assertIn("M-01", r["work"]["M-02"]["reasons"])
        self.assertNotIn("사용자 보류", str(r["work"]))
        self.assertFalse(r["next"])
        del a.facts["toolBlocks"]
        self.assertTrue(a.evaluate()["completion"]["complete"])

    def test_other_case_and_unrelated_failure_are_not_witnesses(self):
        for delta in (
            {"contract": "other"},
            {"detected": "timeout"},
            {"detected": None},
        ):
            a = evidence(fixture())
            a.facts["checks"]["V-02"]["control"].update(delta)
            r = a.evaluate(final=True)
            self.assertFalse(r["verdicts"]["V-02"]["effective"])
            self.assertTrue(r["verdicts"]["V-03"]["effective"])

    def test_held_dependency_and_distinct_tool_recovery(self):
        a = fixture()
        a.doc["assurance"]["holds"]["M-01"] = "request-6"
        a = evidence(a)
        r = a.evaluate()
        self.assertIn("사용자 보류", str(r["work"]["M-01"]["startBlocks"]))
        self.assertIn("M-01", r["work"]["M-02"]["reasons"])
        self.assertNotIn("사용자 보류", str(r["work"]["M-02"]["reasons"]))
        a.facts["toolBlocks"] = {
            "M-02": dict(tool="runner", reason="not available", next="recheck")
        }
        with self.assertRaisesRegex(ValueError, "복구"):
            a.evaluate()

    def test_shared_design_does_not_assume_artifact_independence(self):
        a = fixture()
        a.doc["assurance"]["holds"]["M-02"] = "request-5"
        a = evidence(a)
        a.facts["outputs"].pop("M-02/build")
        r = a.evaluate()
        self.assertTrue(any("산출물 범위 확인" in s for s in r["diagnostics"]))
        self.assertFalse(r["completion"]["complete"])

    def test_strict_cli(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "record.md"
            facts = Path(td) / "facts.json"

            def check(a):
                path.write_text(a.render(), encoding="utf8")
                facts.write_text(json.dumps(a.facts), encoding="utf8")
                return subprocess.run(
                    [
                        sys.executable,
                        "-IB",
                        str(SCRIPTS / "check_design.py"),
                        str(path),
                        "--require-assurance",
                        "--facts",
                        str(facts),
                        "--completion",
                        "--json",
                    ],
                    capture_output=True,
                    text=True,
                )

            self.assertNotEqual(check(Example("handover")).returncode, 0)
            a = evidence(fixture())
            result = check(a)
            self.assertEqual(result.returncode, 0, result.stdout[:350])
            del a.facts["checks"]["V-01"]
            self.assertEqual(check(a).returncode, 1)

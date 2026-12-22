# SPDX-License-Identifier: MPL-2.0
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "vmodel-skill/scripts"
spec = importlib.util.spec_from_file_location("ui", SCRIPTS / "dashboard.py")
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
core = ui.core
engine = core.engine
review = json.loads((ROOT / "tests/fixtures/review.json").read_text())
stamp = "2025-01-01T00:00:00+09:00"


def block(name, value):
    return "\n```" + name + "\n" + json.dumps(value, ensure_ascii=False, indent=2) + "\n```\n"


class Example:
    def __init__(self, source="locker"):
        doc, raw, _ = core.read_record(ROOT / ("examples/" + source + ".ko.md"))
        self.doc = doc
        self.body = raw.split("```vmodel")[0]
        doc["target"] = "L-41"
        doc["results"] = {}
        self.state = core.reader.management(raw, doc)[0] or dict(
            schema=3, project=doc["project"], designRev=doc["rev"]
        )
        self.facts = dict(
            project=doc["project"],
            target=doc["target"],
            example=True,
            outputs={},
            records={},
            rules={},
            reviewed=True,
        )
        self.ev = self.state["evidence"] = {}
        tasks = self.state.setdefault("tasks", {})
        for k, item in doc["items"].items():
            if k.startswith("M-"):
                for name in tasks.setdefault(k, {"outputs": {"build": {}}})["outputs"]:
                    self.facts["outputs"][k + "/" + name] = "1"
                    self.add("E-" + k + name, "artifact", task=k, output=name, identity="1", target="L-41")
            if k.startswith("V-"):
                want = core.expectation(doc, item)
                method = "physical" if want["env"] == "실물" else "simulation"
                if item["level"] == "use":
                    method = "use"
                if k == "V-05" and source == "handover":
                    item["case"] = "Order#version"
                rule = dict(
                    project=doc["project"],
                    verification=k,
                    basis=want["basis"],
                    level=item["level"],
                    allowedMethods=[method],
                    expected=item["text"],
                )
                auto = {}
                if "case" in item:
                    rule["case"] = item["case"]
                    auto = dict(case=item["case"], run="ci/17/1")
                self.facts["rules"][k] = rule
                key = "E-" + k
                row = self.add(
                    key, "observation", method=method, summary=k + " 관찰", refs=[k], **auto, **want
                )
                row["samples"] = {k: dict(definition=engine.fingerprint(item, rule), status="pass", **auto)}
                doc["results"][k] = dict(source=key, status="pass", **want)
        self.capture_bindings()
        self.add("E-scope", "scope", rev="r1", acceptance="required", acceptor="owner")
        self.add("E-sign", "acceptance", target="L-41", scope="E-scope", outcome="accepted")

    def as_real(self):
        """A control group that is not marked as fabricated, so a permit may be issued here.

        Example data never grants a real start, so the execution tests have to drop both the
        document marker and the facts flag to exercise the permitted path at all.
        """
        self.body = self.body.replace("<!-- vmodel:example -->\n", "")
        self.facts["example"] = False
        return self

    def capture_bindings(self, prefix="E-"):
        for k, binding in engine.bindings(self.doc, self.state, self.facts, core.impact).items():
            self.facts["records"][prefix + k]["bindings"] = {k: binding}

    def add(self, key, kind, **vals):
        e = dict(kind=kind, by="owner", at=stamp, source="fixture/" + key, **vals)
        self.ev[key] = e
        row = dict(entry=deepcopy(e), authorized=True)
        if kind == "scope":
            row["scopeDigest"] = engine.scope_digest(self.doc, self.state)
        if kind == "acceptance":
            row["configuration"] = engine.configuration(self.doc, self.state, self.facts)
        self.facts["records"][key] = row
        return row

    def release(self):
        q = self.state["conditions"]["Q-time"]
        row = self.add("E-a", "decision", summary="confirmed", rev="r1")
        row["delegateFor"] = q["owner"]
        row["releases"] = {"Q-time": engine.digest(q)}
        q["resolvedBy"] = "E-a"

    def render(self):
        return self.body + block("vmodel", self.doc) + block("project-state", self.state)

    def evaluate(self, **kw):
        return core.evaluate(self.doc, raw=self.render(), facts=self.facts, **kw)

    def write(self, folder):
        path = folder / "design.md"
        path.write_text(self.render(), encoding="utf-8")
        (folder / "facts.json").write_text(json.dumps(self.facts), encoding="utf-8")
        return path


class Contract(unittest.TestCase):
    def setUp(self):
        self.a = Example()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_V26_V27_missing_wrong_method_case(self):
        a = Example("handover")
        self.assertEqual(a.evaluate(completion=True)["errors"], [])
        original = deepcopy(a.doc["results"])
        for r in a.doc["results"].values():
            r["source"] = "E-404"
        self.assertEqual(len(a.evaluate(final=True)["errors"]), 5)
        a.doc["results"]["V-05"] = original["V-05"]
        self.assertEqual(a.evaluate()["counts"]["required"]["pass"], ["V-05"])
        a.ev["E-V-05"]["case"] = "Order#other"
        a.facts["records"]["E-V-05"]["entry"] = a.ev["E-V-05"]
        self.assertEqual(a.evaluate()["verdicts"]["V-05"]["status"], "stale")
        a = Example("irrigation")
        a.facts["rules"]["V-09"]["allowedMethods"] = ["physical"]
        self.assertEqual(a.evaluate()["verdicts"]["V-09"]["status"], "stale")

    def test_V28_V56_V64_criterion(self):
        a = self.a
        k = "V-code"
        rule = a.facts["rules"][k]
        rule.update(measure="time", unit="ms", boundary=dict(op="<=", value=120))
        item = a.doc["items"][k]
        sample = a.facts["records"]["E-V-code"]["samples"][k]
        sample.update(value=105, unit="ms", rule=deepcopy(rule), definition=engine.fingerprint(item, rule))
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "pass")
        rule["boundary"]["value"] = 90
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "stale")
        self.assertTrue(a.evaluate()["verdicts"]["V-open"]["effective"])
        entry = a.add(
            "E-review",
            "review",
            refs=["E-V-code", k],
            outcome="rejudge",
            summary="new time",
            **core.expectation(a.doc, item),
        )
        entry.update(criteria={k: engine.fingerprint(item, rule)}, equivalent=True)
        a.doc["results"][k].update(source="E-review", status="fail")
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "fail")
        del sample["value"]
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "stale")
        self.assertEqual(
            engine.fingerprint(item, rule), engine.fingerprint(dict(item, refs=item["refs"][::-1]), rule)
        )

    def test_V29_V57_graph(self):
        a = Example("handover")
        a.doc["items"]["D-alone"] = dict(text="other", refs=["R-01"])
        diff = a.evaluate(changed=["D-01"])["impact"]
        self.assertEqual(sorted(diff["direct"] + diff["indirect"]), review["04"][2])
        self.assertNotIn("D-alone", diff["affected"])
        old = deepcopy(a.doc)
        del a.doc["items"]["I-01"]
        self.assertIn("V-01", a.evaluate(old=old)["impact"]["affected"])

    def test_V31_V40_V55_V63_tables(self):
        a = self.a
        for raw in [
            a.render().replace("전이", "상태", 1),
            a.render().replace("## 문 열림 확인", "## 수령 승인"),
            a.render().replace("|---", "|x--", 1),
        ]:
            r = core.evaluate(a.doc, raw=raw, final=True, facts=a.facts)
            self.assertTrue(any("행" in x for x in r["errors"]))
            self.assertFalse(any(x["effective"] for x in r["verdicts"].values()))
        for version in [1, 2, 7]:
            a.state["schema"] = version
            r = a.evaluate()
            self.assertIn("형식", r["diagnostics"][0])
            self.assertFalse(r["completion"]["complete"])
        self.assertEqual(list(ui.records("## sample\n| Example | Data |\n```\n" + a.body + "\n```\n")), [])

    def test_V33_V60_V67_counts(self):
        a = self.a
        r = a.evaluate()
        self.assertEqual(len(r["counts"]["required"]["pass"]), 5)
        self.assertEqual(r["counts"]["required"]["blocked"], ["V-missing"])
        a.doc["items"]["V-open"]["need"] = "optional"
        r = a.evaluate()
        self.assertEqual(r["counts"]["optional"]["pass"], ["V-open"])
        path = a.write(self.folder)
        b = ui.snapshot(path, self.folder / "facts.json")
        self.assertEqual(b["counts"], r["counts"])
        self.assertEqual(b["work"], r["work"])
        self.assertEqual(b["conditions"][0]["owner"], "운영 책임자")

    def test_V34_V44_withdrawal(self):
        a = self.a
        a.release()
        self.assertTrue(a.evaluate(completion=True)["completion"]["complete"])
        a.add("E-out", "review", summary="withdraw", refs=["E-a"], outcome="withdraw", supersedes=["E-a"])
        r = a.evaluate()
        self.assertEqual(r["conditions"][0]["resolution"], "철회")
        self.assertFalse(r["completion"]["complete"])
        self.assertEqual(r["work"]["M-code"]["status"], "종료")
        a.add("E-race", "review", summary="withdraw", refs=["E-a"], outcome="withdraw", supersedes=["E-a"])
        self.assertTrue(a.evaluate()["errors"])

    def test_V35_V43_V58_V65_tasks(self):
        a = self.a
        a.release()
        del a.ev["E-M-doorui"]
        self.assertFalse(a.evaluate()["completion"]["complete"])
        self.assertEqual(a.evaluate()["work"]["M-code"]["status"], "종료")
        a.doc["items"]["M-code"]["refs"].append("M-door")
        self.assertIn("순환", str(a.evaluate()["errors"]))
        a = Example("handover")
        a.facts["outputs"]["M-01/build"] = "2"
        self.assertEqual(len(a.evaluate()["counts"]["required"]["stale"]), 5)
        a = Example("handover")
        a.facts["records"]["E-sign"]["authorized"] = False
        self.assertEqual(a.evaluate()["acceptance"], "인수 대기")
        self.assertFalse(a.evaluate()["completion"]["complete"])

    def test_V38_exact_checks(self):
        cases = self.a.evaluate()["features"]
        self.assertEqual(
            [cases[0]["cases"][0]["steps"][2]["tests"][0], cases[1]["cases"][0]["steps"][1]["tests"][0]],
            review["13"][2],
        )

    def test_junit_identity(self):
        a = Example("handover")
        report = self.folder / "report.xml"
        data = (
            '<testsuite tests="1"><properties>'
            + "".join(
                '<property name="' + k + '" value="' + v + '"/>'
                for k, v in dict(
                    project="cafe-handover",
                    target="L-41",
                    basis="r1",
                    env="simulation",
                    method="simulation",
                    run="ci/17/1",
                ).items()
            )
            + '</properties><testcase classname="Order" name="version"/></testsuite>'
        )
        report.write_text(data)
        a.facts["records"]["E-V-05"]["report"] = "sha256:" + hashlib.sha256(data.encode()).hexdigest()
        self.assertTrue(a.evaluate(junit=[report])["verdicts"]["V-05"]["effective"])
        report.write_text(data.replace("17/1", "17/2"))
        self.assertEqual(a.evaluate(junit=[report])["verdicts"]["V-05"]["status"], "stale")

    def test_V36_V45_V46_V47_V59_V66_progress(self):
        root = self.folder
        a = self.a
        a.state["tasks"]["M-code"]["outputs"]["api"]["watch"] = ["build"]
        path = a.write(root)
        file = root / "build"
        file.write_text("one")
        env = dict(os.environ, VMODEL_HOME=str(root / "user"))

        def run(action, *args, ok=True):
            r = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "progress.py"), action, str(path), *args],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode == 0, ok, r.stderr)
            return json.loads(r.stdout if ok else r.stderr)

        opts = ["--allow", "build", "--exclusive", "--tool", "codex", "--tool", "claude"]
        run("connect", *opts)
        run("connect", *opts)
        self.assertEqual((root / "AGENTS.md").read_text().count("vmodel-skill:begin"), 1)
        file.write_text("two")
        original = path.read_bytes()
        self.assertEqual(run("status")["changed"], ["M-code"])
        self.assertEqual(path.read_bytes(), original)
        args = ["--event", "1", "--producer", "editor", "--ref", "build"]
        self.assertFalse(run("signal", *args)["duplicate"])
        self.assertTrue(run("signal", *args)["duplicate"])
        self.assertTrue(run("sync")["saved"])
        self.assertFalse(run("sync")["saved"])
        self.assertEqual(core.read_record(path)[0]["results"]["V-code"]["status"], "stale")
        attempt = ["--ref", "M-code", "--event", "job"]
        run("attempt", *attempt, "--phase", "reserved")
        run("attempt", *attempt, "--phase", "stopping")
        run("attempt", "--ref", "M-door", "--event", "job2", "--phase", "running", ok=False)
        run("attempt", *attempt, "--phase", "stopped", "--proof", "receipt")
        run("attempt", *attempt, "--phase", "settled", "--proof", "receipt")
        file.write_text("three")
        path.write_bytes(path.read_bytes() + b"manual\n")
        run("sync", ok=False)
        self.assertTrue(path.read_bytes().endswith(b"manual\n"))
        run("acknowledge", "--digest", hashlib.sha256(path.read_bytes()).hexdigest())
        run("sync")
        run("disconnect")
        self.assertNotIn("vmodel-skill:begin", (root / "AGENTS.md").read_text())
        run("signal", *args, ok=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)

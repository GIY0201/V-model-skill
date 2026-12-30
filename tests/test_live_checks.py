# SPDX-License-Identifier: MPL-2.0
"""End-to-end tests with a local test double. Never invoke commands stored in records."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_assurance import fixture, evidence, Example, SCRIPTS

ADAPTER = """
import json, os, sys
from pathlib import Path
mode=sys.argv[1]
if mode=="empty":sys.exit(0)
r=json.loads(Path(os.environ['VMODEL_REQUEST']).read_text())
cases={}
for k,v in r["cases"].items():
    case=dict(contract=v['contract'], status='pass', boundary='browser', observed='user saw explanation',
        events=['opened','taught','recall'],control=dict(status='fail', run=r['run']+'/negative/'+k,
        contract=v['contract'],change="removed explanation",events=['opened','title'],detected='title'))
    cases[k]=case
if mode=='unit':case['boundary']='unit'
if mode=='reused':case['control']['run']='archive/control'
if mode=='badge':
    case.clear()
    case.update(qualityScore=100, verified=True, installCount=99999)
if mode=='skip':case['status']='skipped'
if mode=='stale':r['run']='last-run'
if mode=='omit':cases.pop(k)
if mode=='survived':case['control']['status']='pass'
if mode=='wrong':case['control']['events']=['crash']
if mode=='hidden':case['events'].insert(0,'empty')
if mode=='order':case['events'].insert(0,'recall')
if mode=='drift':Path(__file__).write_text('# modified')
if mode=='duplicate':case['observed']=''
if mode=='bad':case['control']=None
print('adapter output')
Path(os.environ['VMODEL_RESULT']).write_text(json.dumps(dict(run=r['run'],cases=cases)))
if mode=='nonzero':sys.exit(9)
"""


class Live(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.adapter = self.d / "test command.py"
        self.adapter.write_text(ADAPTER)
        self.a = evidence(fixture())

    def cli(self, *options, mode=None):
        (self.d / "record.md").write_text(self.a.render(), encoding="utf8")
        (self.d / "facts.json").write_text(json.dumps(self.a.facts))
        cmd = [
            sys.executable,
            "-IB",
            str(SCRIPTS / "check_design.py"),
            "record.md",
            "--json",
            "--facts",
            "facts.json",
            *options,
        ]
        if mode:
            cmd += [
                "--run-dir",
                mode,
                "--watch",
                str(self.adapter),
                "--run",
                sys.executable,
                "-IB",
                str(self.adapter),
                mode,
            ]
        p = subprocess.run(cmd, cwd=self.d, capture_output=True, text=True)
        self.assertIn(p.returncode, [0, 1], p.stderr + p.stdout[:300])
        return p.returncode, json.loads(p.stdout)

    def test_legacy_readable_not_certified(self):
        self.a = Example("handover")
        for opt in [[], ["--final"], ["--completion"]]:
            code, r = self.cli(*opt)
            self.assertEqual(code, int(bool(opt)))
            self.assertFalse(r["completion"]["complete"])
            self.assertIn("행동 검증 계획 필요", r["diagnostics"])

    def test_record_is_replay(self):
        code, r = self.cli("--final")
        self.assertEqual(code, 0)
        self.assertEqual(r["verification"]["mode"], "replay")
        self.assertFalse(r["verification"]["executed"])

    def test_new_command(self):
        code, r = self.cli("--completion", mode="ok")
        self.assertEqual(code, 0, r["errors"])
        v = r["verification"]
        self.assertTrue(v["executed"] and v["passed"])
        self.assertEqual(len(v["cases"]), 3)
        self.assertEqual(
            (self.d / "ok" / "stdout.log").read_text().strip(), "adapter output"
        )
        self.assertEqual(json.loads((self.d / "ok" / "summary.json").read_text()), v)
        self.assertTrue(r["completion"]["complete"])

    def test_fail_closed(self):
        for m in (
            "nonzero",
            "skip",
            "badge",
            "omit",
            "stale",
            "reused",
            "survived",
            "wrong",
            "empty",
            "hidden",
            "bad",
            "order",
            "duplicate",
            "drift",
        ):
            with self.subTest(mode=m):
                code, r = self.cli("--final", mode=m)
                self.assertEqual(code, 1)
                self.assertFalse(r["completion"]["complete"])
                v = r["verification"]
                self.assertTrue(v["executed"])
                self.assertFalse(v["passed"])
                self.assertEqual(v["exit"], 9 if m == "nonzero" else 0)
                self.assertTrue((self.d / m / "summary.json").is_file())

    def test_observation_at_declared_boundary(self):
        a = fixture()
        for spec in a.doc["assurance"]["cases"].values():
            spec["boundary"] = "browser"
        self.a = evidence(a)
        for sample in self.a.facts["checks"].values():
            sample["boundary"] = "browser"
        self.assertEqual(self.cli("--final", mode="browser")[0], 0)
        code, r = self.cli("--final", mode="unit")
        self.assertEqual(code, 1)
        self.assertIn("관측 위치", r["verification"]["reason"])
        self.a.facts["checks"]["V-01"]["boundary"] = "unit"
        code, r = self.cli("--final")
        self.assertEqual(code, 1)
        self.assertEqual(r["assurance"]["cases"]["V-01"]["status"], "mismatch")

    def test_tightening_not_a_downgrade(self):
        (self.d / "prior.md").write_text(self.a.render(), encoding="utf8")
        self.a.doc["assurance"]["cases"]["V-02"]["forbid"].append("another-error")
        self.a = evidence(self.a)
        code, r = self.cli("--previous", "prior.md", "--final")
        self.assertEqual(r["verification"]["reviewRequired"], [])
        self.assertEqual(code, 0, r["errors"])

    def test_old_criterion_cannot_disappear(self):
        (self.d / "prior.md").write_text(self.a.render(), encoding="utf8")
        self.a.doc["assurance"]["cases"]["V-02"]["forbid"].remove("empty")
        self.a = evidence(self.a)
        code, r = self.cli("--previous", "prior.md", "--final")
        self.assertEqual(code, 1)
        self.assertEqual(r["verification"]["reviewRequired"], ["V-02"])
        self.assertFalse(r["completion"]["complete"])

    def test_partial_plan_cannot_hide_by_removing_the_boundary(self):
        a = fixture()
        a.doc["assurance"]["cases"]["V-01"]["boundary"] = "browser"
        (self.d / "prior.md").write_text(a.render(), encoding="utf8")
        code, r = self.cli("--final", "--previous", "prior.md", mode="touch")
        self.assertEqual(code, 1)
        self.assertEqual(r["verification"]["reviewRequired"], ["V-01"])
        self.assertFalse((self.d / "touch").exists())

    def test_earlier_success_cannot_overwrite_a_failure(self):
        code, r = self.cli("--final", mode="nonzero")
        self.assertEqual(code, 1)
        first = (self.d / "nonzero" / "summary.json").read_bytes()
        code, r = self.cli("--final", mode="ok")
        self.assertEqual(code, 0)
        self.assertNotEqual(json.loads(first)["run"], r["verification"]["run"])
        self.assertEqual(first, (self.d / "nonzero" / "summary.json").read_bytes())

    def test_blocked_scope(self):
        self.a.doc["assurance"]["holds"] = {"M-02": "user"}
        self.a = evidence(self.a)
        code, r = self.cli("--final", mode="held")
        self.assertEqual(code, 1)
        self.assertFalse(r["verification"]["executed"])
        self.assertFalse((self.d / "held").exists())

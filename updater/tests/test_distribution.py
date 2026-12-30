# SPDX-License-Identifier: MPL-2.0
"""Compare the managed archive with the full build at the CLI boundary."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "updater"))

import build
from test_assurance import Example, evidence, fixture


class ManagedChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = Path("vmodel-skill/scripts/check_design.py")
        with zipfile.ZipFile(ROOT / f"dist/vmodel-skill-v{build.VERSION}.zip") as source:
            source.extractall(self.root)

    def cli(self, sample, *args, code=0, full=False):
        (self.root / "record.md").write_text(sample.render(), encoding="utf8")
        (self.root / "facts.json").write_text(json.dumps(sample.facts), encoding="utf8")
        script = (ROOT if full else self.root) / self.script
        output = subprocess.run(
            [sys.executable, "-IB", str(script), "record.md", "--facts", "facts.json", "--json", *args],
            cwd=self.root, capture_output=True, encoding="utf8",
            env=dict(os.environ, VMODEL_HOME=str(self.root / "state"), PYTHONUTF8="1"),
        )
        self.assertEqual(output.returncode, code, output.stderr + output.stdout[:200])
        return json.loads(output.stdout) if code < 2 else output.stdout + output.stderr

    def test_old_pipeline_verdict_is_not_behavior_verification(self):
        old = Example("handover")
        for option in ("--final", "--completion"):
            report = self.cli(old, option)
            self.assertTrue(report["verification"]["legacy"])
            self.assertFalse(report["verification"]["executed"])
            self.assertTrue(report["completion"]["complete"])
            self.assertIn("행동 검증 미확인", str(report["diagnostics"]))
            self.assertIn("행동 검증 계획 필요", self.cli(old, option, "--require-assurance", code=2))
            self.assertFalse(self.cli(old, option, code=1, full=True)["completion"]["complete"])

    def test_declared_plan_needs_real_controls_in_both_distributions(self):
        sample = evidence(fixture())
        for full in (False, True):
            row = self.cli(sample, "--completion", "--require-assurance", full=full)
            self.assertTrue(row["completion"]["complete"])
            self.assertNotIn("legacy", row["verification"])
        sample.facts["checks"]["V-02"]["control"]["events"] = []
        for full in (False, True):
            row = self.cli(sample, "--completion", code=1, full=full)
            self.assertFalse(row["completion"]["complete"])

    def test_managed_archive_omits_and_rejects_test_commands(self):
        self.assertFalse((self.root / self.script.parent / "live_checks.py").exists())
        msg = self.cli(evidence(fixture()), "--final", "--watch", "record.md",
                       "--run-dir", "trial", "--run", sys.executable, "-c",
                       "open('unexpected', 'w').close()", code=2)
        self.assertIn("자동 업데이트판", msg)
        self.assertFalse((self.root / "trial").exists())
        self.assertFalse((self.root / "unexpected").exists())

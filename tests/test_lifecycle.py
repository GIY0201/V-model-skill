# SPDX-License-Identifier: MPL-2.0
"""Integration tests for the local runner. Fixtures are fabricated, never device receipts."""

from copy import deepcopy
import http.client
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from test_management import core, engine, Example, ROOT, SCRIPTS, ui

progress = core.load_module("progress")


class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="VM 한글 & ! % ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, VMODEL_HOME=str(self.root / "device"), VMODEL_NO_BROWSER="1")
        env.start()
        self.addCleanup(env.stop)
        self.a = Example()
        self.path = self.a.write(self.root)
        self.source = self.root / "facts.json"

    def command(self, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, "-IB", str(SCRIPTS / "progress.py"), args[0], str(self.path), *args[1:]],
            capture_output=True,
            text=True,
            timeout=12,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return json.loads(proc.stdout if ok else proc.stderr)

    def test_V26_V27_V56_V63_negative_positive(self):
        a = Example("handover")
        for r in a.doc["results"].values():
            r["source"] = "E-404"
        a.write(self.root)
        args = [
            sys.executable,
            "-IB",
            str(SCRIPTS / "check_design.py"),
            str(self.path),
            "--facts",
            str(self.source),
            "--final",
            "--json",
        ]
        proc = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(
            ui.snapshot(self.path, self.source)["counts"]["required"]["stale"],
            list(json.loads(proc.stdout)["verdicts"]),
        )
        a = Example("irrigation")
        key = "V-09"
        rule = a.facts["rules"][key]
        rule["allowedMethods"] = ["physical"]
        e = a.ev["E-" + key]
        record = a.facts["records"]["E-" + key]
        sample = record["samples"][key]
        item = a.doc["items"][key]
        e["method"] = "simulation"
        record["entry"] = deepcopy(e)
        sample["definition"] = engine.fingerprint(item, rule)
        self.assertIn("허용 방식", str(a.evaluate()["verdicts"][key]["reasons"]))
        e["method"] = "physical"
        record["entry"] = deepcopy(e)
        self.assertEqual(a.evaluate()["verdicts"][key]["status"], "pass")
        for update in (
            {"allowedMethods": ["simulation"]},
            {"unit": "s"},
            {"boundary": {"op": "<", "value": 90}},
        ):
            self.assertNotEqual(sample["definition"], engine.fingerprint(item, dict(rule, **update)))

    def test_V29_V43_V44_V58_V65_cafe(self):
        a = Example("handover")
        self.assertTrue(a.evaluate()["completion"]["complete"])
        affected = a.evaluate(changed=["D-01"])
        self.assertEqual(len(affected["impact"]["paths"]), 5)
        self.assertNotEqual(affected["acceptance"], "수락")
        for end, path in affected["impact"]["paths"].items():
            self.assertEqual([path[0], path[-1]], ["D-01", end])
        for key in ("E-sign", "E-scope"):
            a.facts["records"][key]["authorized"] = False
            self.assertFalse(a.evaluate()["completion"]["complete"])
            a.facts["records"][key]["authorized"] = True
        a.ev["E-sign"]["outcome"] = "conditional"
        a.facts["records"]["E-sign"]["entry"] = deepcopy(a.ev["E-sign"])
        self.assertFalse(a.evaluate()["completion"]["complete"])
        a.ev["E-scope"]["acceptance"] = "not_required"
        a.facts["records"]["E-scope"]["entry"] = deepcopy(a.ev["E-scope"])
        self.assertTrue(a.evaluate()["completion"]["complete"])
        for k in a.doc["items"]:
            if k.startswith("V-"):
                a.doc["items"][k]["need"] = "optional"
        self.assertIn("필수 검증 없음", a.evaluate()["completion"]["reasons"])
        a = Example("handover")
        a.doc["items"]["M-extra"] = dict(text="independent", refs=["D-02"])
        a.state["tasks"]["M-extra"] = dict(outputs={"item": {}})
        a.doc["results"] = {}
        a.facts["outputs"] = {}
        self.assertEqual(a.evaluate()["next"][0]["id"], "M-01")
        a.facts["priority"] = ["M-extra"]
        self.assertEqual(a.evaluate()["next"][0]["id"], "M-extra")
        a.doc["items"]["M-01"]["refs"].append("M-02")
        self.assertEqual([r["id"] for r in a.evaluate()["next"]], ["M-extra"])

    def test_V33_V34_V60_counters(self):
        data = ui.snapshot(ROOT / "examples/irrigation.ko.md")
        blocked = [v for v in data["verdicts"].values() if v["display"] == "blocked"]
        self.assertEqual(len(blocked), 17)
        self.assertEqual(sum("사유 미등록" in v["reasons"] for v in blocked), 16)
        self.assertEqual(len(data["verdicts"]["V-10"]["blocks"]), 3)
        a = self.a
        a.doc["items"]["V-extra"] = dict(text="optional", level="unit", refs=["D-ui"], need="optional")
        result = a.evaluate()
        self.assertEqual(len(result["counts"]["required"]["pass"]), 5)
        self.assertEqual(result["counts"]["required"]["blocked"], ["V-missing"])
        self.assertEqual(result["counts"]["optional"]["pending"], ["V-extra"])
        self.assertEqual(sum(len(v) for c in result["counts"].values() for v in c.values()), 7)
        a.release()
        self.assertEqual(len(a.evaluate()["counts"]["required"]["pass"]), 6)

    def test_V45_V59_same_run_different_attempt(self):
        a = Example("handover")
        receipt = a.facts["records"]["E-V-05"]
        receipt["collect"] = True
        del a.ev["E-V-05"]

        def ingest():
            return progress.ingest(a.doc, a.state, a.facts, core)

        self.assertEqual(ingest(), ["E-V-05"])
        other = deepcopy(receipt)
        a.facts["records"]["E-copy"] = other
        other["entry"]["source"] = "mirror"
        self.assertEqual(ingest(), [])
        other["samples"]["V-05"]["status"] = "fail"
        with self.assertRaisesRegex(ValueError, "상충"):
            ingest()
        other["samples"]["V-05"]["run"] = other["entry"]["run"] = "ci/17/2"
        self.assertEqual(ingest(), ["E-copy"])
        self.assertEqual(a.doc["results"]["V-05"]["status"], "conflict")

    def test_V36_V45_V46_V59_V66_recovery(self):
        a = self.a
        a.state["tasks"]["M-code"]["outputs"]["api"]["watch"] = ["build"]
        a.write(self.root)
        build = self.root / "build"
        build.write_text("one")
        opts = ["--allow", "build", "--exclusive"]
        self.command("connect", *opts)
        self.command("signal", "--event", "1", "--ref", "build", "--producer", "editor")
        self.assertEqual(self.command("disconnect")["pending"], 1)
        self.command("connect", *opts)
        base = progress.local(self.path)
        cfg = progress.read(base / "connection.json")
        build.unlink()
        with progress.writer(base):
            self.command("sync", ok=False)
        # Simulate loss after the atomic record replacement and before the device checkpoint.
        progress.sync(self.path, a.render(), a.doc, a.state, cfg, base, core)
        before = self.path.read_bytes()
        self.assertTrue(self.command("sync")["recovered"])
        self.assertFalse(self.command("sync")["saved"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(self.command("status")["unknown"])
        with patch.dict(os.environ, VMODEL_HOME=str(self.root / "elsewhere")):
            self.assertEqual(self.command("status")["status"], "미연결")
        self.command("disconnect")
        build.symlink_to(self.source)
        self.command("connect", *opts, ok=False)
        build.unlink()
        self.command("connect", "--allow", "build")
        build.write_text("two")
        self.command("sync", ok=False)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue((base / "unapplied.md").is_file())

    def test_V47_partial_and_global(self):
        self.a.doc["items"]["M-extra"] = dict(text="independent", refs=[])
        self.a.state["tasks"]["M-extra"] = dict(outputs={"log": {}})
        self.a.write(self.root)
        self.command("connect", "--exclusive")

        def phase(job, state, ok=True):
            self.command(
                "attempt",
                "--event",
                job,
                "--ref",
                job,
                "--phase",
                state,
                "--proof",
                "local-confirmation",
                ok=ok,
            )

        phase("M-code", "running")
        phase("M-code", "stopping")
        phase("M-code", "unknown")
        self.assertNotIn("M-extra", self.command("status")["busyIds"])
        phase("M-door", "reserved", False)
        phase("M-extra", "reserved")
        self.command("pause")
        phase("M-extra", "running", False)
        self.command("resume", "--proof", "approval", ok=False)
        phase("M-extra", "cancelled")
        phase("M-code", "stopped")
        phase("M-code", "settled")
        self.command("resume", ok=False)
        self.command("resume", "--proof", "approval")
        self.assertFalse(self.command("status")["busy"])

    def test_V34_equipment_and_limits(self):
        a = Example("irrigation")
        q = a.state["conditions"]
        a.doc["results"]["V-10"] = {"status": "blocked"}

        def value():
            return a.evaluate()["verdicts"]["V-10"]

        self.assertEqual(len(value()["blocks"]), 3)
        for k in ("B-01", "B-02", "Q-02-location"):
            if k.startswith("B"):
                row = a.add("E-" + k, "review", outcome="confirm", refs=[k], target="L-41", summary="fixture")
            else:
                row = a.add("E-" + k, "decision", rev="r1", summary="fixture")
                row["delegateFor"] = q[k]["owner"]
            row["releases"] = {k: engine.digest(q[k])}
            q[k]["resolvedBy"] = "E-" + k
            self.assertEqual(len(value()["blocks"]), {"B-01": 2, "B-02": 1, "Q-02-location": 0}[k])
        self.assertEqual(value()["status"], "pending")
        a.doc["results"]["V-10"] = dict(
            core.expectation(a.doc, a.doc["items"]["V-10"]), status="fail", source="E-V-10"
        )
        a.facts["records"]["E-V-10"]["samples"]["V-10"]["status"] = "fail"
        self.assertEqual(value()["display"], "fail")

    def test_V40_legacy_design(self):
        path = ROOT / "validation/v1.3.0/design.md"
        before = path.read_bytes()
        r = ui.snapshot(path)
        self.assertEqual(sum(k.startswith("D-") for k in r["items"]), 6)
        self.assertFalse(r["features"])
        self.assertFalse(any(v["effective"] for v in r["verdicts"].values()))
        self.assertEqual(path.read_bytes(), before)
        self.path.write_text("# plain")
        self.assertFalse(ui.snapshot(self.path)["completion"]["complete"])
        for version in (1, 2, 8):
            a = Example("handover")
            a.state.update(schema=version, flows={"legacy": []})
            a.write(self.root)
            data = ui.snapshot(self.path, partial=True)
            self.assertIn("형식 " + str(version), data["diagnostics"][0])
            self.assertEqual(data["project"], a.doc["project"])
            self.assertFalse(any(v["effective"] for v in data["verdicts"].values()))

    def test_V40_migration_diff(self):
        a = Example("handover")
        a.state.update(
            schema=2,
            flows=[dict(interface="I-01", payload="x", **{"from": "D-01", "to": "D-02"})],
            architecture={"flows": {"I-01": []}},
        )
        self.assertIn("불일치", str(a.evaluate()["diagnostics"]))
        a.state["architecture"] = {}
        self.assertIn("방향 후보", str(a.evaluate()["diagnostics"]))
        a.state.update(schema=1, tasks={"M-01": dict(outputs=["api"])})
        self.assertIn("출력 키 후보", str(a.evaluate()["diagnostics"]))

    def test_V46_six_project_guides(self):
        codex = self.root / "AGENTS.md"
        codex.write_bytes(b"personal directives")
        options = [
            x
            for name in ("codex", "claude", "gemini", "antigravity", "copilot", "kiro")
            for x in ("--tool", name)
        ]
        result = self.command("connect", *options)
        expected = {"AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md"}
        self.assertEqual(set(result["guides"]), expected)
        self.command("connect", *options)
        for name in expected:
            data = (self.root / name).read_text()
            self.assertEqual(data.count("vmodel-skill:begin"), 1)
            self.assertIn("sync", data)
        self.command("disconnect")
        self.assertEqual(codex.read_bytes(), b"personal directives")
        for name in expected:
            self.assertNotIn("vmodel-skill:", (self.root / name).read_text())
        self.command("connect", "--allow", ".git/config", ok=False)
        self.command("connect", "--allow", ".github/copilot-instructions.md", ok=False)
        self.command("connect", "--allow", ".env", ok=False)

    def test_V36_V45_V46_git_and_report(self):
        a = Example("handover")
        build = self.root / "api"
        build.write_text("original")
        for task in a.state["tasks"].values():
            task["outputs"]["build"]["watch"] = ["api"]
        a.doc["results"].pop("V-05")
        a.ev.pop("E-V-05")
        a.facts["records"]["E-V-05"]["collect"] = True
        a.write(self.root)

        def git(*cmd):
            subprocess.run(["git", *cmd], cwd=self.root, capture_output=True, check=True)

        git("init", "-q")
        self.command("connect", "--facts", "facts.json", "--allow", "api", "--exclusive")
        self.assertEqual(self.command("sync")["added"], ["E-V-05"])
        self.assertFalse(self.command("sync")["saved"])
        self.assertEqual(self.command("status")["status"], "일치")
        self.assertTrue(ui.snapshot(self.path)["verdicts"]["V-05"]["effective"])
        git("add", "--", "api")
        self.assertTrue(self.command("status")["gitChanged"])
        before = self.path.read_bytes()
        build.write_text("replacement")
        self.assertEqual(len(ui.snapshot(self.path)["counts"]["required"]["stale"]), 5)
        self.assertEqual(before, self.path.read_bytes())
        self.command("sync")
        self.assertFalse(ui.snapshot(self.path)["verdicts"]["V-05"]["effective"])
        git("symbolic-ref", "HEAD", "refs/heads/new-work")
        self.command("sync", ok=False)

    def test_V35_V38_wrong_output_and_success(self):
        a = self.a
        a.ev["E-M-doorui"]["task"] = "M-none"
        self.assertIn("산출물", str(a.evaluate()["errors"]))
        a = Example()
        v = "V-auth"
        a.doc["results"][v]["status"] = "fail"
        a.facts["records"]["E-" + v]["samples"][v]["status"] = "fail"
        r = a.evaluate()
        self.assertTrue(r["verdicts"]["V-code"]["effective"])
        self.assertEqual(r["verdicts"][v]["display"], "fail")
        self.assertEqual(r["features"][0]["cases"][0]["steps"][2]["tests"], [v])

    def test_V34_withdrawn_cafe_acceptance_conditions(self):
        a = Example("handover")
        q = dict(
            text="acceptance authority",
            owner="owner",
            blocks=[{"id": "G-01", "phase": "close"}],
            release="role assigned",
        )
        a.state["conditions"] = {"Q-01": q}
        a.add("E-02", "decision", rev="r1", summary="owner confirmed")["releases"] = {
            "Q-01": engine.digest(q)
        }
        q["resolvedBy"] = "E-02"
        self.assertTrue(a.evaluate()["completion"]["complete"])
        a.add(
            "E-05", "review", refs=["E-02"], outcome="withdraw", summary="owner changed", supersedes=["E-02"]
        )
        result = a.evaluate()
        self.assertEqual(result["acceptance"], "인수 조건 재확인")
        self.assertEqual(len(result["counts"]["required"]["pass"]), 5)
        self.assertEqual([r["status"] for r in result["work"].values()], ["종료", "종료"])
        self.assertFalse(result["completion"]["complete"])

    def test_V29_V44_cafe_replacement_and_old_report(self):
        a = Example("handover")
        all_results = a.doc["results"].copy()
        a.doc["results"] = {"V-05": all_results["V-05"]}
        self.assertEqual(sum(m["status"] == "종료" for m in a.evaluate()["work"].values()), 1)
        a.doc["results"] = all_results
        sign = a.ev.pop("E-sign")
        self.assertFalse(a.evaluate()["completion"]["complete"])
        a.ev["E-sign"] = sign
        self.assertTrue(a.evaluate()["completion"]["complete"])
        a.facts["outputs"]["M-01/build"] = "new-server"
        a.write(self.root)
        graph = ui.snapshot(self.path, self.source)
        self.assertEqual(len(graph["counts"]["required"]["stale"]), 5)
        self.assertEqual(sorted(graph["candidates"]["D-01"]["paths"]), sorted(all_results))
        a.doc["target"] = a.facts["target"] = "L-42"
        old = deepcopy(a.facts["records"]["E-V-05"])
        old["entry"]["run"] = old["samples"]["V-05"]["run"] = "ci/17/2"
        old["collect"] = True
        a.facts["records"]["E-late"] = old
        a.doc["results"] = {}
        progress.ingest(a.doc, a.state, a.facts, core)
        self.assertFalse(a.doc["results"])
        self.assertEqual(a.doc["history"][-1]["result"]["source"], "E-late")
        self.assertFalse(a.evaluate()["completion"]["complete"])
        for k, item in a.doc["items"].items():
            if k.startswith("M-"):
                identity = a.facts["outputs"][k + "/build"]
                a.add("E-new-" + k, "artifact", target="L-42", task=k, output="build", identity=identity)
            if k.startswith("V-"):
                prior = deepcopy(a.facts["records"]["E-" + k])
                prior["entry"]["target"] = "L-42"
                if "case" in item:
                    prior["entry"]["run"] = prior["samples"][k]["run"] = "ci/18/1"
                key = "E-new-" + k
                a.facts["records"][key] = prior
                a.ev[key] = prior["entry"]
                a.doc["results"][k] = dict(source=key, status="pass", **core.expectation(a.doc, item))
        self.assertFalse(a.evaluate()["completion"]["complete"])
        a.capture_bindings("E-new-")
        self.assertFalse(a.evaluate()["completion"]["complete"])
        a.add("E-new-sign", "acceptance", scope="E-scope", target="L-42", outcome="accepted")
        self.assertTrue(a.evaluate()["completion"]["complete"])

    def test_V48_V67_live_read(self):
        with ui.server(self.path, self.source) as listener:
            thread = threading.Thread(target=listener.serve_forever, daemon=True)
            thread.start()
            try:

                def fetch(host=None, path=None):
                    conn = http.client.HTTPConnection(listener.address, timeout=4)
                    conn.request(
                        "GET", path or urlsplit(listener.url).path, headers={"Host": host or listener.address}
                    )
                    response = conn.getresponse()
                    body = response.read()
                    conn.close()
                    if response.status != 404:
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
                        self.assertIn("default-src 'none'", response.getheader("Content-Security-Policy"))
                    self.assertNotIn(str(self.root).encode(), body)
                    return response.status, body

                data = self.path.read_bytes()
                for status, body in [fetch("example.invalid"), fetch(path="/other")]:
                    self.assertEqual(status, 404)
                    self.assertNotIn(self.a.doc["project"].encode(), body)
                code, body = fetch()
                self.assertEqual(code, 200)
                report = self.a.evaluate()
                for name in ("counts", "conditions", "verdicts", "next", "work"):
                    self.assertIn(
                        json.dumps(report[name], ensure_ascii=True).replace("<", "\\u003c").encode(), body
                    )
                self.assertEqual(self.path.read_bytes(), data)
                self.path.unlink()
                self.assertEqual(fetch()[0], 422)
                self.path.write_bytes(data)
                self.assertEqual(fetch()[0], 200)
            finally:
                listener.shutdown()
                thread.join()

    @unittest.skipIf(os.name == "nt", "Windows cmd requires its own interactive shutdown test")
    def test_V48_V50_launcher(self):
        args = [
            sys.executable,
            "-IB",
            str(SCRIPTS / "dashboard.py"),
            str(self.path),
            "--facts",
            str(self.source),
            "--launcher",
        ]
        exe = Path(subprocess.check_output(args, text=True).strip())
        self.assertTrue(os.access(exe, os.X_OK))
        self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
        for _ in range(2):
            with subprocess.Popen(
                [str(exe)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            ) as proc:
                try:
                    url = urlsplit(proc.stdout.readline().strip())
                    self.assertEqual(url.hostname, "127.0.0.1")
                    conn = http.client.HTTPConnection(url.netloc, timeout=5)
                    conn.request("GET", url.path)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertIn(b'"verified": true', response.read())
                    conn.close()
                finally:
                    proc.send_signal(signal.SIGINT)
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()

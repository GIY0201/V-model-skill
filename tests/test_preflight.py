# SPDX-License-Identifier: MPL-2.0
"""RC2 counterexamples. Use real child processes with test-only files, no external actions."""

import hashlib
import http.client
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from unittest.mock import patch
from urllib.parse import urlsplit

from test_management import Example, SCRIPTS, core, engine, ui

progress = core.load_module("progress")


def replacement():
    a = Example("handover")
    a.facts["outputs"]["M-01/build"] = "server2"
    a.add(
        "E-updated",
        "artifact",
        task="M-01",
        output="build",
        identity="server2",
        target="L-41",
        supersedes=["E-M-01build"],
    )
    return a


def extra(a, suffix, deps=()):
    d, m, v = ("D-" + suffix, "M-" + suffix, "V-" + suffix)
    a.doc["items"][d] = dict(text="isolated " + suffix, refs=["R-02"])
    a.doc["items"][m] = dict(text=suffix, refs=[d, *deps])
    a.doc["items"][v] = dict(text="expected " + suffix, level="unit", refs=[d, m])
    a.state["tasks"][m] = dict(outputs={"out": {}})


class Candidate(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="VM test 한글 % ! & ")
        self.addCleanup(d.cleanup)
        self.root = Path(d.name).resolve()
        env = patch.dict(os.environ, VMODEL_HOME=str(self.root / "device"), VMODEL_NO_BROWSER="1")
        env.start()
        self.addCleanup(env.stop)
        self.a = Example("handover")
        self.record = self.a.write(self.root)
        self.receipts = {}
        self.store = self.root / "proof.json"

    def call(self, action, *args, ok=True):
        p = subprocess.run(
            [sys.executable, "-IB", str(SCRIPTS / "progress.py"), action, str(self.record), *args],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(p.returncode, 0 if ok else 1, p.stderr + p.stdout)
        return json.loads(p.stdout if ok else p.stderr)

    def connect(self):
        extra(self.a, "local")
        extra(self.a, "queue")
        self.a.doc["results"] = {}
        self.a.as_real()
        self.a.facts.update(outputs={}, reviewed=True, example=False)
        self.a.state["schema"] = 4
        self.a.state["revision"] = dict(parentRev="r0", by="owner", at="2025-01-01T00:00:00+09:00", openChanges=[])
        self.a.write(self.root)
        (self.root / "facts.json").write_text(json.dumps(self.a.facts), encoding="utf-8")
        self.store.write_text("{}")
        self.call("connect", "--facts", "facts.json", "--control", "proof.json", "--exclusive")
        self.pause_id = None

    def step(self, event, task, phase, ok=True, **extra_fields):
        proof_id = str(len(self.receipts) + 1)
        p = dict(
            project=self.a.doc["project"],
            rev="r1",
            target="L-41",
            by="fixture",
            authorized=True,
            documentHash=hashlib.sha256(self.record.read_bytes()).hexdigest(),
            pauseId=self.pause_id,
            action="구현",
            effects="effect-" + task,
            environment="sandbox",
            exclusive=True,
            runner="fixture",
            request="req-" + event,
            event=event,
            task=task,
            phase=phase,
            mode="step",
            scope=[task],
        )
        p.update(extra_fields)
        self.receipts[proof_id] = p
        self.store.write_text(json.dumps(self.receipts))
        if phase == "resume":
            return self.call(phase, "--proof", proof_id, ok=ok)
        return self.call(
            "attempt", "--phase", phase, "--proof", proof_id, "--ref", task, "--event", event, ok=ok
        )

    def test_redirected_output_and_launcher_path_are_utf8(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        for script, args in [
            ("check_design", [self.record, "--json"]),
            ("dashboard", [self.record, "--json"]),
            ("progress", ["status", self.record]),
            ("dashboard", [self.record, "--launcher"]),
        ]:
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / (script + ".py")), *args],
                env=env, capture_output=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            data = result.stdout.decode("utf-8").strip()
            if args[-1] == "--launcher":
                self.assertTrue(Path(data).is_file())
                self.assertIn("한글", data)
            else:
                self.assertIsInstance(json.loads(data), dict)

    def test_loopback_start_does_not_wait_for_dns(self):
        with patch("socket.getfqdn", side_effect=AssertionError("reverse DNS")):
            with ui.server(self.record) as listener:
                self.assertEqual(listener.server_name, "127.0.0.1")
                self.assertEqual(listener.server_port, listener.socket.getsockname()[1])

    def test_V43_dependency_priority_risk_and_stable_order(self):
        a = self.a
        for suffix, deps in [
            ("z", []),
            ("a", []),
            ("42", []),
            ("device", []),
            ("cycle", ["M-self"]),
            ("self", ["M-cycle"]),
            ("child", ["M-self"]),
        ]:
            extra(a, suffix, deps)
        a.doc["items"]["D-42"]["deep"] = True
        a.doc["items"]["H-42"] = dict(
            text="high",
            refs=["D-42"],
            open=False,
            cause="power",
            effect="loss",
            control="stop",
            residual="verified",
        )
        a.doc["items"]["V-42"]["refs"].append("H-42")
        a.state["conditions"] = {
            "B-unit": dict(text="equipment", release="ready", blocks=[dict(id="M-device", phase="start")])
        }
        a.doc["results"] = {}
        a.facts["outputs"] = {}
        a.facts["priority"] = ["M-device", "M-self", "M-a"]
        r = a.evaluate()
        self.assertEqual([j["id"] for j in r["next"]], ["M-a", "M-01", "M-42", "M-z"])
        a.facts["priority"] = []
        r = a.evaluate()
        self.assertEqual([j["id"] for j in r["next"]], ["M-01", "M-42", "M-z", "M-a"])
        self.assertEqual(r["work"]["M-child"]["status"], "차단")

    def test_V43_worker_cannot_cross_step(self):
        self.connect()
        # The external consumer executes exactly once and only on a running permit.
        effect = self.root / "writes"
        for task in ("M-01", "M-local"):
            response = self.step(task, task, "running", ok=task == "M-01", scope=["M-01"], request="step-one")
            if response.get("permit"):
                subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-c",
                        "import sys;open(sys.argv[1],'a').write(sys.argv[2])",
                        str(effect),
                        task,
                    ],
                    check=True,
                )
                self.step(
                    task, task, "settled", request="step-one", stopped=True, queueEmpty=True, effect="applied"
                )
        self.assertEqual(effect.read_text(), "M-01")
        self.step("late", "M-local", "running", False, request="step-one")
        self.step("next", "M-02", "running", False)
        self.step("bad", "M-local", "running", False, documentHash="stale")
        self.step("bad", "M-local", "running", False, exclusive=False)
        self.call(
            "attempt", "--event", "no", "--ref", "M-local", "--phase", "running", "--proof", "fake", ok=False
        )

    def test_V47_real_queue_lost_ack_and_resume(self):
        self.connect()
        task = "M-01"
        self.assertTrue(self.step("x", task, "running")["permit"])
        self.assertFalse(self.step("y", "M-queue", "reserved")["permit"])
        proof = dict(stopped=True, queueEmpty=True, effect="none")
        # A separate worker owns a queued write. Cancel while it waits, discard its reply.
        with subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-u",
                "-c",
                "from pathlib import Path; Path('first').write_text('once'); print('ready'); "
                "Path('second').write_text('late') if input()=='go' else None",
            ],
            cwd=self.root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(), "ready")
                self.step("x", task, "stopping")
                self.step("y", "M-queue", "stopping")
                self.step("y", "M-queue", "running", False)
                child.communicate("cancel\n", timeout=8)
                self.assertEqual(child.returncode, 0)
            finally:
                if child.poll() is None:
                    child.kill()
        self.step("x", task, "unknown")
        self.step("dup", task, "running", False)
        self.assertTrue(self.step("free", "M-local", "running")["permit"])
        self.step("free", "M-local", "settled", **proof)
        self.step("y", "M-queue", "stopped", **proof)
        self.step("y", "M-queue", "settled", **proof)
        pause = self.call("pause")
        self.step("q", "M-local", "reserved", False)
        self.step("r", "M-local", "resume", False, **proof)
        self.step("x", task, "stopped", False, stopped=True, queueEmpty=False)
        self.assertTrue((self.root / "first").exists())
        self.assertFalse((self.root / "second").exists())
        self.step("x", task, "stopped", **proof)
        self.step("dup", task, "running", False)
        self.step("x", task, "settled", False, stopped=True, queueEmpty=True)
        self.step("x", task, "settled", **dict(proof, effect="applied"))
        self.step("r", "M-local", "resume", False, **proof)
        self.pause_id = pause["pauseId"]
        self.step("r", "M-local", "resume", False, authorized=False, **proof)
        self.assertFalse(self.step("r", "M-local", "resume", **proof)["paused"])
        self.step("dup", task, "running", False, request="req-x")
        self.assertTrue(self.step("new", "M-local", "running")["permit"])
        self.step("new", "M-local", "settled", **proof)
        self.assertFalse(self.call("status")["busy"])

    def test_H10_H11_V51_same_target_new_server(self):
        a = replacement()
        r = a.evaluate()
        self.assertEqual(set(r["counts"]["required"]["stale"]), {"V-01", "V-02", "V-03", "V-04", "V-05"})
        self.assertNotEqual(r["acceptance"], "수락")
        self.assertFalse(r["completion"]["complete"])
        # New observed inputs, never rewrite the earlier observation.
        for key in a.doc["results"]:
            row = deepcopy(a.facts["records"]["E-" + key])
            row["entry"].update(source="server2/" + key, supersedes=["E-" + key])
            if key == "V-05":
                row["entry"]["run"] = row["samples"][key]["run"] = "ci/18/1"
            new = "E-again-" + key
            a.facts["records"][new] = row
            a.ev[new] = row["entry"]
            a.doc["results"][key]["source"] = new
        a.capture_bindings("E-again-")
        self.assertEqual(len(a.evaluate()["counts"]["required"]["pass"]), 5)
        self.assertFalse(a.evaluate()["completion"]["complete"])
        a.add(
            "E-renew", "acceptance", scope="E-scope", target="L-41", outcome="accepted", supersedes=["E-sign"]
        )
        self.assertTrue(a.evaluate()["completion"]["complete"])
        a.doc["items"]["G-01"]["text"] = "new goal"
        self.assertFalse(a.evaluate()["completion"]["complete"])

    def test_H10_tampered_rule_and_unbounded_values(self):
        a = self.a
        k = "V-02"
        rule = a.facts["rules"][k]
        item = a.doc["items"][k]
        sample = a.facts["records"]["E-" + k]["samples"][k]
        rule.update(unit="ms", measure="wait", boundary=dict(op="<=", value=120))
        sample.update(rule=deepcopy(rule), value=105, unit="ms", definition=engine.fingerprint(item, rule))
        rule["boundary"]["value"] = 90
        entry = a.add(
            "E-check",
            "review",
            outcome="rejudge",
            summary="new rule",
            refs=["E-" + k, k],
            **core.expectation(a.doc, item),
        )
        entry.update(criteria={k: engine.fingerprint(item, rule)}, equivalent=True)
        a.doc["results"][k].update(source="E-check", status="fail")
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "fail")
        sample["rule"]["boundary"]["value"] = 119
        self.assertEqual(a.evaluate()["verdicts"][k]["status"], "stale")
        for bad in (float("nan"), float("inf"), True):
            self.assertIsNone(engine.score(rule, dict(value=bad, unit="ms")))

    def test_H12_disconnect_preserves_user_edit_even_if_record_invalid(self):
        self.call("connect", "--tool", "codex", "--tool", "claude")
        guide = self.root / "AGENTS.md"
        original = guide.read_bytes().replace(b"status", b"edited status")
        guide.write_bytes(original)
        self.record.write_text("unfinished draft")
        self.assertEqual(self.call("disconnect")["preserved"], ["AGENTS.md"])
        self.assertEqual(guide.read_bytes(), original)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "")
        self.a.write(self.root)
        self.assertEqual(self.call("status")["status"], "연결 해제")
        self.call("sync", ok=False)

    def test_H12_V52_second_edit_after_checkpoint_loss(self):
        a = self.a
        build = self.root / "build"
        build.write_text("first")
        for task in a.state["tasks"].values():
            task["outputs"]["build"]["watch"] = ["build"]
        a.write(self.root)
        self.call("connect", "--allow", "build", "--tool", "claude", "--tool", "codex", "--exclusive")
        build.write_text("second")
        self.call("signal", "--producer", "client1", "--ref", "build", "--event", "1")
        base = progress.local(self.record)
        cfg = progress.read(base / "connection.json")
        progress.sync(self.record, a.render(), a.doc, a.state, cfg, base, core)
        build.write_text("third")
        self.call("signal", "--producer", "client2", "--ref", "build", "--event", "2")
        recovered = self.call("sync")
        self.assertTrue(recovered["recovered"])
        self.assertEqual(recovered["pending"], 1)
        self.assertTrue(recovered["changedSinceRecovery"])
        self.assertTrue(self.call("sync")["saved"])
        self.assertFalse(self.call("sync")["saved"])
        self.assertEqual(self.call("status")["pending"], 0)
        events = [e for e in core.read_record(self.record)[0]["history"] if "event" in e]
        self.assertEqual([e["signals"] for e in events], [1, 1])

    def test_V50_relocated_launcher_with_facts(self):
        folder = self.root / "moved & ! % 한글"
        folder.mkdir()
        exe = Path(
            subprocess.check_output(
                [
                    sys.executable,
                    "-IB",
                    str(SCRIPTS / "dashboard.py"),
                    str(self.record),
                    "--facts",
                    str(self.root / "facts.json"),
                    "--launcher",
                ],
                text=True,
            ).strip()
        )
        for path in (self.record, exe, self.root / "facts.json"):
            path.rename(folder / path.name)
        self.assertNotIn(str(self.root / "facts.json"), (folder / exe.name).read_text())
        with subprocess.Popen(
            [str(folder / exe.name)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        ) as proc:
            try:
                target = urlsplit(proc.stdout.readline().strip())
                self.assertEqual(target.hostname, "127.0.0.1")
                c = http.client.HTTPConnection(target.netloc, timeout=5)
                c.request("GET", target.path)
                resp = c.getresponse()
                self.assertEqual(resp.status, 200)
                self.assertIn(b'"verified": true', resp.read())
                c.close()
            finally:
                proc.send_signal(signal.SIGINT)
                proc.wait(timeout=5)

    def test_V47_race_same_task_single_permit(self):
        self.connect()
        processes = []
        for event in ("first", "second"):
            self.receipts[event] = dict(
                project=self.a.doc["project"],
                rev="r1",
                target="L-41",
                by="fixture",
                authorized=True,
                documentHash=hashlib.sha256(self.record.read_bytes()).hexdigest(),
                action="구현",
                effects="temporary file",
                environment="sandbox",
                exclusive=True,
                runner="fixture",
                request="req-" + event,
                event=event,
                task="M-01",
                phase="running",
                mode="step",
                scope=["M-01"],
            )
        self.store.write_text(json.dumps(self.receipts))
        for event in self.receipts:
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-IB",
                        str(SCRIPTS / "progress.py"),
                        "attempt",
                        str(self.record),
                        "--event",
                        event,
                        "--ref",
                        "M-01",
                        "--phase",
                        "running",
                        "--proof",
                        event,
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
            )
        results = [p.communicate(timeout=12) for p in processes]
        self.assertEqual(sum(json.loads(out or err).get("permit") is True for out, err in results), 1)
        self.assertEqual(sorted(p.returncode for p in processes), [0, 1])
        self.assertEqual(self.call("status")["busyIds"], ["M-01", "M-02"])

    def test_V47_continuous_independent_branches_and_locked_scope(self):
        self.connect()
        kw = dict(request="same", mode="continuous", scope=["M-01", "M-local"])
        self.assertTrue(self.step("one", "M-01", "running", **kw)["permit"])
        self.step("one", "M-01", "stopping")
        self.step("one", "M-01", "unknown")
        self.assertTrue(self.step("two", "M-local", "running", **kw)["permit"])
        self.step("three", "M-queue", "running", False, **dict(kw, scope=["M-queue"]))
        self.step("two", "M-local", "settled", **kw, queueEmpty=True, stopped=True, effect="applied")
        self.step("one", "M-01", "settled", **kw, queueEmpty=True, stopped=True, effect="partial")
        self.step("retry", "M-01", "running", False, **kw)

    def test_V52_two_separate_clients_report_replay_and_read_only(self):
        a = self.a
        a.doc["results"].pop("V-05")
        a.ev.pop("E-V-05")
        a.facts["records"]["E-V-05"]["collect"] = True
        for task in a.state["tasks"].values():
            task["outputs"]["build"]["watch"] = ["program"]
        a.write(self.root)
        (self.root / "program").write_text("api")
        self.call(
            "connect",
            "--tool",
            "codex",
            "--tool",
            "claude",
            "--facts",
            "facts.json",
            "--allow",
            "program",
            "--exclusive",
        )
        for producer in ("first", "second"):
            self.call("signal", "--event", "ci-17", "--producer", producer, "--ref", "facts.json")
            result = self.call("sync")
            self.assertEqual(result["added"], ["E-V-05"] if producer == "first" else [])
        before = self.record.read_bytes()
        args = [sys.executable, "-IB", str(SCRIPTS / "check_design.py"), str(self.record), "--json"]
        one = json.loads(subprocess.check_output(args, text=True))
        two = ui.snapshot(self.record)
        for field in ("work", "next", "conditions", "counts", "completion"):
            self.assertEqual(one[field], two[field])
        self.assertEqual(len(one["counts"]["required"]["pass"]), 5)
        self.assertEqual(before, self.record.read_bytes())
        (self.root / "program").write_text("server-2")
        self.assertEqual(len(ui.snapshot(self.record)["counts"]["required"]["stale"]), 5)
        self.assertTrue(self.call("sync")["saved"])
        self.assertFalse(self.call("sync")["saved"])

    def test_V50_standalone_skill_and_paths(self):
        text = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
        for term in (
            "목표·범위",
            "요구·결정",
            "작업·검증",
            "변경·근거",
            "인계",
            "미저장",
            "정지",
            "실제 반영",
            "실물",
            "전체 제품",
        ):
            self.assertIn(term, text)
        self.assertTrue((SCRIPTS.parent / "examples/locker.ko.md").is_file())
        self.assertIn("--facts=facts.json", ui.launcher(self.record, True, self.root / "facts.json"))

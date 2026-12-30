# SPDX-License-Identifier: MPL-2.0
"""Offline checks for the optional per-session report launcher."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vmodel-skill/scripts"))
import stage_reports as sr


class StageReports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="report ' 상태 ")
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)

    def send(self, name, sid="main", **payload):
        return sr.respond(self.state, dict(session_id=sid, hook_event_name=name, **payload))

    def tool(self, event="PostToolUse", **kwargs):
        return self.send(event, tool_name="Bash", **kwargs)

    def stop(self, text="결과를 확인했습니다. 저장 시험을 이어갑니다. 〔계속〕", **kwargs):
        return self.send("Stop", last_assistant_message=text, **kwargs)

    def test_three_stages_require_fresh_work(self):
        self.assertEqual(self.stop(), {})
        for index in range(3):
            self.tool()
            self.assertEqual(self.stop(stop_hook_active=index > 0)["decision"], "block")
            self.assertEqual(self.stop(), {})

    def test_mixed_sessions_and_subagents(self):
        self.tool(sid="s1")
        self.assertEqual(self.stop(sid="s2"), {})
        self.assertEqual(self.stop(sid="s1", agent_id="child"), {})
        self.assertEqual(self.stop(sid="s1")["decision"], "block")
        self.tool(agent_id="other")
        self.assertEqual(self.stop(), {})

    def test_first_request_reminds_without_authorizing_or_storing_it(self):
        result = self.send("UserPromptSubmit", prompt="private user text")
        context = result["hookSpecificOutput"]["additionalContext"]
        self.assertIn("최종 결과만", context)
        self.assertNotIn("private user text", context)
        self.assertNotIn(sr.MARK, context)
        self.assertEqual(self.stop(), {})
        self.assertEqual(list(self.state.iterdir()), [])

    def test_status_uses_only_observed_evidence_before_and_after_tool(self):
        for after_tool in (False, True):
            if after_tool:
                self.tool()
            response = self.send("UserPromptSubmit", prompt="지금 멈추고 현황만 알려 줘")
            context = response["hookSpecificOutput"]["additionalContext"]
            self.assertIn("추가 조회 없이", context)
            self.assertIn("실제 조회한 대상과 경로", context)
            self.assertEqual(self.stop("중단했습니다."), {})

    def test_incoming_message_invalidates_earlier_marker(self):
        self.tool()
        self.send("UserPromptSubmit", prompt="지금 멈춰")
        self.assertEqual(self.stop(), {})
        self.tool()
        self.send("UserPromptSubmit", prompt="어디까지 했어?")
        self.assertEqual(self.stop("입력 확인. 저장 검사를 이어갑니다. 〔답변 후 계속〕")["decision"], "block")
        self.assertEqual(self.stop("입력 확인. 〔답변 후 계속〕"), {})

    def test_report_required_and_consumed(self):
        for msg in ("", None, "〔계속〕", "〔계속〕을 붙일 수 있습니다.", "완료",
                    "〔계속〕 〔계속〕", "보류 〔답변 후 계속〕", "〔답변 후 계속〕 〔계속〕"):
            self.tool()
            self.assertEqual(self.stop(msg), {})
            self.assertEqual(self.stop(), {})

    def test_failed_test_repair_and_interrupt(self):
        self.tool("PostToolUseFailure", error="test error")
        self.assertEqual(self.stop("시험 실패. 수정하고 재검증합니다. 〔계속〕")["decision"], "block")
        self.tool()
        self.tool("PostToolUseFailure", is_interrupt=True)
        self.assertEqual(self.stop(), {})

    def test_supported_tools(self):
        for tool in ("PowerShell", "mcp__lab__check"):
            self.send("PostToolUse", tool_name=tool)
            self.assertEqual(self.stop()["decision"], "block")
        self.send("PostToolUse", tool_name="Read")
        self.assertEqual(self.stop(), {})

    def test_bound_and_no_message_storage(self):
        with patch.object(sr, "LIMIT", 2):
            for _ in range(2):
                self.tool()
                self.assertEqual(self.stop()["decision"], "block")
            self.tool()
            self.assertNotIn("decision", self.stop())
        self.assertTrue(all(f.stat().st_size == 0 for f in self.state.iterdir()))

    def test_incomplete_events_and_bad_ids(self):
        for sid in ("", "../x", "a/b", None, 5):
            self.assertEqual(self.tool(sid=sid), {})
        self.assertEqual(list(self.state.iterdir()), [])

    def test_hook_command_with_spaces(self):
        options = sr.settings(self.state)
        self.assertEqual(list(options), ["hooks"])
        self.assertNotIn("PreToolUse", options["hooks"])
        def hook(name, **payload):
            args = shlex.split(options["hooks"][name][0]["hooks"][0]["command"])
            data = dict(session_id="demo", hook_event_name=name, **payload)
            output = subprocess.run(args, input=json.dumps(data), capture_output=True, text=True, check=True)
            return json.loads(output.stdout)
        hook("PostToolUse", tool_name="Bash")
        self.assertEqual(hook("Stop", last_assistant_message="완료. 다음 시험 시작. 〔계속〕")["decision"], "block")

    def test_launcher_does_not_persist_settings_or_replace_system_prompt(self):
        with patch.object(sys, "argv", ["stage_reports.py"]), patch.object(sr.shutil, "which", return_value="claude"), \
                patch.object(sr.subprocess, "call", return_value=0) as cli:
            self.assertEqual(sr.main(), 0)
        args = cli.call_args.args[0]
        self.assertEqual(args[:2], ["claude", "--settings"])
        self.assertEqual(args[3:], ["--append-system-prompt", sr.instructions()])
        cmd = json.loads(args[2])["hooks"]["Stop"][0]["hooks"][0]["command"]
        self.assertFalse(Path(shlex.split(cmd)[-1]).exists())


if __name__ == "__main__":
    unittest.main()

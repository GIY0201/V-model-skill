# SPDX-License-Identifier: MPL-2.0
"""Run from any directory with python3 -B tests/test_dashboard.py."""
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "vmodel-skill/scripts/dashboard.py"
spec = importlib.util.spec_from_file_location("dashboard", CLI)
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
EXAMPLE = ROOT / "examples/locker.ko.md"
CAFE = ROOT / "examples/handover.ko.md"
RAW = EXAMPLE.read_text(encoding="utf-8")


class Render(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="V model ' $ ")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "프로젝트 & 설계.md"
        self.path.write_text(RAW, encoding="utf-8")

    def change(self, old, new):
        self.assertIn(old,RAW)
        self.path.write_text(RAW.replace(old,new),encoding="utf-8")

    def run_cli(self, *args, expected=0):
        r = subprocess.run([sys.executable, "-I", str(CLI), str(self.path), *args],
                           cwd=self.folder, capture_output=True, encoding="utf-8", timeout=15)
        self.assertEqual(r.returncode,expected,r.stderr)
        return r.stdout

    def test_feature_not_project(self):
        d = json.loads(self.run_cli("--json"))
        self.assertEqual([[s["modes"] for s in f["cases"]] for f in d["features"]],
                         [[["sequence","activity"]]*2,[["sequence","state"]]*2])
        s=d["features"][1]["cases"][1]["steps"][1]
        self.assertEqual((s["kind"],s["change"][1],s["tests"]),("missing","개방 미확인",["V-missing"]))
        self.assertEqual(d["verdicts"]["V-missing"]["status"],"blocked")
        self.assertEqual(ui.snapshot(CAFE)["features"][0]["cases"][2]["steps"][1]["kind"],"unsent")
        self.assertEqual(len(d["groups"]),1)
        self.assertEqual(self.path.read_text(encoding="utf-8"),RAW)

    def test_fault_paths(self):
        paths = ui.snapshot(ROOT / "examples/irrigation.ko.md")["features"][0]["cases"]
        self.assertEqual([c["modes"] for c in paths], [["sequence","state"]]*4)
        self.assertEqual(paths[1]["steps"][2]["change"][1], "정지 확인·잠금")
        self.assertEqual(paths[2]["steps"][2]["change"][1], "정지 미확인·잠금")
        self.assertEqual(paths[2]["steps"][2]["kind"], "missing")
        self.assertEqual(paths[3]["steps"][0]["tests"], ["V-04","V-11"])
        self.assertFalse(any("해제" in s["event"] for c in paths for s in c["steps"]))

    def test_diagram_captions_do_not_change_evidence(self):
        before = ui.snapshot(self.path)
        captions = before["diagram"]
        self.assertEqual(captions["nodes"]["D-lock"]["name"], "문 열림 확인")
        self.assertEqual(captions["links"]["개방 요청"], "문 열기 요청")
        self.assertEqual(captions["terms"], {})
        self.assertEqual(before["links"][2]["label"], "개방 요청")
        self.assertIn("문 감지 장치", before["items"]["D-lock"]["text"])
        self.assertEqual(RAW, (ROOT / "vmodel-skill/examples/locker.ko.md").read_text(encoding="utf-8"))
        self.path.write_text(RAW[:RAW.index("## 구성도")] + RAW[RAW.index("```vmodel"):], encoding="utf-8")
        after = ui.snapshot(self.path)
        self.assertEqual(after["diagram"], dict(nodes={}, links={}, terms={}))
        for field in ("items", "groups", "links", "features", "candidates", "verdicts", "counts", "completion"):
            self.assertEqual(before[field], after[field], field)

    def test_diagram_terms_and_bad_captions(self):
        plant = ui.snapshot(ROOT / "examples/irrigation.ko.md")
        self.assertEqual(plant["diagram"]["terms"]["ms"], "1초의 1,000분의 1")
        table = "| 구성도 용어 | 뜻 |\n|---|---|\n| 예시 | 화면에 나오지 않는 말 |\n"
        self.path.write_text(RAW+"\n```markdown\n"+table+"```\n", encoding="utf-8")
        self.assertEqual(ui.snapshot(self.path)["diagram"]["terms"], {})
        self.path.write_text(RAW+"\n"+table+table, encoding="utf-8")
        data = ui.snapshot(self.path)
        self.assertIn("중복", data["diagram"]["warning"])
        self.assertEqual(data["verdicts"], ui.snapshot(EXAMPLE)["verdicts"])

    def test_no_fabrication(self):
        d=ui.snapshot(ROOT/"validation/v1.2.0/irrigation.md")
        self.assertEqual(d["features"],[])
        self.assertTrue(d["links"] and all(e["unknown"] for e in d["links"]))
        self.path.write_text(RAW[RAW.index("```vmodel"):],encoding="utf-8")
        self.assertFalse(ui.snapshot(self.path)["features"])  # flows are not a timeline

    def test_local_and_single_path(self):
        self.change("코드 일치?=아니요","-")
        self.assertEqual(ui.snapshot(self.path)["features"][0]["cases"][0]["modes"],["sequence"])
        local="\n### Local\n| Scenario | From | Event | To | Via | If | State | V |\n|---|---|---|---|---|---|---|---|\n| a | D-ui | display | - | - | - | - | - |\n"
        self.path.write_text(RAW+local,encoding="utf-8")
        self.assertEqual(ui.snapshot(self.path)["features"][-1]["cases"][0]["modes"],["steps"])
        self.path.write_text(RAW+'\n```markdown\n'+local+'```\n',encoding="utf-8")
        self.assertEqual(len(ui.snapshot(self.path)["features"]),2)

    def test_bad_data_rejected(self):
        for before,after in [
            ("V-code |","V-none |"),("I-door |","I-auth |"),("D-ui |","D-alien |"),
            ("응답 대기 → 개방 확인","기타 → 개방 확인"),
            ("코드 일치?=아니요","코드 일치?=예"),
            ('"designRev":"r1"','"designRev":"r2"'),
            ('"children":["D-ui"','"children":["N-app"'),
            ('"children":["D-ui"','"children":["D-ui","D-ui"'),
            ('"from":"D-lock"','"from":"D-api"'),
            ('"schema":3','"schema":3,"schema":3'),
            ('"schema":3','"schema":7')]:
            with self.subTest(after=after):
                self.change(before,after)
                with self.assertRaises(ValueError):
                    ui.snapshot(self.path)

    def test_status(self):
        doc,raw,span=ui.core.read_record(self.path)
        doc["target"]="target-1"
        doc["results"]={"V-code":dict(target="target-1",basis="r1",env="모의",status="pass",source="run-01")}
        def verdict():
            self.path.write_text(raw[:span[0]]+json.dumps(doc)+"\n"+raw[span[1]:],encoding="utf-8")
            return ui.snapshot(self.path)["verdicts"]["V-code"]["status"]
        self.assertEqual(verdict(),"stale")  # label alone cannot prove a run
        doc["results"]["V-code"]["source"]="E-404"
        self.assertEqual(verdict(),"stale")
        doc["results"]["V-code"].update(source="run-01",target="target-2")
        self.assertEqual(verdict(),"stale")

    def test_safe_export(self):
        injection="</script><script>globalThis.bad=1</script>"
        self.change("코드 입력",injection)
        target=self.folder/"out.html"
        self.run_cli("-o",str(target))
        html=target.read_text(encoding="utf-8")
        self.assertNotIn(injection,html)
        self.assertNotIn("__VMODEL_SNAPSHOT__",html)
        self.assertNotRegex(html,r'<script[^>]+src=')
        self.assertIn(injection,json.loads(re.search('id="project-record"[^>]*>(.*?)</script>',html)[1])["features"][0]["cases"][0]["steps"][0]["event"])
        self.run_cli("-o",str(target),expected=2)
        self.assertEqual(target.read_text(encoding="utf-8"),html)

    def test_server(self):
        with ui.server(self.path) as server:
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                def fetch(url):
                    with urllib.request.urlopen(url, timeout=5) as response:
                        self.assertEqual(response.getheader("Cache-Control"),"no-store")
                        return json.loads(re.search('id="project-record"[^>]*>(.*?)</script>',response.read().decode())[1])
                before=fetch(server.url)
                self.change("코드 입력","새 코드 입력")
                after=fetch(server.url)
                self.assertNotEqual(before["digest"],after["digest"])
                self.assertEqual(after["features"][0]["cases"][0]["steps"][0]["event"],"새 코드 입력")
                for url in [server.url+"design.md",server.url+"../"]:
                    with self.assertRaises(urllib.error.HTTPError) as err:
                        fetch(url)
                    with err.exception as response:
                        self.assertEqual(response.code,404)
                        response.read()
                self.change("V-code |","V-bad |")
                with self.assertRaises(urllib.error.HTTPError) as err:
                    fetch(server.url)
                with err.exception as response:
                    self.assertEqual(response.code,422)
                    response.read()
            finally:
                server.shutdown()
                worker.join(5)

    def test_launcher(self):
        self.run_cli("--launcher")
        out=next(self.folder.glob("VModel.*"))
        self.run_cli("--launcher",expected=2)
        if sys.platform!="win32":
            subprocess.run(["/bin/sh","-n",str(out)],check=True)
            self.assertTrue(out.stat().st_mode & 0o100)
        self.assertIn('cd /d "%~dp0"',ui.launcher(self.path,True))
        self.assertIn('%%',ui.launcher(self.folder/"a%data%.md",True))
        self.assertEqual(self.path.read_text(encoding="utf-8"),RAW)


if __name__=="__main__":
    unittest.main(verbosity=2)

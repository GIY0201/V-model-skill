# SPDX-License-Identifier: MPL-2.0
"""Run with the candidate ZIP on native Windows, macOS or Linux. No network except loopback."""

from pathlib import Path
import hashlib
import http.client
import json
import os
import platform
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from zipfile import ZipFile

EXPECTED = "258b883da197de6583603fdb31654a929451073e88a8fa2137f06746c4121033"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def probe(archive):
    check(hashlib.sha256(archive.read_bytes()).hexdigest() == EXPECTED, "wrong installation ZIP")
    ext = {"Windows": "bat", "Linux": "sh", "Darwin": "command"}[platform.system()]
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        with ZipFile(archive) as z:
            z.extractall(root)
        skill = root / "vmodel-skill"
        project = root / "A ! % 한글 &"
        project.mkdir()
        record = project / "계획 ! 100% &.md"
        sample = (skill / "examples/locker.ko.md").read_bytes()
        record.write_bytes(sample)
        facts = project / "확인 ! 100% &.json"
        facts.write_text(json.dumps(dict(project="무인 보관함 수령", target="test-output")), encoding="utf-8")
        env = dict(
            os.environ, VMODEL_HOME=str(root / "state"), VMODEL_NO_BROWSER="1", PYTHONIOENCODING="utf-8"
        )
        for stage, code in (("design", 0), ("complete", 1)):
            trial = subprocess.run([
                sys.executable, "-IB", str(skill / "scripts/review.py"),
                str(skill / "examples/lesson.ko.md"), "--facts", str(skill / "examples/lesson.facts.json"),
                "--stage", stage, "--json", "--export", str(root / stage)
            ], env=env, cwd=project, capture_output=True, timeout=20)
            check(trial.returncode == code, "review exit " + str(trial.returncode))
            view = json.loads(trial.stdout)
            check(view["example"] and not view["executed"] and not view["executionAuthorized"], "review mode")
            check(view["gate"]["passed"] == (code == 0), "example gate")
            check(json.loads((root / stage / "trace.json").read_bytes()) == view, "trace export")
        # No raw facts means no passing verdicts. Project-local facts need to resolve after relocation.
        result = subprocess.run(
            [
                sys.executable,
                "-IB",
                str(skill / "scripts/dashboard.py"),
                str(record),
                "--facts",
                str(facts),
                "--launcher",
            ],
            env=env,
            capture_output=True,
            timeout=10,
        )
        check(result.returncode == 0, "launcher creation " + result.stderr.decode("utf-8", "replace")[-512:])
        project = project.rename(root / "B & % ! 한글")
        exe = project / ("VModel." + ext)
        check(exe.is_file(), "expected native launcher")
        observations = []
        startup = []
        for i in range(2):
            windows = os.name == "nt"
            cmd = ["cmd.exe", "/d", "/c", exe.name] if windows else [str(exe)]
            started = time.monotonic()
            print(f"Starting {ext} attempt {i + 1}", file=sys.stderr, flush=True)
            with subprocess.Popen(
                cmd,
                cwd=project,
                env=env,
                stdout=subprocess.PIPE,
                stderr=None,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0,
            ) as proc:
                try:
                    results = queue.Queue()
                    threading.Thread(target=lambda: results.put(proc.stdout.readline()), daemon=True).start()
                    url = urlsplit(results.get(timeout=65).decode().strip())
                    startup.append(round(time.monotonic() - started, 3))
                    check(url.hostname == "127.0.0.1", "not loopback")
                    client = http.client.HTTPConnection("127.0.0.1", url.port, timeout=4)
                    client.request("GET", url.path)
                    response = client.getresponse()
                    body = response.read()
                    client.close()
                    check(response.status == 200 and b"Figtree Project Authors" in body, "load or notices")
                    check((project / record.name).read_bytes() == sample, "document changed")
                    observations.append(response.status)
                finally:
                    if proc.poll() is None:
                        if windows:
                            try:
                                proc.send_signal(signal.CTRL_BREAK_EVENT)
                                proc.wait(timeout=4)
                            except (OSError, subprocess.TimeoutExpired):
                                if proc.poll() is None:
                                    subprocess.run(
                                        ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                                        capture_output=True,
                                        timeout=6,
                                        check=True,
                                    )
                        else:
                            proc.send_signal(signal.SIGINT)
                            try:
                                proc.wait(timeout=8)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                                raise
                        proc.wait(timeout=6)
        return dict(
            zip=EXPECTED,
            host=platform.system(),
            version=platform.release(),
            python=platform.python_version(),
            launcher=ext,
            afterMove=observations,
            startupSeconds=startup,
            readOnly=True,
            automaticBrowser=False,
        )


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1])), indent=2))

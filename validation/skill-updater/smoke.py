# SPDX-License-Identifier: MPL-2.0
"""Run with python3 -I validation/skill-updater/smoke.py. Does not contact GitHub or schedule jobs."""

import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

if not sys.flags.isolated or not __debug__:
    raise SystemExit("use python3 -I without -O")
with tempfile.TemporaryDirectory(prefix="skill smoke 한글 ") as td:
    home = Path(td)
    os.environ.update(HOME=td, USERPROFILE=td, XDG_CONFIG_HOME=td + "/.config")
    os.environ.pop("VMODEL_HOME", None)
    program = Path(__file__).resolve().parents[2] / "dist/release-v1.5.3/skill-updater.pyz"
    sys.path.insert(0, str(program))
    import manager
    import packages
    import scheduler

    assert str(program) in str(manager.__file__)
    events = []

    def collect(*command):
        events.append(command)
        if "bootstrap" in command:
            subprocess.run(["/usr/bin/plutil", "-lint", str(command[-1])], check=True)
        if "/Query" in command:
            from xml.sax.saxutils import escape

            argv = scheduler.Schedule(home, home / ".agents/skill-updater/skill-updater.pyz").argv
            xml = (
                "<Task><Actions><Exec><Command>"
                + escape(argv[0])
                + "</Command><Arguments>"
                + escape(subprocess.list2cmdline(argv[1:]))
                + "</Arguments></Exec></Actions></Task>"
            )
            return subprocess.CompletedProcess(command, 0, xml.encode("utf-16"))
        return subprocess.CompletedProcess(command, 0, b"")

    scheduler.invoke = collect

    def no_network(*args, **kwargs):
        raise AssertionError("unexpected network request")

    packages.fetch = no_network

    def cli(*args, code=0):
        sys.argv = [str(program), *args]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                runpy.run_path(str(program), run_name="__main__")
            except SystemExit as err:
                assert err.code == code, (args, err.code, buf.getvalue())
        out = json.loads(buf.getvalue())
        print(*args, [(r.get("version"), r["result"]) for r in out])
        return out

    assert not cli("status")
    assert not (home / ".agents").exists()
    cli("enable")
    installed = home / ".agents/skills/vmodel-skill"
    assert (home / ".agents/skill-updater/skill-updater.pyz").read_bytes() == program.read_bytes()
    out = subprocess.check_output(
        [
            sys.executable,
            "-I",
            str(installed / "scripts/check_design.py"),
            str(installed / "examples/locker.ko.md"),
            "--json",
        ]
    )
    assert json.loads(out)["errors"] == []
    created = len(events)
    assert created > 0
    cli("enable")
    assert len(events) == created
    m, files, old = manager.bootstrap(program, None)
    files["SKILL.md"] = files["SKILL.md"].replace(b'"1.5.3"', b'"1.5.4"')
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as zz:
        for key, content in files.items():
            zz.writestr("vmodel-skill/" + key, content)
    raw = z.getvalue()
    new = dict(m, version="1.5.4", sha256=packages.digest(raw))
    api = "https://api.github.com/repos/" + m["repo"] + "/releases"
    bodies = {api + "/assets/123": json.dumps(new).encode(), api + "/assets/124": raw}
    assets = [
        dict(
            name=packages.filename(new) + suffix,
            state="uploaded",
            id=i,
            size=len(data),
            digest="sha256:" + packages.digest(data),
        )
        for i, (suffix, data) in enumerate(zip((".update.json", ".zip"), bodies.values()), 123)
    ]
    rel = dict(
        url=api + "/101",
        id=101,
        tag_name="v1.5.4",
        immutable=True,
        prerelease=False,
        draft=False,
        assets=assets,
    )
    bodies[api + "/latest"] = json.dumps(rel).encode()
    packages.fetch = lambda url, *a: bodies[url]
    db = home / ".agents/skill-updater/registry.json"
    before = db.read_bytes()
    cli("check")
    assert db.read_bytes() == before
    cli("run")
    assert cli("status")[0]["version"] == "1.5.4"
    cli("rollback")
    assert cli("run")[0]["pinned"]
    cli("unpin")
    initial = manager.unchanged

    def fail_once(path, expected):
        if path == installed and b'"1.5.4"' in (path / "SKILL.md").read_bytes():
            raise OSError("simulated damaged write")
        initial(path, expected)

    with mock.patch.object(manager, "unchanged", fail_once):
        cli("run", code=1)
    assert b'"1.5.3"' in (installed / "SKILL.md").read_bytes()
    assert cli("status")[0]["version"] == "1.5.3"
    cli("run")
    cli("disable")
    assert not cli("status") and len(events) > created
    cli("enable")
    assert cli("status")[0]["version"] == "1.5.4"
    cli("disable")
    print("isolated OK", sys.version)

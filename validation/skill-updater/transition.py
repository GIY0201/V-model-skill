# SPDX-License-Identifier: MPL-2.0
"""Exercise an unchanged older updater against the candidate. Only the GitHub responses are fixtures."""

import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from unittest.mock import patch

if not sys.flags.isolated or not __debug__:
    raise SystemExit("Use python3 -IB without -O")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("previous", type=Path, help="trusted previous skill-updater.pyz")
parser.add_argument("release", type=Path, help="candidate asset directory")
args = parser.parse_args()
program = args.previous.resolve(strict=True)
sys.path.insert(0, str(program))
import manager
import packages
import scheduler

assert str(program) in str(manager.__file__)
spec, = args.release.glob("vmodel-skill-v*.update.json")
new = json.loads(spec.read_bytes())
version = new["version"]
archive = spec.with_name(packages.filename(new) + ".zip")
payload = packages.unpack(new, archive.read_bytes())
api = "https://api.github.com/repos/" + new["repo"] + "/releases"
assets = []
bodies = {}
for index, path in enumerate((spec, archive), 1):
    raw = path.read_bytes()
    bodies[api + "/assets/" + str(index)] = raw
    assets.append(dict(id=index, name=path.name, size=len(raw), state="uploaded",
                       digest="sha256:" + hashlib.sha256(raw).hexdigest()))
bodies[api + "/latest"] = json.dumps(dict(
    tag_name="v" + version, draft=False, prerelease=False, immutable=True,
    id=100, url=api + "/100", assets=assets)).encode()

with tempfile.TemporaryDirectory(prefix="upgrade ") as td:
    home = Path(td).resolve()
    os.environ.update(HOME=str(home), USERPROFILE=str(home), VMODEL_HOME=str(home / "state"),
                      XDG_CONFIG_HOME=str(home / "config"))
    installed = home / ".agents/skills/vmodel-skill"
    source, original, _ = manager.bootstrap(program, None)
    name = source["skill"]
    assert name == new["skill"]
    calls = []
    def read(url, *unused):
        calls.append(url)
        return bodies[url]

    def cli(*options, code=0):
        stdout = io.StringIO()
        with patch.object(sys, "argv", [str(program), *options]), redirect_stdout(stdout):
            try:
                runpy.run_path(str(program), run_name="__main__")
            except SystemExit as e:
                assert e.code == code, (options, e.code, stdout.getvalue())
            else:
                raise AssertionError("no exit status")
        row, = json.loads(stdout.getvalue())
        return row

    with patch.object(packages, "fetch", read), patch.object(scheduler, "invoke") as scheduler_call:
        # Seed an already enrolled copy using the unchanged manager. Never register an OS job.
        m = manager.Manager(home, program)
        with m.session():
            m.swap(dict(manager.info(source, original), progress=str(home / "state"),
                        pinned=False, result="enrolled"), original)
        assert cli("status")["version"] == source["version"]
        cli("pin")
        assert cli("daily")["pinned"] and not calls
        cli("unpin")
        path = installed / "SKILL.md"
        old = path.read_bytes()
        path.write_bytes(old + b"local edit")
        assert cli("check", code=1)["version"] == source["version"] and not calls
        path.write_bytes(old)
        registered = (home / ".agents/skill-updater/registry.json")
        before = registered.read_bytes()
        assert cli("check")["result"].endswith(version) and registered.read_bytes() == before
        calls.clear()
        row = cli("daily")
        assert row["version"] == version and row["backup"] == source["version"]
        assert calls == [api + "/latest", api + "/assets/1", api + "/assets/2"]
        packages.unchanged(installed, packages.fingerprints(payload))
        calls.clear()
        assert cli("daily") == row and not calls
        restored = cli("rollback")
        assert restored["version"] == source["version"] and restored["pinned"]
        packages.unchanged(installed, packages.fingerprints(original))
        scheduler_call.assert_not_called()
        print(source["version"], "->", version, "check, daily, same-day skip, pin, edits, rollback OK")

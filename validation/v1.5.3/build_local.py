# SPDX-License-Identifier: MPL-2.0
"""Build the stable 1.5.3 archives locally using the preceding release's checks."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("v151_build", HERE.parent / "v1.5.1/build_local.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)
base.HERE = HERE
base.VERSION = VERSION = "1.5.3"
base.ZIP = ZIP = f"vmodel-skill-v{VERSION}.zip"
base.WHEEL = f"vmodel_skill-{VERSION}-py3-none-any.whl"
base.TAR = f"vmodel_skill-{VERSION}.tar.gz"
base.SKILL_FILES = SKILL_FILES = [*base.SKILL_FILES, "vmodel-skill/scripts/stage_reports.py",
    "vmodel-skill/scripts/assurance.py", "vmodel-skill/scripts/live_checks.py",
    "vmodel-skill/references/assurance.md"]
base.TESTS = [*base.TESTS, "tests/test_stage_reports.py", "tests/test_assurance.py", "tests/test_live_checks.py"]
base.__doc__ = __doc__
pack, sha = base.pack, base.sha
original_inspect = base.inspect


def inspect(files):
    original_inspect(files)
    front = files["vmodel-skill/SKILL.md"].split(b"\n---\n", 1)[0].splitlines()
    base.check(b'  channel: "stable"' in front, "정식 채널 확인 필요")


base.inspect = inspect
if __name__ == "__main__":
    sys.exit(base.main())

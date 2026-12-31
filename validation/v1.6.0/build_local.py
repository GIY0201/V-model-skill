# SPDX-License-Identifier: MPL-2.0
"""Build both installation archives, plus the full Python distribution."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "updater"))
from distribution import managed

spec = spec_from_file_location("v153_build", HERE.parent / "v1.5.3/build_local.py")
previous = module_from_spec(spec)
spec.loader.exec_module(previous)
base = previous.base
base.HERE = HERE
base.VERSION = VERSION = "1.6.0"
ZIP = f"vmodel-skill-v{VERSION}.zip"
base.ZIP = FULL = f"vmodel-skill-full-v{VERSION}.zip"
base.WHEEL = f"vmodel_skill-{VERSION}-py3-none-any.whl"
base.TAR = f"vmodel_skill-{VERSION}.tar.gz"
base.SKILL_FILES = SKILL_FILES = [*base.SKILL_FILES, *(
    "vmodel-skill/examples/" + item for item in (
        "lesson.ko.md", "lesson.facts.json", "lesson.raw.jsonl", "lesson.py", "lesson_adapter.py"
    )
)]
base.SKILL_FILES = SKILL_FILES = [*base.SKILL_FILES, *(
    "vmodel-skill/" + name for name in (
        "scripts/review.py", "scripts/review_export.py", "scripts/coverage_xml.py",
        "references/review.md", "examples/lesson.review.json")
)]
base.TESTS = [*base.TESTS, "tests/test_candidate.py", "tests/test_review.py"]
base.__doc__ = __doc__
sha, inspect = base.sha, base.inspect


def installation(tree):
    prefix = base.SKILL + "/"
    if set(tree) != set(SKILL_FILES):
        raise ValueError("Unexpected skill files")
    files = managed({k[len(prefix):]: data for k, data in tree.items()})
    return {prefix + k: data for k, data in files.items()}


def pack(path, tree):
    files = installation(tree)
    base.pack(path, files)
    base.compare(files, base.read_archive(path), "managed ZIP")


def main():
    if "--check" in sys.argv:
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            pack(Path(temp) / ZIP, base.filemap(base.ROOT, SKILL_FILES))
        return base.main()
    path = base.OUT / ZIP
    base.check(not path.exists(), "기존 배포물 보존")
    code = base.main()
    if code:
        return code
    tree = base.read_archive(base.OUT / FULL)
    pack(path, tree)
    report = HERE / "build.json"
    data = json.loads(report.read_text(encoding="utf-8"))
    data["archives"][ZIP] = sha(path.read_bytes())
    data["managed"] = {k: sha(v) for k, v in sorted(installation(tree).items())}
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(ZIP, data["archives"][ZIP])
    return 0


if __name__ == "__main__":
    sys.exit(main())

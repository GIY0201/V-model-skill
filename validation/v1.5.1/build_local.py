#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Build and verify the 1.5.1 distribution locally. This program never publishes.

It is deliberately narrower than the release harness in validation/v1.4.0/verify.py: it
builds the archives, proves their contents equal the working tree, and runs the regression
suite from the extracted copy. The release audit (coverage.json, facts.json, signed review,
the design record's own verdicts) belongs with the publication decision and is not done here.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "dist"
VERSION = "1.5.1"
SKILL = "vmodel-skill"
ZIP = f"{SKILL}-v{VERSION}.zip"
WHEEL = f"vmodel_skill-{VERSION}-py3-none-any.whl"
TAR = f"vmodel_skill-{VERSION}.tar.gz"

# Only ship known files. No user settings, local state, build output or example reports.
RESOURCES = """LICENSE SKILL.md assets/THIRD_PARTY_NOTICES.txt assets/dashboard.html assets/design-record.md
 examples/locker.ko.md examples/locker.form4.ko.md examples/locker.form4.facts.json examples/locker.form4.receipts.json
 references/checks.md references/dashboard.md references/design-workflow.md references/evidence.md
 references/execution-control.md references/execution-modes.md references/progress.md references/using-the-skill.md
 scripts/check_design.py scripts/dashboard.py scripts/evaluation.py scripts/progress.py scripts/records.py""".split()
SKILL_FILES = [f"{SKILL}/{p}" for p in RESOURCES]
TESTS = """tests/test_examples.py tests/test_dashboard.py tests/test_management.py
 tests/test_lifecycle.py tests/test_preflight.py tests/test_currency.py tests/test_evidence_regression.py tests/fixtures/review.json""".split()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def filemap(root, names):
    result = {}
    for name in names:
        p = root / name
        check(p.resolve() == p and p.is_file(), f"파일 또는 경로 확인 · {name}")
        result[name] = p.read_bytes()
    return result


def pack(path, files):
    with ZipFile(path, "x") as z:
        for name, data in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def read_archive(path, prefix=""):
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path) as t:
            pairs = [
                (m.name[len(prefix) :], t.extractfile(m).read())
                for m in t
                if m.isfile() and m.name.startswith(prefix)
            ]
    else:
        with ZipFile(path) as z:
            pairs = [
                (n[len(prefix) :], z.read(n))
                for n in z.namelist()
                if n.startswith(prefix) and not n.endswith("/")
            ]
    check(len(pairs) == len(dict(pairs)), f"중복 파일 · {path.name}")
    return dict(pairs)


def compare(expected, real, label):
    different = [n for n in sorted(set(expected) | set(real)) if expected.get(n) != real.get(n)]
    check(not different, f"{label} 파일 차이 · " + ", ".join(different))


def run(cwd, *args, env=None):
    p = subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=600
    )
    if p.returncode:
        raise ValueError(" ".join(map(str, args[:4])) + "\n" + (p.stdout + "\n" + p.stderr)[-2000:])
    return p.stdout + p.stderr


def inspect(files):
    """The shipped skill must name its own version and carry its notices."""
    name = SKILL + "/SKILL.md"
    check(('  version: "' + VERSION + '"').encode() in files[name], name + " 버전 오류")
    check(files[SKILL + "/LICENSE"].startswith(b"Mozilla Public License Version 2.0"), "MPL")
    key = SKILL + "/assets/THIRD_PARTY_NOTICES.txt"
    text = files[key].decode()
    for token in ("@astryxdesign/core", "@stylexjs/stylex", "SIL OPEN FONT LICENSE"):
        check(token in text, key + " · " + token)
    encoded = text.replace("&", "&amp;").replace("<", "&lt;").encode()
    check(encoded in files[SKILL + "/assets/dashboard.html"], "고지 원문과 HTML 불일치")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true", help="leave the work directory for inspection")
    parser.add_argument(
        "--check", action="store_true", help="verify a temporary build without copying to dist"
    )
    args = parser.parse_args()
    started = datetime.now(timezone.utc).isoformat()
    skill = filemap(ROOT, SKILL_FILES)
    inspect(skill)
    check(
        b'version = "' + VERSION.encode() + b'"' in (ROOT / "pyproject.toml").read_bytes(),
        "pyproject 버전 오류",
    )
    present = sorted(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / SKILL).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    check(present == sorted(SKILL_FILES), "설치 폴더의 파일 목록이 달라졌습니다 · " + str(present))

    temp = tempfile.mkdtemp(prefix="vmodel 1.5.1 빌드 ")
    work = Path(temp).resolve()
    try:
        folder = work / "out"
        folder.mkdir()
        print("1/4 · 스킬 ZIP", flush=True)
        pack(folder / ZIP, skill)
        compare(skill, read_archive(folder / ZIP), "스킬 ZIP")
        print("2/4 · wheel과 sdist", flush=True)
        run(ROOT, "uv", "build", "--offline", "--out-dir", str(folder))
        dist = read_archive(folder / WHEEL, "vmodel_skill/")
        compare(
            dict({"__init__.py": (ROOT / "python/vmodel_skill/__init__.py").read_bytes()}, **skill),
            dist,
            "wheel",
        )
        tree = read_archive(folder / TAR, "vmodel_skill-" + VERSION + "/")
        compare(skill, {k: v for k, v in tree.items() if k.startswith(SKILL + "/")}, "sdist")
        check(
            not any(k.startswith(".") or "__pycache__" in k or k.endswith(".pyc") for k in tree),
            "개인 설정 또는 캐시",
        )
        meta = read_archive(folder / WHEEL)["vmodel_skill-" + VERSION + ".dist-info/METADATA"]
        check(("Version: " + VERSION).encode() in meta.splitlines(), "배포 메타데이터 차이")
        print("3/4 · 추출한 사본에서 회귀 시험", flush=True)
        root = work / "source"
        (root / SKILL).mkdir(parents=True)
        with ZipFile(folder / ZIP) as z:
            z.extractall(root)
        support = [
            "LICENSE",
            "examples/locker.ko.md",
            "examples/irrigation.ko.md",
            "validation/v1.2.0/irrigation.md",
            "validation/v1.3.0/design.md",
        ]
        support += [p.name for p in ROOT.glob("README*.md")]
        support += [str(p.relative_to(ROOT)) for p in (ROOT / "docs/images").glob("*.svg")]
        for name in TESTS + support:
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, dest)
        for locale in ("ko", "en", "ja", "zh-CN"):
            shutil.copy2(ROOT / f"examples/handover.{locale}.md", root / f"examples/handover.{locale}.md")
        env = dict(os.environ, VMODEL_HOME=str(work / "state"), PYTHONDONTWRITEBYTECODE="1")
        suites = {}
        for label, py in (("3.9", sys.executable), ("3.14", shutil.which("python3.14"))):
            if not py:
                suites[label] = "미실행 · 해석기 없음"
                continue
            log = run(
                root / "tests",
                py,
                "-B",
                "-c",
                r"""
import json, unittest
def ids(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from ids(t)
        else:
            yield t.id()
suite = unittest.defaultTestLoader.discover(".")
names = list(ids(suite))
result = unittest.TextTestRunner().run(suite)
assert result.wasSuccessful() and not result.skipped and result.testsRun == len(names)
print(json.dumps(names))
""",
                env=env,
            )
            names = json.loads(log.splitlines()[0])
            check(len(names) >= 75 and len(set(names)) == len(names), "회귀 누락·중복")
            check(all(any(f".test_T{i:02}_" in n for n in names) for i in range(1, 21)), "시나리오 누락")
            suites[label] = f"{len(names)} passed"
        check(not (work / "state").exists(), "시험이 로컬 상태를 남김")
        print("4/4 · 추출한 사본의 검사기와 현황판", flush=True)
        sample = root / SKILL / "examples/locker.ko.md"
        data = json.loads(
            run(
                root,
                sys.executable,
                "-IB",
                str(root / SKILL / "scripts/check_design.py"),
                str(sample),
                "--json",
                env=env,
            )
        )
        check(not data["errors"] and len(data["features"]) == 2, "추출본 검사기 오류")
        html = work / "locker.html"
        run(
            root,
            sys.executable,
            "-IB",
            str(root / SKILL / "scripts/dashboard.py"),
            str(sample),
            "-o",
            str(html),
            env=env,
        )
        check(b"Figtree Project Authors" in html.read_bytes(), "현황판 고지 누락")
        compare(skill, filemap(ROOT, SKILL_FILES), "빌드 중 원본 변경")
        compare(filemap(root, TESTS), filemap(ROOT, TESTS), "빌드 중 시험 변경")
        if args.check:
            print(suites)
            return 0
        OUT.mkdir(exist_ok=True)
        for name in (ZIP, WHEEL, TAR):
            target = OUT / name
            check(not target.exists(), f"기존 배포물 보존 · {name}")
        for name in (ZIP, WHEEL, TAR):
            with (OUT / name).open("xb") as target:
                target.write((folder / name).read_bytes())
        report = dict(
            version=VERSION,
            started=started,
            finished=datetime.now(timezone.utc).isoformat(),
            published=False,
            note="로컬 빌드 전용. GitHub Release와 PyPI 게시는 별도 결정.",
            archives={name: sha((OUT / name).read_bytes()) for name in (ZIP, WHEEL, TAR)},
            skill={k: sha(v) for k, v in sorted(skill.items())},
            suites=suites,
        )
        (HERE / "build.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps({k: report[k] for k in ("archives", "suites")}, ensure_ascii=False, indent=2))
        return 0
    finally:
        if args.keep:
            print("작업 폴더 보존 · " + str(work), file=sys.stderr)
        else:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

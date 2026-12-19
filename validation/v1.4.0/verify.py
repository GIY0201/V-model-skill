#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Build a local distribution from an explicit source list. This program never publishes."""

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "dist"
RESULT = HERE / "results.json"
VERSION = "1.4.0"
PREVIOUS = "0283f2c15e146c86d104e2dd46a8f85857cdd90ede5574d4c2081565abe8d846"
SKILL = "vmodel-skill"
ZIP = f"{SKILL}-v{VERSION}.zip"
SOURCE = f"{SKILL}-source-v{VERSION}.zip"
WHEEL = f"vmodel_skill-{VERSION}-py3-none-any.whl"
TAR = f"vmodel_skill-{VERSION}.tar.gz"
README = "README.md README.en.md README.ja.md README.zh-CN.md".split()
# Only ship known files. In particular no user settings, example reports or local working state.
RESOURCES = """LICENSE SKILL.md assets/THIRD_PARTY_NOTICES.txt assets/dashboard.html assets/design-record.md
 examples/locker.ko.md references/checks.md references/dashboard.md references/design-workflow.md
 references/execution-modes.md references/progress.md references/using-the-skill.md
 scripts/check_design.py scripts/dashboard.py scripts/evaluation.py scripts/progress.py scripts/records.py""".split()
SKILL_FILES = [f"{SKILL}/{p}" for p in RESOURCES]
SOURCES = (
    SKILL_FILES
    + README
    + """.github/workflows/launchers.yml .github/workflows/publish.yml
 LICENSE PYPI.md PUBLISH.ko.md README.ko.md pyproject.toml python/vmodel_skill/__init__.py
 tests/test_examples.py tests/test_dashboard.py tests/test_management.py tests/test_lifecycle.py tests/test_preflight.py tests/fixtures/review.json
 examples/irrigation.ko.md examples/locker.ko.md validation/v1.2.0/irrigation.md validation/v1.3.0/design.md
 validation/v1.4.0/verify.py validation/v1.4.0/launcher_probe.py dashboard/README.md dashboard/browser-test.mjs dashboard/bundle.mjs dashboard/index.html
 dashboard/package.json dashboard/package-lock.json dashboard/tsconfig.json dashboard/vite.config.mjs
 dashboard/src/main.tsx dashboard/src/visuals.tsx dashboard/src/astryx-themes.js dashboard/src/model.ts
 dashboard/notices/Astryx.txt dashboard/notices/StyleX.txt""".split()
)
for locale in ("ko", "en", "ja", "zh-CN"):
    SOURCES.extend(
        [
            f"examples/handover.{locale}.md",
            f"docs/images/banner.{locale}.svg",
            f"docs/images/v-model.{locale}.svg",
        ]
    )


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


def manifest(files):
    return {k: sha(v) for k, v in sorted(files.items())}


def compare(expected, real):
    different = [n for n in sorted(set(expected) | set(real)) if expected.get(n) != real.get(n)]
    check(not different, "파일 차이 · " + ", ".join(different))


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
            check(all(m.isfile() and m.name.startswith(prefix) for m in t), "sdist 파일 경로 또는 종류 오류")
            pairs = [
                (m.name[len(prefix) :], t.extractfile(m).read())
                for m in t
                if m.isfile() and m.name.startswith(prefix)
            ]
    else:
        with ZipFile(path) as z:
            check(
                all(not i.is_dir() and i.external_attr >> 28 in (0, 8) for i in z.infolist()),
                "ZIP 항목 종류 오류",
            )
            pairs = [
                (n[len(prefix) :], z.read(n))
                for n in z.namelist()
                if n.startswith(prefix) and not n.endswith("/")
            ]
    check(len(pairs) == len(dict(pairs)), f"중복 파일 · {path.name}")
    return dict(pairs)


def inspect(files):
    name = SKILL + "/SKILL.md"
    check(('  version: "' + VERSION + '"').encode() in files.get(name, b""), name + " 버전 오류")
    check(b'  channel: "stable"' in files[name], "SKILL.md channel")
    check(files[SKILL + "/LICENSE"].startswith(b"Mozilla Public License Version 2.0"), "MPL")
    key = SKILL + "/assets/THIRD_PARTY_NOTICES.txt"
    text = files.get(key, b"").decode()
    for token in (
        "@astryxdesign/theme-neutral",
        "@astryxdesign/core",
        "@stylexjs/stylex",
        "Figtree Project Authors",
        "SIL OPEN FONT LICENSE",
    ):
        check(token in text, key + " · " + token)
    sections = re.split("^## ", text, flags=re.M)[1:]
    check(
        len(sections) == 13 and all("copyright" in entry.lower() and len(entry) > 500 for entry in sections),
        key,
    )
    encoded = text.replace("&", "&amp;").replace("<", "&lt;").encode()
    check(encoded in files[SKILL + "/assets/dashboard.html"], "고지 원문과 HTML 불일치")


def validate(root, folder):
    sources = filemap(root, SOURCES)
    skill = {k: sources[k] for k in SKILL_FILES}
    actual_files = sorted(
        p.relative_to(root).as_posix()
        for p in (root / SKILL).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    check(actual_files == sorted(SKILL_FILES), "설치 폴더의 파일 목록이 달라졌습니다")
    inspect(skill)
    check(skill[SKILL + "/examples/locker.ko.md"] == sources["examples/locker.ko.md"], "예제 복사본 차이")
    check(b'version = "' + VERSION.encode() + b'"' in sources["pyproject.toml"], "Python 버전 오류")
    for name in README:
        for value in [ZIP, VERSION, "vmodel-skill/examples/locker.ko.md", "vmodel_skill-" + VERSION]:
            check(value.encode() in sources[name], name + " · " + value)
        for command in (
            "python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md -o locker.html",
            'vmodel-skill dashboard "SKILL_PATH/examples/locker.ko.md" -o locker.html',
            "검증 근거",
            "동작 흐름",
            "오픈소스 및 글꼴 고지",
        ):
            check(command.encode() in sources[name], name + " · 오프라인 경로 확인 필요")
    compare(sources, read_archive(folder / SOURCE))
    compare(skill, read_archive(folder / ZIP))
    dist = read_archive(folder / WHEEL, "vmodel_skill/")
    compare(dict({"__init__.py": sources["python/vmodel_skill/__init__.py"]}, **skill), dist)
    wheel = read_archive(folder / WHEEL)
    info = "vmodel_skill-" + VERSION + ".dist-info/"
    check(
        set(wheel)
        == {"vmodel_skill/" + k for k in dist}
        | {info + n for n in ("METADATA", "WHEEL", "entry_points.txt", "licenses/LICENSE", "RECORD")},
        "wheel 추가·누락 항목",
    )
    check(b"vmodel-skill = vmodel_skill:main" in wheel[info + "entry_points.txt"], "CLI 진입점 변경")
    check(sources["LICENSE"] == wheel[info + "licenses/LICENSE"], "wheel 라이선스 차이")
    tree = read_archive(folder / TAR, "vmodel_skill-" + VERSION + "/")
    compare(skill, {k: v for k, v in tree.items() if k.startswith(SKILL + "/")})
    compare(
        {
            **skill,
            **{
                k: sources[k]
                for k in ["python/vmodel_skill/__init__.py", "LICENSE", "README.md", "PYPI.md", "pyproject.toml"]
            },
        },
        {k: v for k, v in tree.items() if k != "PKG-INFO"},
    )
    for meta in (tree["PKG-INFO"], wheel[info + "METADATA"]):
        check(
            ("Version: " + VERSION).encode() in meta.splitlines()
            and b"Name: vmodel-skill" in meta.splitlines(),
            "배포 메타데이터 차이",
        )
    check(
        not any(k.startswith(".") or "__pycache__" in k or k.endswith(".pyc") for k in tree),
        "개인 설정 또는 캐시",
    )
    old = root / "vmodel-skill-v1.3.0.zip"
    if old.exists():
        check(sha(old.read_bytes()) == PREVIOUS, "1.3.0 ZIP 변경")
    # Single-error controls, never modify the candidate itself.
    for rel in [
        "assets/THIRD_PARTY_NOTICES.txt",
        "SKILL.md",
        "scripts/dashboard.py",
        "examples/locker.ko.md",
    ]:
        k = SKILL + "/" + rel
        bad = dict(skill)
        if rel == "SKILL.md":
            bad[k] = bad[k].replace(VERSION.encode(), b"1.3.0")
        elif rel == "scripts/dashboard.py":
            bad[k] += b"\n"
        else:
            del bad[k]
        try:
            inspect(bad)
            compare(skill, bad)
        except ValueError as err:
            check(k in str(err), str(err))
        else:
            raise ValueError("손상 대조 실패 · " + rel)
    return dict(source=manifest(sources), archives=manifest(filemap(folder, [ZIP, SOURCE, WHEEL, TAR])))


def run(cwd, *args, env=None):
    p = subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=210
    )
    if p.returncode:
        raise ValueError(" ".join(map(str, args[:4])) + "\n" + (p.stdout + "\n" + p.stderr)[-1900:])
    return p.stdout + p.stderr


EXPECTED_BROWSER = """activity selection-transfer seq state mobile large-label-390 large-label-320
arch home cafe offline lock sensor legacy 5-of-6 cafe-change simulation single-steps live-reload
live-recovery installed-offline-wheel installed-offline-zip installed-offline-source""".split()
CONTROLS = ["missing notice", "old version", "modified generator", "missing sample"]


def check_run(data, root):
    tests = sorted(
        fn.name
        for name in SOURCES
        if name.startswith("tests/test_") and name.endswith(".py")
        for fn in ast.walk(ast.parse((root / name).read_text(encoding="utf-8")))
        if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test_")
    )
    py = data["python"]
    check(
        len(tests) >= 49
        and len(set(tests)) == len(tests)
        and len(py) == 2
        and all(any(name.startswith("Python " + v + ".") for name in py) for v in ("3.9", "3.14"))
        and all(sorted(ids) == tests for ids in py.values()),
        "Python 실행 목록 불일치",
    )
    check(
        data["browser"] == EXPECTED_BROWSER
        and data["controls"] == CONTROLS
        and data["installed"] == ["wheel", "zip", "source"]
        and re.fullmatch(r"pass: [1-9]\d*, warn: 0, fail: 0", data["astryx"])
        and re.fullmatch(r"pass: [1-9]\d*, warn: \d+, fail: 0", data["astryxProject"]),
        "브라우저·설치·대조 근거 불일치",
    )


def audit(root, here, result):
    records = {
        "design.md": root / "design.md",
        "results.json": result,
        "coverage.json": here / "coverage.json",
        "facts.json": here / "facts.json",
        "environment.json": here / "environment.json",
    }
    return {k: sha(p.read_bytes()) for k, p in records.items()}


def verify_review(root, here, result):
    review = json.loads((here / "review.json").read_text(encoding="utf-8"))
    check(review["version"] == VERSION, "다른 후보 검토본")
    compare(review["hashes"], audit(root, here, result))
    data = json.loads(result.read_text(encoding="utf-8"))
    coverage = json.loads((here / "coverage.json").read_text(encoding="utf-8"))
    facts = json.loads((here / "facts.json").read_text(encoding="utf-8"))
    check(
        coverage["archive"] == data["archives"][ZIP] and facts["target"] == "v" + VERSION, "검증 대상 불일치"
    )
    complete = set(coverage["verified"])
    pending = set(coverage["open"])
    check(
        not complete.intersection(pending) and complete | pending == {str(k) for k in range(26, 71)},
        "검증 ID 누락",
    )
    check(
        set(k for k in facts["rules"] if int(k[2:]) >= 26) == {"V-" + v for v in complete}, "판정 ID 불일치"
    )


def build():
    sources = filemap(ROOT, SOURCES)
    start = datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(prefix="V Model 한글 ") as temp:
        work = Path(temp).resolve()
        root = work / "source"
        folder = work / "out"
        folder.mkdir()
        pack(folder / SOURCE, sources)
        with ZipFile(folder / SOURCE) as z:
            z.extractall(root)
        dash = root / "dashboard"
        print("1/5 · clean source build", flush=True)
        run(dash, "npm", "ci", "--offline", "--ignore-scripts", "--no-audit", "--no-fund")
        run(dash, "npm", "run", "build")
        doctor = run(dash, "npx", "astryx", "doctor", "--built", "dist")
        line = re.search(r"pass: \d+, warn: 0, fail: 0", doctor)
        check(line, doctor[-650:])
        source_doctor = run(dash, "npx", "astryx", "doctor", "--built", ".")
        source_line = re.search(r"pass: [0-9]+, warn: [0-9]+, fail: 0", source_doctor)
        check(source_line and "built-astryx-usage" in source_doctor, source_doctor[-650:])
        compare(sources, filemap(root, SOURCES))
        pack(folder / ZIP, filemap(root, SKILL_FILES))
        print("2/5 · sdist to wheel", flush=True)
        run(root, "uv", "build", "--offline", "--python", "3.14", "--out-dir", str(folder))
        hashes = validate(root, folder)
        print("3/5 · isolated Python tests", flush=True)
        versions = {}
        for py in ("python3.9" if shutil.which("python3.9") else "python3", "python3.14"):
            v = run(root, py, "-V").strip()
            log = run(root, py, "-B", "-m", "unittest", "discover", "-s", "tests", "-v")
            check(
                "OK" in log and all(k not in log for k in ("skipped=", "Traceback", "ResourceWarning")),
                log[-750:],
            )
            versions[v] = re.findall(r"^(test_\w+) \(", log, re.M)
            check(
                f"Ran {len(versions[v])} tests" in log and log.count("... ok") == len(versions[v]), log[-650:]
            )
            check(len(versions[v]) >= 41, v + " · 시험 수 확인")
        check(any(v.startswith("Python 3.9.") for v in versions), "최소 버전 필요")
        print("4/5 · wheel and skill ZIP installs", flush=True)
        venv = work / "venv"
        run(work, "uv", "venv", "--offline", "--python", sys.executable, str(venv))
        binary = venv / ("Scripts" if os.name == "nt" else "bin")
        python = binary / ("python.exe" if os.name == "nt" else "python")
        cli = binary / ("vmodel-skill.exe" if os.name == "nt" else "vmodel-skill")
        run(
            work,
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-index",
            "--python",
            str(python),
            str(folder / WHEEL),
        )
        env = dict(os.environ, VMODEL_HOME=str(work / "state"), PYTHONDONTWRITEBYTECODE="1")
        installed = Path(run(work, str(cli), "path", env=env).strip())
        check(venv in installed.parents, "설치 위치 오류")
        with ZipFile(folder / ZIP) as z:
            z.extractall(work / "zip")
        htmls = []
        for label, base in (("wheel", installed), ("zip", work / "zip" / SKILL), ("source", root / SKILL)):
            sample = base / "examples/locker.ko.md"

            def command(action, *tail):
                prefix = (
                    [str(cli), action]
                    if label == "wheel"
                    else [
                        sys.executable,
                        "-IB",
                        str(base / "scripts" / ({"check": "check_design"}.get(action, action) + ".py")),
                    ]
                )
                return run(work, *prefix, str(sample), *tail, env=env)

            data = json.loads(command("check", "--json"))
            check(not data["errors"] and len(data["features"]) == 2, label)
            html = work / (label + ".html")
            command("dashboard", "-o", str(html))
            check(b"Figtree Project Authors" in html.read_bytes(), label)
            htmls.append(str(html))
        check(not (work / "state").exists(), "설치가 프로젝트를 자동 연결함")
        print("5/5 · offline & live browser", flush=True)
        browser = run(dash, "npm", "run", "test:browser", env=dict(env, VMODEL_HTMLS="\n".join(htmls)))
        checks = re.findall(r"^PASS (.+)$", browser, re.M)
        check(checks == EXPECTED_BROWSER, "브라우저 검사 누락")
        compare(hashes["source"], validate(ROOT, folder)["source"])
        facts = dict(
            version=VERSION,
            started=start,
            finished=datetime.now(timezone.utc).isoformat(),
            platform=platform.system() + " " + platform.release() + " " + platform.machine(),
            node=run(root, "node", "-v").strip(),
            python=versions,
            browser=checks,
            astryx=line[0],
            astryxProject=source_line[0],
            controls=CONTROLS,
            installed=["wheel", "zip", "source"],
            **hashes,
        )
        check_run(facts, root)
        OUT.mkdir(exist_ok=True)
        for name in hashes["archives"]:
            shutil.copyfile(folder / name, OUT / name)
        RESULT.write_text(json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def verify():
    data = json.loads(RESULT.read_text(encoding="utf-8"))
    check(data["version"] == VERSION, "버전 불일치")
    current = validate(ROOT, OUT)
    for kind in current:
        compare(current[kind], data[kind])
    check_run(data, ROOT)
    print(
        VERSION,
        "·",
        len(current["source"]),
        "files ·",
        len(data["browser"]),
        "browser checks ·",
        data["astryx"],
    )
    print("SHA256", data["archives"][ZIP], ZIP)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--build", action="store_true")
    group.add_argument("--release", action="store_true")
    group.add_argument("--review", action="store_true")
    opts = p.parse_args()
    if opts.build:
        build()
    verify()
    if opts.review:
        verify_review(ROOT, HERE, RESULT)
        print("검토본과 5개 파일 일치")
    if opts.release:
        reasons = []
        if "rc" in VERSION:
            reasons.append("로컬 RC")
        try:
            verify_review(ROOT, HERE, RESULT)
        except (OSError, ValueError, KeyError, TypeError) as error:
            reasons.append("검토본 대조 필요 · " + str(error))
        if not (ROOT / "design.md").is_file() or not (HERE / "facts.json").is_file():
            reasons.append("현재 기준 및 검증 원자료 필요")
        else:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(ROOT / SKILL / "scripts/check_design.py"),
                    str(ROOT / "design.md"),
                    "--facts",
                    str(HERE / "facts.json"),
                    "--completion",
                    "--json",
                ],
                capture_output=True,
                text=True,
            )
            report = json.loads(proc.stdout)
            if report.get("context", {}).get("target") != "v" + VERSION:
                reasons.append("후보 버전 대조 필요")
            if proc.returncode or not report.get("completion", {}).get("complete"):
                reasons += report.get("completion", {}).get("reasons", ["설계 확인 필요"])
        check(not reasons, "공개 보류 · " + " · ".join(reasons))
        print("검토 조건 충족 · 이 도구는 외부 게시를 수행하지 않습니다")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as error:
        print("검사 보류 ·", error, file=sys.stderr)
        sys.exit(1)

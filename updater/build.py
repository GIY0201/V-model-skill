# SPDX-License-Identifier: MPL-2.0
"""Build a deterministic local installer, or a release manifest for another compatible ZIP."""

import argparse
import json
import zipfile
from pathlib import Path

import packages
from distribution import managed
from manager import info, write

HERE = Path(__file__).resolve().parent
DIST = HERE.parent / "dist"
VERSION = "1.5.4"
PERMISSIONS = ["project-files", "local-progress"]


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def describe(archive, name, repo, version, compatibility, permissions):
    raw = archive.read_bytes()
    meta = dict(
        format=1,
        repo=repo,
        skill=name,
        version=version,
        compatibility=compatibility,
        permissions=sorted(permissions),
        minPython=[3, 9],
        sha256=packages.digest(raw),
    )
    files = packages.unpack(meta, raw)
    packages.require(archive.name == packages.filename(meta) + ".zip", "배포 ZIP 이름 확인 필요")
    return meta, files


def build(destination):
    name = "vmodel-skill-v" + VERSION + ".zip"
    archive = DIST / name
    meta, files = describe(archive, packages.VMODEL, packages.REPO, VERSION, "vmodel-managed-4", PERMISSIONS)
    report = packages.parse((HERE.parent / "validation" / ("v" + VERSION) / "build.json").read_bytes())
    packages.require(report["archives"][name] == meta["sha256"], "검증한 ZIP과 다름")
    root = HERE.parent / packages.VMODEL
    prefix = packages.VMODEL + "/"
    expected = {k[len(prefix):]: v for k, v in report["skill"].items()}
    packages.unchanged(root, expected)
    source = {k: (root / k).read_bytes() for k in expected}
    packages.require(files == managed(source), "자동 업데이트 파일 차이")
    old = DIST / "vmodel-skill-v1.4.0.zip"
    prior = info(*describe(old, packages.VMODEL, packages.REPO, "1.4.0", "vmodel-managed-3", PERMISSIONS))
    packages.require(
        prior["meta"]["sha256"] + "  " + old.name in (DIST / "SHA256SUMS").read_text().splitlines(),
        "이전 설치본 지문 확인 필요",
    )
    previous = DIST / "vmodel-skill-v1.5.1.zip"
    # Digest of the immutable v1.5.1 release asset.
    previous_info = info(*describe(previous, packages.VMODEL, packages.REPO, "1.5.1", "vmodel-managed-4", PERMISSIONS))
    packages.require(previous_info["meta"]["sha256"] == "93bb6ef89b8762d4d360f5bada58a7ceaa6efb5eacdbe4f922d09493bc581b25", "1.5.1 원본 확인 필요")
    prior["alternatives"] = [previous_info]
    assets = {p: (HERE / p).read_bytes() for p in ["packages.py", "scheduler.py", "manager.py"]}
    assets.update(
        {
            "__main__.py": b"import manager\nraise SystemExit(manager.main())\n",
            "vmodel.zip": archive.read_bytes(),
            "vmodel.json": encode(meta),
            "legacy.json": encode(prior),
            "LICENSE": (HERE.parent / "LICENSE").read_bytes(),
        }
    )
    import io

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for filename, raw in sorted(assets.items()):
            z.writestr(zipfile.ZipInfo(filename), raw)
    destination.mkdir(parents=True, exist_ok=True)
    bundle = destination / "skill-updater.pyz"
    write(bundle, buf.getvalue())
    manifest = destination / (packages.filename(meta) + ".update.json")
    write(manifest, encode(meta))
    write(
        destination / "skill-updater.sha256",
        "".join(packages.digest(p.read_bytes()) + "  " + p.name + "\n" for p in [bundle, manifest]).encode(),
    )
    for path in (bundle, manifest, destination / "skill-updater.sha256"):
        path.chmod(0o644)
    return bundle


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DIST / ("release-v" + VERSION))
    sub = parser.add_subparsers(dest="action")
    new = sub.add_parser("manifest")
    for field in ("skill", "repo", "version", "compatibility"):
        new.add_argument("--" + field, required=True)
    new.add_argument("--permission", action="append", default=[])
    new.add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.action == "manifest":
        data, _ = describe(
            args.archive, args.skill, args.repo, args.version, args.compatibility, args.permission
        )
        output = args.archive.with_suffix(".update.json")
        write(output, encode(data))
        print(output)
    else:
        print(build(args.out))

# SPDX-License-Identifier: MPL-2.0
"""The publisher and the client use the same small, strict package format."""

import hashlib
import io
import json
import re
import stat
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

VMODEL = "vmodel-skill"
REPO = "GIY0201/V-model-skill"
MAX_ZIP = 16 * 1024 * 1024
MAX_TREE = 48 * 1024 * 1024
MAX_META = 65536


class Hold(ValueError):
    """A human decision or a change in local conditions is needed."""


def require(test, message):
    if not test:
        raise Hold(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def parse(raw):
    def unique(pairs):
        result = dict(pairs)
        require(len(pairs) == len(result), "중복 JSON 키")
        return result

    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def version(value):
    require(
        isinstance(value, str)
        and re.fullmatch(r"(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}", value),
        "정식 버전만 지원",
    )
    return tuple(map(int, value.split(".")))


def slug(value):
    require(
        isinstance(value, str) and re.fullmatch("[a-z][a-z0-9-]{0,62}", value) and not reserved(value),
        "스킬 이름 오류",
    )
    return value


def reserved(part):
    return re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", part.split(".")[0], re.I)


def validate(meta, *, runtime=True):
    require(
        isinstance(meta, dict)
        and set(meta)
        == {"format", "skill", "repo", "version", "sha256", "compatibility", "permissions", "minPython"}
        and type(meta["format"]) is int
        and meta["format"] == 1,
        "업데이트 명세 형식 확인 필요",
    )
    name, repo = slug(meta["skill"]), meta["repo"]
    require(
        isinstance(repo, str)
        and re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*", repo)
        and (name != VMODEL or repo == REPO),
        "배포 저장소 오류",
    )
    version(meta["version"])
    require(isinstance(meta["sha256"], str) and re.fullmatch("[0-9a-f]{64}", meta["sha256"]), "ZIP 지문 오류")
    for key in ("permissions", "compatibility"):
        values = meta[key] if key == "permissions" else [meta[key]]
        require(
            isinstance(values, list)
            and all(isinstance(v, str) and re.fullmatch("[A-Za-z0-9_.-]+", v) for v in values)
            and len(values) == len(set(values)),
            "호환성·권한 명세 오류",
        )
    py = meta["minPython"]
    require(
        isinstance(py, list)
        and len(py) == 2
        and all(type(n) is int and n >= 0 for n in py)
        and (not runtime or tuple(py) <= sys.version_info[:2]),
        "Python 버전 확인 필요",
    )
    return meta


def filename(meta):
    return meta["skill"] + "-v" + meta["version"]


def unpack(meta, raw):
    validate(meta)
    require(len(raw) <= MAX_ZIP and digest(raw) == meta["sha256"], "ZIP 크기 또는 SHA-256 불일치")
    files, seen, size, dirs = {}, set(), 0, {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        require(len(archive.infolist()) <= 512, "ZIP 항목 과다")
        for item in archive.infolist():
            parts = item.filename.split("/")
            mode = item.external_attr >> 16
            require(
                item.orig_filename == item.filename
                and "\\" not in item.orig_filename
                and len(parts) in range(2, 13)
                and parts[0] == meta["skill"]
                and all(
                    re.fullmatch("[a-zA-Z0-9_][-a-zA-Z0-9_.]{0,119}", p)
                    and not p.endswith(".")
                    and not reserved(p)
                    for p in parts
                )
                and "__pycache__" not in item.filename.lower()
                and not item.filename.lower().endswith((".pyc", ".pyo"))
                and stat.S_IFMT(mode) in (0, stat.S_IFREG)
                and item.compress_type in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)
                and not item.flag_bits & 1,
                "금지된 ZIP 항목",
            )
            key = "/".join(parts[1:])
            size += item.file_size
            for i in range(2, len(parts)):
                folder = "/".join(parts[1:i])
                require(
                    folder.lower() not in seen and dirs.setdefault(folder.lower(), folder) == folder,
                    "ZIP 폴더 경로 충돌",
                )
            require(
                size <= MAX_TREE and key.lower() not in seen and key.lower() not in dirs,
                "ZIP 중복 경로 또는 크기 초과",
            )
            seen.add(key.lower())
            files[key] = archive.read(item)
    header = files.get("SKILL.md", b"").decode("utf-8").splitlines()
    require(header[:1] == ["---"] and "---" in header[1:], "SKILL.md 머리말 누락")
    header = header[1 : header.index("---", 1)]
    for field, expected in (("name", meta["skill"]), ("version", meta["version"]), ("channel", "stable")):
        lines = [line.strip() for line in header if line.strip().startswith(field + ":")]
        require(
            len(lines) == 1
            and re.fullmatch(field + r""":\s*(["']?)""" + re.escape(expected) + r"\1", lines[0]),
            "SKILL.md 이름·버전·정식 채널 불일치",
        )
    for path, content in files.items():
        if path.endswith(".py"):
            compile(content, path, "exec", dont_inherit=True)
    if meta["skill"] == VMODEL:
        for path in (
            "scripts/check_design.py",
            "scripts/progress.py",
            "scripts/dashboard.py",
            "scripts/records.py",
            "scripts/evaluation.py",
            "assets/dashboard.html",
            "examples/locker.ko.md",
        ):
            require(files.get(path), "필수 파일 누락 · " + path)
    return files


def fingerprints(files):
    return {key: digest(data) for key, data in files.items()}


def plain(path):
    info = path.lstat()
    require(
        not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 1024,
        "링크 또는 재분석 지점 · " + str(path),
    )
    return info


def walk(root):
    # Explicit iteration surfaces inaccessible directories, which rglob can silently skip.
    for child in root.iterdir():
        info = plain(child)
        yield child, info
        if stat.S_ISDIR(info.st_mode):
            yield from walk(child)


def unchanged(root, expected):
    require(stat.S_ISDIR(plain(root).st_mode), "설치 경로 확인 필요")
    dirs = {str(p.as_posix()) for key in expected for p in Path(key).parents}
    found = set()
    for path, info in walk(root):
        rel = path.relative_to(root).as_posix()
        if stat.S_ISDIR(info.st_mode):
            require(rel in dirs or path.name == "__pycache__", "사용자 폴더 보존 · " + rel)
            continue
        require(stat.S_ISREG(info.st_mode), "일반 파일만 지원")
        if path.parent.name == "__pycache__" and path.suffix == ".pyc":
            continue
        require(
            rel in expected and info.st_size <= MAX_TREE and digest(path.read_bytes()) == expected[rel],
            "사용자 변경 보존 · " + rel,
        )
        found.add(rel)
    require(found == set(expected), "설치 파일 삭제 감지")


class AssetRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urllib.parse.urlsplit(newurl)
        require(
            dest.scheme == "https"
            and dest.netloc in {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
            and req.headers.get("Accept") == "application/octet-stream",
            "허용하지 않은 다운로드 경로",
        )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit, binary=False):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "giy0201-skill-updater/1",
            "Accept": "application/octet-stream" if binary else "application/vnd.github+json",
        },
    )
    with urllib.request.build_opener(AssetRedirect()).open(request, timeout=20) as response:
        data = response.read(limit + 1)
        require(response.status == 200 and len(data) <= limit, "GitHub 응답 크기·상태 오류")
        return data


def latest(current):
    """Trust the registered GitHub repository over TLS, never a URL supplied by an archive."""
    api = "https://api.github.com/repos/" + current["repo"] + "/releases"
    release = parse(fetch(api + "/latest", 2 * 1024 * 1024))
    require(release["draft"] is False and release["prerelease"] is False, "시험판 또는 초안")
    tag = release["tag_name"]
    require(tag.startswith("v"), "릴리스 태그 확인 필요")
    new, old = version(tag[1:]), version(current["version"])
    if new <= old:
        return None
    require(new[0] == old[0], "주 버전 변경 · 수동 검토 필요")
    require(
        release.get("immutable") is True
        and type(release["id"]) is int
        and release["url"].lower() == api.lower() + "/" + str(release["id"]),
        "고정된 공식 릴리스 필요",
    )

    def asset(suffix, limit):
        name = current["skill"] + "-" + tag + suffix
        matches = [a for a in release["assets"] if a["name"] == name]
        require(len(matches) == 1, "배포 파일 확인 필요 · " + name)
        item = matches[0]
        require(
            type(item["id"]) is int and item["state"] == "uploaded" and 0 < item["size"] <= limit,
            "릴리스 파일 정보 오류",
        )
        body = fetch(api + "/assets/" + str(item["id"]), limit, True)
        require(
            len(body) == item["size"] and item.get("digest") == "sha256:" + digest(body),
            "GitHub 파일 지문 불일치",
        )
        return body

    meta = validate(parse(asset(".update.json", MAX_META)))
    require(
        meta["version"] == tag[1:]
        and all(meta[k] == current[k] for k in ("repo", "skill", "compatibility"))
        and set(meta["permissions"]) <= set(current["permissions"]),
        "이름·배포처·호환성·추가 권한 확인 필요",
    )
    return meta, unpack(meta, asset(".zip", MAX_ZIP))

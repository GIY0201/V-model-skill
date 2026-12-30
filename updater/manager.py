# SPDX-License-Identifier: MPL-2.0
"""Install, enroll and update only user-level copies. Run the bundled .pyz with -I."""

import argparse
import contextlib
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

import packages
from packages import Hold, VMODEL, fingerprints, parse, plain, require, slug, unchanged
from scheduler import Schedule


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def save(path, data):
    write(path, json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True).encode())


def locked(handle):
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextlib.contextmanager
def guard(home, entry):
    """Take the same nonblocking writer locks as progress.py, without touching project files."""
    if entry["meta"]["skill"] != VMODEL:
        yield
        return
    default = home / ".local/state/vmodel-skill"
    roots = {default, Path(entry.get("progress", default)), Path(os.environ.get("VMODEL_HOME", default))}
    with contextlib.ExitStack() as stack:
        for root in sorted(roots):
            if not root.exists():
                continue
            plain(root)
            for folder in root.iterdir():
                if not folder.is_dir():
                    continue
                plain(folder)
                writer, record = folder / "writer", folder / "connection.json"
                if writer.exists():
                    plain(writer)
                    try:
                        locked(stack.enter_context(writer.open("r+b")))
                    except OSError as exc:
                        raise Hold("프로젝트 기록 중") from exc
                if (folder / "checkpoint.json").exists():
                    raise Hold("저장 작업 복구 대기")
                if record.exists():
                    plain(record)
                    data = parse(record.read_bytes())
                    require(
                        not any(data.get(k) for k in ("residual", "events", "paused"))
                        and all(
                            a["phase"] in ("settled", "cancelled")
                            and not ("residual" not in data and a.get("effect") == "partial")
                            for a in data.get("attempts", {}).values()
                        ),
                        "진행 중인 작업·잔여 효과 확인 필요",
                    )
        yield


def bootstrap(program, manifest):
    if manifest:
        meta = packages.validate(parse(manifest.read_bytes()))
        require(meta["skill"] != VMODEL, "vmodel-skill은 내장 원본으로만 등록")
        raw = manifest.with_name(packages.filename(meta) + ".zip").read_bytes()
        return meta, packages.unpack(meta, raw), {}
    with zipfile.ZipFile(program) as z:
        meta = packages.validate(parse(z.read("vmodel.json")))
        return meta, packages.unpack(meta, z.read("vmodel.zip")), parse(z.read("legacy.json"))


def info(meta, files):
    return dict(meta=meta, files=fingerprints(files))


def error(exc):
    if isinstance(exc, subprocess.CalledProcessError):
        detail = (exc.stderr or b"").decode(errors="replace").strip()[:300]
        return "예약 작업 명령 실패 · " + str(exc.cmd[0]) + " · " + (detail or str(exc.returncode))
    return str(exc)[:350] or type(exc).__name__


class Manager:
    def __init__(self, home, program):
        self.home = home
        self.program = program
        self.root = home / ".agents/skill-updater"
        self.skills = home / ".agents/skills"
        self.runner = self.root / "skill-updater.pyz"
        self.db = self.root / "registry.json"
        self.journal = self.root / "pending.json"
        self.entries = {}
        self.disabled = {}
        self.cleanup = None
        self.interpreter = sys.executable
        for path in (
            home / ".agents",
            self.skills,
            self.root,
            self.db,
            self.journal,
            self.runner,
            self.root / "lock",
        ):
            if path.exists() or path.is_symlink():
                plain(path)

    def load(self):
        if self.db.exists():
            data = parse(self.db.read_bytes())
            require(data["format"] == 1, "등록 파일 형식 확인 필요")
            self.entries = data["skills"]
            self.disabled = data.get("disabled", {})
            self.cleanup = data.get("cleanup")
            self.interpreter = data.get("interpreter", sys.executable)
            require(not (self.disabled.keys() & self.entries.keys()), "중복 등록 기록")
            for name, entry in {**self.entries, **self.disabled}.items():
                require(
                    packages.validate(entry["meta"], runtime=False)["skill"] == slug(name), "등록 이름 불일치"
                )

    def set(self, name, entry):
        updated = dict(self.entries)
        disabled = dict(self.disabled)
        if entry is None:
            disabled[name] = updated.pop(name)
        else:
            disabled.pop(name, None)
            updated[name] = entry
        self.commit(updated, disabled, name if not updated else None)

    def commit(self, updated, disabled, cleanup):
        save(
            self.db,
            dict(format=1, skills=updated, disabled=disabled, interpreter=self.interpreter, cleanup=cleanup),
        )
        self.cleanup = cleanup
        self.entries = updated
        self.disabled = disabled

    @contextlib.contextmanager
    def session(self):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.root / "lock").open("a+b") as stream:
            try:
                locked(stream)
            except OSError as exc:
                raise Hold("다른 업데이트 진행 중") from exc
            self.load()
            self.recover()
            yield

    def backup(self, token):
        require(len(token) == 32 and uuid.UUID(hex=token).hex == token, "백업 ID 오류")
        return self.root / ("backup-" + token)

    def recover(self):
        """The registry commit is the decision point, even after an abrupt process exit."""
        if not self.journal.exists():
            return
        row = parse(self.journal.read_bytes())
        token, name = row["id"], slug(row["name"])
        target, old = self.skills / name, self.backup(token)
        if self.entries.get(name, {}).get("id") != token:
            if old.exists() or not row["prior"]:
                if target.exists() or target.is_symlink():
                    # Preserve unexpected writes. Never remove a live user directory.
                    stash = self.root / ("interrupted-" + token)
                    target.rename(stash)
                if old.exists():
                    old.rename(target)
            elif row["prior"]:
                require(target.exists(), "설치본과 백업 확인 필요")
        self.journal.unlink()

    def swap(self, entry, files, prior=None):
        name, token = entry["meta"]["skill"], uuid.uuid4().hex
        target, old = self.skills / name, self.backup(token)
        self.skills.mkdir(exist_ok=True)
        entry = dict(entry, id=token, backup=None)
        if prior:
            entry["backup"] = dict(id=token, files=prior["files"], meta=prior["meta"])
        with tempfile.TemporaryDirectory(dir=self.root, prefix="stage-") as temp:
            stage = Path(temp) / name
            for key, data in files.items():
                path = stage / key
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            unchanged(stage, entry["files"])
            with guard(self.home, entry):
                if prior:
                    unchanged(target, prior["files"])
                else:
                    require(not target.exists() and not target.is_symlink(), "설치 경로 사용 중")
                save(self.journal, dict(name=name, id=token, prior=bool(prior)))
                try:
                    if prior:
                        target.rename(old)
                        unchanged(old, prior["files"])
                    stage.rename(target)
                    unchanged(target, entry["files"])
                    self.set(name, entry)
                except BaseException:
                    self.recover()
                    raise
                self.journal.unlink()
        if prior and prior.get("backup"):
            backup = prior["backup"]
            try:
                path = self.backup(backup["id"])
                unchanged(path, backup["files"])
                shutil.rmtree(path)
            except (OSError, Hold):
                pass  # Leave changed or inaccessible backups alone.

    def enable(self, manifest=None, upgrade=False):
        meta, files, legacy = bootstrap(self.program, manifest)
        name = meta["skill"]
        target = self.skills / name
        prior = self.entries.get(name) or self.disabled.get(name)
        if prior:
            require(prior["meta"]["repo"] == meta["repo"], "등록된 배포처와 다름")
            unchanged(target, prior["files"])
        elif target.exists() or target.is_symlink():
            plain(target)
            try:
                unchanged(target, fingerprints(files))
                prior = info(meta, files)
            except Hold:
                if not legacy:
                    raise
                for candidate in [*legacy.get("alternatives", []), legacy]:
                    try:
                        unchanged(target, candidate["files"])
                    except Hold:
                        continue
                    prior = {"meta": candidate["meta"], "files": candidate["files"]}
                    break
                else:
                    raise
        replace = not prior or (
            upgrade and packages.version(meta["version"]) > packages.version(prior["meta"]["version"])
        )
        if name in self.entries and not replace:
            return self.status(name)
        entry = dict(info(meta, files) if replace else prior, pinned=False, result="등록됨")
        if name == VMODEL:
            default = (prior or {}).get("progress", self.home / ".local/state/vmodel-skill")
            entry["progress"] = str(Path(os.environ.get("VMODEL_HOME", default)).absolute())
        schedule = None
        if not self.entries:
            self.interpreter = sys.executable
            schedule = Schedule(self.home, self.runner)
            if self.runner != self.program:
                write(self.runner, self.program.read_bytes())
            schedule.install()
        else:
            require(self.runner.is_file(), "공용 업데이트 도구 누락")
        try:
            if replace:
                self.swap(entry, files, prior)
            else:
                self.set(name, entry)
        except BaseException:
            if schedule and not self.entries:
                schedule.remove()
            raise
        return self.status(name)

    def disable(self, name):
        require(name in self.entries or name == self.cleanup, "등록되지 않은 스킬")
        # Revoke consent before invoking the OS. A leftover job must have nothing to run.
        if name in self.entries:
            self.set(name, None)
        if self.cleanup:
            try:
                Schedule(self.home, self.runner, interpreter=self.interpreter).remove()
                self.commit(self.entries, self.disabled, None)
            except Exception as exc:
                raise Hold(
                    f"자동 업데이트 중단됨 · 예약 정리 대기 · disable {name} 재시도 · {error(exc)}"
                ) from exc
        return dict(skill=name, result="자동 업데이트 해제 · 설치본 보존")

    def rollback(self, name):
        entry = self.entries[name]
        backup = entry.get("backup")
        require(backup, "복원 가능한 백업 없음")
        path = self.backup(backup["id"])
        unchanged(path, backup["files"])
        files = {k: (path / k).read_bytes() for k in backup["files"]}
        restore = dict(
            entry, meta=backup["meta"], files=backup["files"], pinned=True, result="이전 버전 복원 · 고정됨"
        )
        self.swap(restore, files, entry)
        return self.status(name)

    def status(self, name):
        entry = self.entries[name]
        return dict(
            skill=name,
            version=entry["meta"]["version"],
            repo=entry["meta"]["repo"],
            pinned=entry["pinned"],
            lastCheck=entry.get("day"),
            result=entry["result"],
            backup=(entry.get("backup") or {}).get("meta", {}).get("version"),
        )

    def update(self, name, action):
        entry = self.entries[name]
        today = datetime.date.today().isoformat()
        if entry["pinned"] or action == "daily" and entry.get("day") == today:
            return self.status(name)
        try:
            unchanged(self.skills / name, entry["files"])
            packages.validate(entry["meta"])
            release = packages.latest(entry["meta"])
            result = "최신 또는 더 높은 버전 사용 중"
            if release:
                meta, files = release
                if action == "check":
                    return dict(self.status(name), result="업데이트 가능 · " + meta["version"])
                updated = dict(entry, **info(meta, files), result="업데이트 완료", day=today)
                self.swap(updated, files, entry)
                return self.status(name)
        except Exception as exc:
            result = ("보류 · " if isinstance(exc, Hold) else "실패 · ") + error(exc)
            if self.journal.exists():
                raise
        if action != "check":
            self.set(name, dict(entry, result=result, day=today))
        return dict(self.status(name), result=result)


def main():
    parser = argparse.ArgumentParser(description="등록한 사용자 스킬만 자동 업데이트")
    sub = parser.add_subparsers(dest="action", required=True)
    add = sub.add_parser(
        "enable",
        help="~/.agents/skills/에 설치 또는 등록 및 일일 예약에 동의",
        description="~/.agents/skills/만 관리합니다. 다른 도구의 복사본은 자동으로 바뀌지 않습니다.",
    )
    add.add_argument("--manifest", type=Path, help="신뢰하는 다른 스킬의 로컬 .update.json")
    add.add_argument("--upgrade", action="store_true", help="내장 버전으로 명시적 전환")
    for action, help_text in {
        "status": "등록 버전과 마지막 확인 결과 표시",
        "check": "설치하지 않고 새 버전 확인",
        "run": "지금 확인하고 호환 업데이트 적용",
        "daily": "예약 작업 전용 · 하루 한 번 확인",
        "pin": "현재 버전 고정",
        "unpin": "버전 고정 해제",
        "rollback": "직전 백업으로 복원한 뒤 고정",
        "disable": "스킬 보존 및 등록 해제 · 마지막 예약 제거",
    }.items():
        item = sub.add_parser(action, help=help_text)
        if action != "daily":
            item.add_argument(
                "skill",
                nargs="?",
                default=VMODEL if action in ("pin", "unpin", "rollback", "disable") else None,
            )
    args = parser.parse_args()
    try:
        manager = Manager(Path.home(), Path(sys.argv[0]).absolute())
        action = args.action
        with contextlib.ExitStack() as stack:
            if action in ("status", "check"):
                manager.load()
                require(not manager.journal.exists(), "이전 교체 복구 필요 · run 실행")
            else:
                stack.enter_context(manager.session())
            if action == "enable":
                rows = [manager.enable(args.manifest, args.upgrade)]
            else:
                name = getattr(args, "skill", None)
                require(
                    not name or name in manager.entries or (action == "disable" and name == manager.cleanup),
                    "등록되지 않은 스킬",
                )
                names = [name] if name else sorted(manager.entries)
                if action in ("pin", "unpin"):
                    pinned = action == "pin"
                    manager.set(
                        name,
                        dict(
                            manager.entries[name], pinned=pinned, result="고정됨" if pinned else "고정 해제"
                        ),
                    )
                    rows = [manager.status(name)]
                elif action in ("disable", "rollback"):
                    rows = [getattr(manager, action)(name)]
                elif action == "status":
                    rows = [manager.status(n) for n in names]
                    if manager.cleanup:
                        rows.append(
                            dict(
                                skill=manager.cleanup,
                                result=f"자동 업데이트 중단됨 · 예약 정리 대기 · disable {manager.cleanup} 재시도",
                            )
                        )
                else:
                    rows = [manager.update(n, action) for n in names]
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return int(
            action in ("check", "run", "daily")
            and any(r["result"].startswith(("보류", "실패")) for r in rows)
        )
    except Exception as exc:
        print("오류 · " + error(exc), file=sys.stderr)
        return 2

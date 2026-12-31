# SPDX-License-Identifier: MPL-2.0
"""Offline updater regressions. All homes and packages are synthetic and temporary."""

import hashlib
import io
import json
import os
import subprocess
from xml.sax.saxutils import escape
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "updater"))

import build  # noqa: E402
import manager as updater  # noqa: E402
import packages  # noqa: E402
import scheduler  # noqa: E402


def task_xml(argv):
    return (
        "<Task><Actions><Exec><Command>"
        + escape(argv[0])
        + "</Command><Arguments>"
        + escape(subprocess.list2cmdline(argv[1:]))
        + "</Arguments></Exec></Actions></Task>"
    ).encode("utf-16")


class Updater(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="updater-build-")
        cls.build_dir = Path(cls.tmp.name) / "bundle"
        cls.program = build.build(cls.build_dir)
        cls.bundle_bytes = cls.program.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.tmp_home = tempfile.TemporaryDirectory(prefix="updater-home-")
        self.addCleanup(self.tmp_home.cleanup)
        self.home = Path(self.tmp_home.name)
        self.env = patch.dict(
            os.environ,
            {
                "VMODEL_HOME": str(self.home / "vm-state"),
                "XDG_CONFIG_HOME": str(self.home / "xdg-config"),
            },
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.m = updater.Manager(self.home, self.program)
        # No test can fall through to a live scheduler or GitHub.
        for target in ("scheduler.invoke", "packages.fetch"):
            mock = patch(target, side_effect=AssertionError("unexpected external call"))
            mock.start()
            self.addCleanup(mock.stop)

    def enroll(self, *, upgrade=False):
        with patch("scheduler.invoke") as invoke:
            with self.m.session():
                result = self.m.enable(upgrade=upgrade)
        return result, invoke

    def install_v14(self):
        _, _, legacy = updater.bootstrap(self.program, None)
        archive_path = ROOT / "dist" / (packages.filename(legacy["meta"]) + ".zip")
        files = packages.unpack(legacy["meta"], archive_path.read_bytes())
        self.m.root.mkdir(parents=True, exist_ok=True)
        self.m.runner.write_bytes(self.bundle_bytes)
        name = legacy["meta"]["skill"]
        target = self.m.skills / name
        target.mkdir(parents=True)
        for relative, data in files.items():
            path = target / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.m.set(name, dict(legacy, pinned=False, result="등록됨"))
        return name, target, legacy

    def test_builds_a_self_contained_pyz_for_python39(self):
        with zipfile.ZipFile(self.program) as archive:
            self.assertIn("manager.py", archive.namelist())
            self.assertIn("packages.py", archive.namelist())
            self.assertIn("vmodel.zip", archive.namelist())
        meta, files, legacy = updater.bootstrap(self.program, None)
        self.assertEqual(meta["version"], build.VERSION)
        self.assertEqual(self.bundle_bytes, build.build(self.home / "second").read_bytes())
        self.assertTrue(files)
        self.assertEqual(legacy["meta"]["version"], "1.4.0")

    def test_scheduler_os_files_and_final_release_are_mocked(self):
        for platform in ("darwin", "linux", "win32"):
            with self.subTest(platform=platform), tempfile.TemporaryDirectory(prefix="schedule-") as temp:
                home = Path(temp)
                job = scheduler.Schedule(home, self.program, platform=platform)
                with (
                    patch("scheduler.invoke") as invoke,
                    patch.object(os, "getuid", return_value=501, create=True),
                ):
                    job.install()
                    self.assertTrue(invoke.called)
                    if platform == "darwin":
                        self.assertTrue(any(p.suffix == ".plist" for p in job.files))
                    elif platform == "linux":
                        self.assertEqual({p.suffix for p in job.files}, {".service", ".timer"})
                    if platform == "win32":
                        invoke.return_value.stdout = task_xml(["changed.exe", *job.argv[1:]])
                        with self.assertRaises(packages.Hold):
                            job.remove()
                        self.assertEqual(invoke.call_args.args[1], "/Query")
                        invoke.return_value.stdout = task_xml(job.argv)
                    job.remove()
                    self.assertFalse(any(path.exists() for path in job.files))

    def test_first_enrollment_installs_once_and_duplicate_does_not_duplicate_schedule(self):
        first, invoke = self.enroll()
        self.assertEqual(first["version"], build.VERSION)
        self.assertTrue(invoke.called)
        with patch("scheduler.invoke") as duplicate_invoke:
            with self.m.session():
                again = self.m.enable()
        self.assertEqual(again["version"], first["version"])
        duplicate_invoke.assert_not_called()

    def test_v14_stays_v14_unless_upgrade_is_explicit_and_upgrade_keeps_backup(self):
        name, target, legacy = self.install_v14()
        self.m.db.unlink()
        self.m = updater.Manager(self.home, self.program)
        with patch("scheduler.invoke") as schedule:
            with self.m.session():
                unchanged = self.m.enable()
            self.assertTrue(schedule.called)
        self.assertEqual(unchanged["version"], "1.4.0")
        self.assertEqual(packages.digest((target / "SKILL.md").read_bytes()), legacy["files"]["SKILL.md"])
        with self.m.session():
            upgraded = self.m.enable(upgrade=True)
        self.assertEqual(upgraded["version"], build.VERSION)
        self.assertEqual(upgraded["backup"], "1.4.0")
        self.assertTrue(self.m.backup(self.m.entries[name]["backup"]["id"]).is_dir())

    def test_scheduled_update_from_enrolled_151_uses_real_candidate(self):
        name = packages.VMODEL
        with zipfile.ZipFile(ROOT / "dist/vmodel-skill-v1.5.1.zip") as z:
            z.extractall(self.m.skills)
        self.assertEqual(self.enroll()[0]["version"], "1.5.1")
        meta, payload, _ = updater.bootstrap(self.program, None)
        prior = self.m.entries[name]["meta"]
        self.assertEqual(meta["compatibility"], prior["compatibility"])
        self.assertLessEqual(set(meta["permissions"]), set(prior["permissions"]))
        with zipfile.ZipFile(self.program) as z:
            bodies = [z.read("vmodel.json"), z.read("vmodel.zip")]
        url = "https://api.github.com/repos/" + meta["repo"] + "/releases"
        release = dict(
            url=url + "/101", id=101, tag_name="v" + meta["version"],
            immutable=True, prerelease=False, draft=False,
            assets=[
                dict(name=packages.filename(meta) + ext, state="uploaded", id=i, size=len(raw),
                     digest="sha256:" + packages.digest(raw))
                for i, (ext, raw) in enumerate(zip((".update.json", ".zip"), bodies), 1)
            ],
        )
        with self.m.session(), patch("packages.fetch", side_effect=[json.dumps(release).encode(), *bodies]) as fetch:
            after = self.m.update(name, "daily")
            self.assertEqual(after["version"], meta["version"], after)
            self.assertEqual(after["backup"], "1.5.1")
            packages.unchanged(self.m.skills / name, packages.fingerprints(payload))
            self.assertEqual(self.m.update(name, "daily"), after)
            self.assertEqual(fetch.call_count, 3)

    def test_unregistered_151_upgrade_and_rollback(self):
        name = packages.VMODEL
        target = self.m.skills / name
        with zipfile.ZipFile(ROOT / "dist/vmodel-skill-v1.5.1.zip") as z:
            z.extractall(self.m.skills)
        original = (target / "SKILL.md").read_bytes()
        (target / "SKILL.md").write_bytes(original + b"local edits")
        with self.assertRaises(packages.Hold):
            self.enroll(upgrade=True)
        self.assertFalse(self.m.db.exists())
        self.assertEqual((target / "SKILL.md").read_bytes(), original + b"local edits")
        (target / "SKILL.md").write_bytes(original)
        self.assertEqual(self.enroll()[0]["version"], "1.5.1")
        before = self.m.entries[name]["files"]
        upgraded, schedule = self.enroll(upgrade=True)
        schedule.assert_not_called()
        self.assertEqual(upgraded["version"], build.VERSION)
        self.assertEqual(upgraded["backup"], "1.5.1")
        self.assertTrue((target / "scripts/stage_reports.py").is_file())
        with self.m.session():
            self.m.rollback(name)
        packages.unchanged(target, before)
        self.assertTrue(self.m.entries[name]["pinned"])

    def test_check_is_read_only_daily_runs_once_and_rollback_pins(self):
        name, _, _ = self.install_v14()
        current = self.m.entries[name]
        new_meta = dict(current["meta"], version="1.4.1", sha256="a" * 64)
        new_files = {"SKILL.md": b"synthetic newer skill"}
        with patch("packages.latest", return_value=(new_meta, new_files)):
            before = (self.m.db.read_bytes(), (self.m.skills / name / "SKILL.md").read_bytes())
            result = self.m.update(name, "check")
            self.assertIn("업데이트 가능", result["result"])
            self.assertEqual(
                before, (self.m.db.read_bytes(), (self.m.skills / name / "SKILL.md").read_bytes())
            )
        with patch("packages.latest", return_value=None) as latest:
            self.m.update(name, "daily")
            self.m.update(name, "daily")
            latest.assert_called_once()
        with patch("packages.latest", return_value=(new_meta, new_files)):
            self.m.update(name, "run")
        self.m.rollback(name)
        packages.unchanged(self.m.skills / name, current["files"])
        self.assertTrue(self.m.entries[name]["pinned"])
        with patch("packages.latest") as latest:
            self.m.update(name, "run")
            latest.assert_not_called()

    def test_offline_update_is_recorded_without_network_access(self):
        self.enroll()
        name = next(iter(self.m.entries))
        with patch("packages.latest", side_effect=OSError("offline")) as latest:
            result = self.m.update(name, "run")
        latest.assert_called_once()
        self.assertIn("실패", result["result"])

    def test_scheduler_busy_blocks_swap_and_user_modified_install_is_preserved(self):
        self.enroll()
        name = next(iter(self.m.entries))
        target = self.m.skills / name
        (target / "SKILL.md").write_bytes(b"user change")
        with self.assertRaises(packages.Hold):
            with self.m.session():
                self.m.enable(upgrade=True)
        self.assertEqual((target / "SKILL.md").read_bytes(), b"user change")

    def test_running_project_residual_blocks_vmodel_upgrade(self):
        name, _, _ = self.install_v14()
        progress = self.home / ".local/state/vmodel-skill"
        folder = progress / "synthetic-project"
        folder.mkdir(parents=True)
        (folder / "connection.json").write_text(
            json.dumps({"residual": {"attempt-1": {"task": "M-1"}}}), encoding="utf-8"
        )
        with self.assertRaisesRegex(packages.Hold, "진행 중인 작업·잔여 효과 확인 필요"):
            with self.m.session():
                self.m.enable(upgrade=True)
        self.assertEqual(self.m.entries[name]["meta"]["version"], "1.4.0")

    def test_compatible_release_updates_install_but_symlink_install_path_is_rejected(self):
        self.enroll()
        name = next(iter(self.m.entries))
        new_meta = dict(self.m.entries[name]["meta"], version="1.6.1", sha256="b" * 64)
        new_files = {"SKILL.md": b"synthetic compatible update"}
        with patch("packages.latest", return_value=(new_meta, new_files)):
            result = self.m.update(name, "run")
        self.assertEqual(result["version"], new_meta["version"])
        self.assertEqual(result["result"], "업데이트 완료")
        self.assertEqual((self.m.skills / name / "SKILL.md").read_bytes(), new_files["SKILL.md"])

        fresh = tempfile.TemporaryDirectory(prefix="updater-link-home-")
        self.addCleanup(fresh.cleanup)
        linked_home = Path(fresh.name)
        linked = updater.Manager(linked_home, self.program)
        linked.skills.mkdir(parents=True)
        outside = linked_home / "outside"
        outside.mkdir()
        (outside / "sentinel").write_text("user data", encoding="utf-8")
        try:
            (linked.skills / name).symlink_to(outside, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            self.skipTest("Windows symlink privilege unavailable")
        with self.assertRaises(packages.Hold):
            with linked.session():
                linked.enable()
        self.assertEqual((outside / "sentinel").read_text(encoding="utf-8"), "user data")

    def test_packages_reject_bad_hash_version_permissions_compat_and_traversal(self):
        meta, _, _ = updater.bootstrap(self.program, None)
        bad_hash = dict(meta, sha256="0" * 64)
        with self.assertRaises(packages.Hold):
            packages.unpack(bad_hash, self.bundle_bytes)
        with self.assertRaises(packages.Hold):
            packages.version("1.5")
        with self.assertRaises(packages.Hold):
            packages.validate(dict(meta, permissions=["project-files", "project-files"]))

        raw = b"synthetic package"
        meta2 = dict(
            meta,
            skill="sample-skill",
            repo="org/sample",
            version="1.0.0",
            sha256=hashlib.sha256(raw).hexdigest(),
        )
        badzip = io.BytesIO()
        with zipfile.ZipFile(badzip, "w") as archive:
            archive.writestr("sample-skill/../escape", b"bad")
        traversal = dict(meta2, sha256=hashlib.sha256(badzip.getvalue()).hexdigest())
        with self.assertRaises(packages.Hold):
            packages.unpack(traversal, badzip.getvalue())

    def test_github_latest_uses_mocked_release_and_asset_responses(self):
        archive_buffer = io.BytesIO()
        with zipfile.ZipFile(archive_buffer, "w") as archive:
            archive.writestr(
                "sample-skill/SKILL.md", "---\nname: sample-skill\nversion: 1.1.0\nchannel: stable\n---\n"
            )
            archive.writestr("sample-skill/main.py", "VALUE = 1\n")
        raw = archive_buffer.getvalue()
        current = dict(
            skill="sample-skill",
            repo="org/sample",
            version="1.0.0",
            compatibility="managed-1",
            permissions=["project-files"],
        )
        manifest = dict(
            format=1,
            repo="org/sample",
            skill="sample-skill",
            version="1.1.0",
            compatibility="managed-1",
            permissions=["project-files"],
            minPython=[3, 9],
            sha256=hashlib.sha256(raw).hexdigest(),
        )
        release = dict(
            draft=False,
            prerelease=False,
            immutable=True,
            tag_name="v1.1.0",
            id=7,
            url="https://api.github.com/repos/org/sample/releases/7",
            assets=[],
        )
        for suffix, payload in ((".update.json", json.dumps(manifest).encode()), (".zip", raw)):
            release["assets"].append(
                dict(
                    name="sample-skill-v1.1.0" + suffix,
                    id=9 if suffix.endswith("json") else 10,
                    state="uploaded",
                    size=len(payload),
                    digest="sha256:" + hashlib.sha256(payload).hexdigest(),
                )
            )
        with patch(
            "packages.fetch", side_effect=[json.dumps(release).encode(), json.dumps(manifest).encode(), raw]
        ) as fetch:
            updated_meta, files = packages.latest(current)
        self.assertEqual(updated_meta["version"], "1.1.0")
        self.assertEqual(files["main.py"], b"VALUE = 1\n")
        self.assertEqual(fetch.call_count, 3)

        incompatible = dict(manifest, compatibility="other-runtime")
        incompatible_raw = json.dumps(incompatible).encode()
        release_bad = dict(release)
        release_bad["assets"] = [
            dict(
                asset,
                size=len(incompatible_raw),
                digest="sha256:" + hashlib.sha256(incompatible_raw).hexdigest(),
            )
            if asset["name"].endswith(".update.json")
            else asset
            for asset in release["assets"]
        ]
        with patch(
            "packages.fetch", side_effect=[json.dumps(release_bad).encode(), incompatible_raw]
        ) as fetch:
            with self.assertRaisesRegex(packages.Hold, "호환성"):
                packages.latest(current)
        self.assertEqual(fetch.call_count, 2)

        for fields in (
            {"permissions": ["project-files", "network"]},
            {"repo": "owner/other"},
            {"minPython": [10, 0]},
        ):
            bad = build.encode(dict(manifest, **fields))
            invalid = dict(
                release,
                assets=[dict(release["assets"][0], size=len(bad), digest="sha256:" + packages.digest(bad))],
            )
            with (
                self.subTest(fields=fields),
                patch("packages.fetch", side_effect=[build.encode(invalid), bad]),
            ):
                with self.assertRaises(packages.Hold):
                    packages.latest(current)
        with patch(
            "packages.fetch",
            side_effect=[build.encode(release), json.dumps(manifest).encode(), b"X" * len(raw)],
        ):
            with self.assertRaisesRegex(packages.Hold, "지문"):
                packages.latest(current)
        mutable = dict(release, immutable=False)
        with patch("packages.fetch", return_value=json.dumps(mutable).encode()) as fetch:
            with self.assertRaisesRegex(packages.Hold, "고정된 공식 릴리스"):
                packages.latest(current)
        fetch.assert_called_once()

    def test_one_shared_job_removal_and_reenrollment_after_update(self):
        self.enroll()
        name = "other"
        archive = self.home / "other-v1.0.0.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("other/SKILL.md", "---\nname: other\nversion: 1.0.0\nchannel: stable\n---\n")
        meta, files = build.describe(archive, name, "owner/other", "1.0.0", "compat", [])
        manifest = archive.with_suffix(".update.json")
        manifest.write_bytes(build.encode(meta))
        with patch("scheduler.invoke") as job, self.m.session():
            self.m.enable(manifest)
            self.m.disable(packages.VMODEL)
            job.assert_not_called()
            updated = dict(meta, version="1.0.1")
            changed = {"SKILL.md": files["SKILL.md"].replace(b"1.0.0", b"1.0.1")}
            with patch("packages.latest", return_value=(updated, changed)):
                self.m.update(name, "run")
            job.return_value.stdout = task_xml(scheduler.Schedule(self.home, self.m.runner).argv)
            self.m.disable(name)
            self.assertTrue(job.called)
            self.assertFalse(self.m.entries)
            self.assertEqual(self.m.enable(manifest)["version"], "1.0.1")
            self.assertEqual(self.m.rollback(name)["version"], "1.0.0")

    def test_failed_job_creation_does_not_install_or_register(self):
        with patch("scheduler.invoke", side_effect=OSError("no session")), self.m.session():
            with self.assertRaises(OSError):
                self.m.enable()
            self.assertFalse(self.m.entries)
            self.assertFalse(self.m.db.exists())
            self.assertFalse((self.m.skills / packages.VMODEL).exists())
            job = scheduler.Schedule(self.home, self.program)
            self.assertFalse(any(p.exists() for p in job.files))

    def test_interrupted_update_recovers_on_next_invocation(self):
        self.enroll()
        name = packages.VMODEL
        target = self.m.skills / name
        token = "f" * 32
        with self.m.session():
            updater.save(self.m.journal, dict(id=token, name=name, prior=True))
            target.rename(self.m.backup(token))
            target.mkdir()
            (target / "SKILL.md").write_bytes(b"incomplete")
        other = updater.Manager(self.home, self.program)
        with other.session():
            self.assertFalse(other.journal.exists())
            packages.unchanged(target, other.entries[name]["files"])
            self.assertTrue((other.root / ("interrupted-" + token) / "SKILL.md").is_file())

    def test_changed_files_after_swap_are_quarantined_and_previous_copy_returns(self):
        self.enroll()
        name = packages.VMODEL
        prior = self.m.entries[name]
        target = self.m.skills / name

        def verify(path, expected):
            if path == target and (target / "SKILL.md").read_bytes() == b"candidate":
                raise OSError("post-install check")
            packages.unchanged(path, expected)

        with (
            self.m.session(),
            patch("manager.unchanged", side_effect=verify),
            patch(
                "packages.latest",
                return_value=(dict(prior["meta"], version="1.6.1"), {"SKILL.md": b"candidate"}),
            ),
        ):
            failed = self.m.update(name, "run")
        self.assertIn("post-install check", failed["result"])
        self.assertEqual(failed["version"], build.VERSION)
        packages.unchanged(target, prior["files"])

    def test_downgrade_and_prerelease_do_not_request_assets(self):
        meta, _, _ = updater.bootstrap(self.program, None)
        for tag in ("v1.4.0", "v1.5.0", "v1.5.1", "v1.5.2", "v1.5.3", "v1.5.4", "v1.5.5", "v1.6.0", "v1.6.1rc1", "v2.0.0", "v1.6.1"):
            release = dict(draft=False, prerelease=tag == "v1.6.1", tag_name=tag)
            with (
                self.subTest(tag=tag),
                patch("packages.fetch", return_value=json.dumps(release).encode()) as fetch,
            ):
                if tag in ("v1.4.0", "v1.5.0", "v1.5.1", "v1.5.2", "v1.5.3", "v1.5.4", "v1.5.5", "v1.6.0"):
                    self.assertIsNone(packages.latest(meta))
                else:
                    with self.assertRaises(packages.Hold):
                        packages.latest(meta)
                fetch.assert_called_once()

    def test_attempt_and_legacy_partial_effect_prevent_swap(self):
        name, _, _ = self.install_v14()
        folder = Path(os.environ["VMODEL_HOME"]) / "busy"
        folder.mkdir(parents=True)
        for row in (dict(phase="running"), dict(phase="settled", effect="partial")):
            (folder / "connection.json").write_bytes(build.encode(dict(attempts={"t": row})))
            with self.assertRaises(packages.Hold), self.m.session():
                self.m.enable(upgrade=True)
            self.assertEqual(self.m.status(name)["version"], "1.4.0")

    def test_macos_missing_service_or_file_is_already_removed(self):
        job = scheduler.Schedule(self.home, self.program, platform="darwin")
        path = next(iter(job.files))
        with patch.object(os, "getuid", return_value=501, create=True), patch("scheduler.invoke") as call:
            job.install()
            job.install()
            self.assertEqual(call.call_args.args[1], "print")
            call.side_effect = subprocess.CalledProcessError(113, ["launchctl", "bootout"])
            job.remove()
            self.assertFalse(path.exists())
            call.side_effect = None
            job.install()
            path.unlink()
            job.remove()
            self.assertEqual(call.call_args.args[1], "bootout")

    def test_failed_cleanup_revokes_consent_and_can_be_retried(self):
        self.enroll()
        name = packages.VMODEL
        with self.m.session(), patch("scheduler.Schedule.remove", side_effect=OSError("offline")):
            with self.assertRaisesRegex(packages.Hold, "예약 정리 대기"):
                self.m.disable(name)
        next_run = updater.Manager(self.home, self.program)
        with next_run.session(), patch("scheduler.invoke") as call:
            self.assertEqual(next_run.entries, {})
            self.assertEqual(next_run.cleanup, name)
            call.return_value.stdout = task_xml(scheduler.Schedule(self.home, next_run.runner).argv)
            next_run.disable(name)
            self.assertIsNone(next_run.cleanup)
            self.assertTrue(call.called)
        self.assertTrue((next_run.skills / name / "SKILL.md").exists())

    def test_linux_cleanup_retries_without_losing_modified_units(self):
        job = scheduler.Schedule(self.home, self.program, platform="linux")
        service, timer = job.files
        with patch("scheduler.invoke") as invoke:
            job.install()
            timer.write_bytes(b"manually customized")
            with self.assertRaisesRegex(packages.Hold, "예약 설정 보존"):
                job.remove()
            with self.assertRaisesRegex(packages.Hold, "예약 설정 보존"):
                job.install()
            self.assertEqual(timer.read_bytes(), b"manually customized")
            timer.write_bytes(job.files[timer])
            error = subprocess.CalledProcessError(1, ["systemctl"])
            invoke.side_effect = error
            with self.assertRaises(subprocess.CalledProcessError):
                job.remove()
            self.assertTrue(service.exists())
            timer.unlink()
            invoke.side_effect = [error, subprocess.CompletedProcess([], 0, b"not-found\n"), None]
            job.remove()
            self.assertFalse(service.exists())

    def test_windows_missing_task_is_safe_to_remove(self):
        job = scheduler.Schedule(self.home, self.program, platform="win32")
        with patch(
            "scheduler.invoke",
            side_effect=[
                subprocess.CalledProcessError(1, ["schtasks.exe"]),
                subprocess.CompletedProcess([], 0, b'"unrelated"'),
            ],
        ) as call:
            job.remove()
            self.assertEqual(call.call_count, 2)
            self.assertNotIn("/Delete", call.call_args.args)


if __name__ == "__main__":
    unittest.main()

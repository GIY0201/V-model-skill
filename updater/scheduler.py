# SPDX-License-Identifier: MPL-2.0
"""One current-user job shared by all enrolled skills. No shell command evaluation."""

import hashlib
import os
import plistlib
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

from packages import plain, require

LABEL = "com.giy0201.skill-updater"


def invoke(*args):
    if os.name == "nt" and args[0] == "schtasks.exe":
        args = (str(Path(os.environ["SystemRoot"]) / "System32/schtasks.exe"), *args[1:])
    return subprocess.run(args, check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=45)


def systemd_quote(arg):
    return '"' + arg.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


class Schedule:
    def __init__(self, home, program, platform=sys.platform, *, interpreter=None):
        self.platform = platform
        self.argv = [os.path.abspath(interpreter or sys.executable), "-I", str(program), "daily"]
        require(not any(ord(c) < 32 for arg in self.argv for c in arg), "예약 경로 오류")
        self.files = {}
        if platform == "darwin":
            path = home / "Library/LaunchAgents" / (LABEL + ".plist")
            self.files[path] = plistlib.dumps(
                dict(
                    Label=LABEL,
                    ProgramArguments=self.argv,
                    StartCalendarInterval=dict(Hour=12, Minute=30),
                )
            )
        elif platform == "linux":
            config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
            require(config.is_absolute(), "XDG_CONFIG_HOME 경로 확인")
            folder = config / "systemd/user"
            command = " ".join(map(systemd_quote, self.argv))
            self.files[folder / (LABEL + ".service")] = (
                "[Unit]\nDescription=Check registered skills\n[Service]\nType=oneshot\n"
                f"ExecStart={command}\nTimeoutStartSec=15min\n"
            ).encode()
            self.files[folder / (LABEL + ".timer")] = (
                "[Unit]\nDescription=Daily skill updates\n[Timer]\n"
                "OnCalendar=*-*-* 12:30:00\nPersistent=true\n[Install]\nWantedBy=timers.target\n"
            ).encode()
        elif platform == "win32":
            self.task = LABEL + "-" + hashlib.sha256(str(home).encode()).hexdigest()[:12]
            require(
                "%" not in "".join(self.argv) and len(subprocess.list2cmdline(self.argv)) <= 262,
                "Windows 예약 경로 확인 필요",
            )
        else:
            raise ValueError("지원 OS · macOS, Windows, Linux(systemd 사용자 세션)")

    def matches(self, path):
        try:
            plain(path)
        except FileNotFoundError:
            return False
        require(
            path.is_file() and path.read_bytes() == self.files[path],
            "다른 예약 설정 보존 · 파일 확인 필요 · " + str(path),
        )
        return True

    def install(self):
        created = []
        try:
            for path, content in self.files.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                if self.matches(path):
                    continue
                with path.open("xb") as stream:
                    created.append(path)
                    stream.write(content)
            if self.platform == "darwin":
                domain = f"gui/{os.getuid()}"
                if not created:
                    try:
                        invoke("/bin/launchctl", "print", domain + "/" + LABEL)
                        return
                    except subprocess.CalledProcessError:
                        pass
                invoke("/bin/launchctl", "bootstrap", domain, str(next(iter(self.files))))
            elif self.platform == "linux":
                invoke("systemctl", "--user", "daemon-reload")
                invoke("systemctl", "--user", "enable", "--now", LABEL + ".timer")
            else:
                try:
                    invoke(
                        "schtasks.exe",
                        "/Create",
                        "/TN",
                        self.task,
                        "/SC",
                        "DAILY",
                        "/ST",
                        "12:30",
                        "/IT",
                        "/TR",
                        subprocess.list2cmdline(self.argv),
                    )
                except subprocess.CalledProcessError:
                    if not self.windows_job():
                        raise
        except BaseException:
            for path in created:
                path.unlink(missing_ok=True)
            raise

    def windows_job(self):
        try:
            raw = invoke("schtasks.exe", "/Query", "/TN", self.task, "/XML").stdout
        except subprocess.CalledProcessError:
            # A missing task and access denial may share a return code. Check the current user's inventory.
            jobs = invoke("schtasks.exe", "/Query", "/FO", "CSV", "/NH").stdout.replace(b"\x00", b"")
            if self.task.encode().lower() in jobs.lower():
                raise
            return False
        # schtasks may redirect XML using the console code page despite its UTF-16 declaration.
        if b"\0" in raw[:64]:
            xml = raw.decode("utf-16")
        else:
            try:
                xml = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                xml = raw.decode("oem")
        actions = ElementTree.fromstring(xml).find("{*}Actions")
        require(
            actions is not None
            and len(actions) == 1
            and actions[0].findtext("{*}Command", "").strip('"') == self.argv[0]
            and actions[0].findtext("{*}Arguments") == subprocess.list2cmdline(self.argv[1:]),
            "수정된 Windows 예약 작업 보존",
        )
        return True

    def remove(self):
        for path in self.files:
            self.matches(path)
        if self.platform == "darwin":
            try:
                invoke("/bin/launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}")
            except subprocess.CalledProcessError as exc:
                if exc.returncode not in (3, 113):
                    raise
        elif self.platform == "linux":
            try:
                invoke("systemctl", "--user", "disable", "--now", LABEL + ".timer")
            except subprocess.CalledProcessError:
                state = invoke(
                    "systemctl", "--user", "show", LABEL + ".timer", "--property=LoadState", "--value"
                )
                if state.stdout.strip() != b"not-found":
                    raise
        elif self.windows_job():
            invoke("schtasks.exe", "/Delete", "/TN", self.task, "/F")
        for path in self.files:
            if self.matches(path):
                path.unlink(missing_ok=True)
        if self.platform == "linux":
            invoke("systemctl", "--user", "daemon-reload")

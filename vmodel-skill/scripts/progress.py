#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Opt-in project connection. No daemon or writes during status/compare."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys
import tempfile


def clock():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def text_json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)


def local(record):
    base = Path(os.environ.get("VMODEL_HOME", Path.home() / ".local" / "state" / "vmodel-skill"))
    return base / digest(str(record.resolve()).encode())


def inside(root, rel, reader, *, guide=False):
    reader.require(reader.relative(rel) or (guide and rel == GUIDES["copilot"]), "허용할 수 없는 상대 경로")
    p = root / rel
    reader.require(p.resolve() == p and root in p.resolve().parents, "심볼릭 링크·루트 밖 경로 제외")
    return p


def read(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("중복 키 · 대조 필요")
        return obj

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def replace(path, data, original):
    """Single cooperating writer, revalidate before atomic replace."""
    if path.is_symlink():
        raise ValueError("링크 저장 보류")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        draft = Path(tmp.name)
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        if original is None:
            os.link(draft, path)
        else:
            draft.chmod(stat.S_IMODE(path.stat().st_mode))
            if path.is_symlink() or path.read_bytes() != original:
                raise ValueError("저장 충돌 · 원본과 대기분을 유지했습니다")
            os.replace(draft, path)
        if path.read_bytes() != data:
            raise ValueError("반영 미확인 · 다시 대조하세요")
    finally:
        draft.unlink(missing_ok=True)


def save(path, value):
    replace(path, (text_json(value) + "\n").encode(), path.read_bytes() if path.exists() else None)


@contextmanager
def writer(base):
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = base / "writer"
    # Advisory locks are released by the OS even if the process dies.
    with lock.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def watched(state):
    return {
        m + "/" + k: v["watch"]
        for m, task in state.get("tasks", {}).items()
        for k, v in task["outputs"].items()
        if "watch" in v
    }


def git_state(root, allow):
    import subprocess

    if not allow:
        return {}

    def probe(*cmd):
        p = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), "--literal-pathspecs", *cmd],
            capture_output=True,
            timeout=8,
        )
        return p.stdout if not p.returncode else b""

    try:
        if not probe("rev-parse", "--is-inside-work-tree"):
            return {}
        return {
            "branch": digest(probe("symbolic-ref", "--short", "HEAD")),
            "head": digest(probe("rev-parse", "HEAD")),
            "index": digest(probe("ls-files", "--stage", "-z", "--", *allow)),
            "tracked": digest(probe("ls-tree", "HEAD", "-z", "--", *allow)),
        }
    except (OSError, subprocess.SubprocessError):
        return {}


def snapshot(root, allow, reader):
    res = {}
    for name in allow:
        path = inside(root, name, reader)
        if path.exists():
            reader.require(
                path.is_file() and path.stat().st_size <= 50 * 1024 * 1024,
                "허용된 일반 파일만 대조 가능 · 50 MiB 한도",
            )
            res[name] = digest(path.read_bytes())
        else:
            res[name] = None
    return res


def attempt_busy(config):
    return [v for v in config.get("attempts", {}).values() if v["phase"] not in ("settled", "cancelled")]


def blocked_tasks(config, doc):
    tasks = {k: set(v.get("refs", [])) for k, v in doc["items"].items() if k.startswith("M-")}
    active = {v["task"] for v in attempt_busy(config)}
    if config.get("paused") or active - set(tasks):
        return sorted(tasks)
    # Follow shared implementation boundaries, then block dependents only.
    parts = {r for m in active for r in tasks[m] if r.startswith(("D-", "I-"))}
    while True:
        before = len(parts)
        for k, v in doc["items"].items():
            if k.startswith("I-") and (k in parts or parts.intersection(v["refs"])):
                parts.update([k, *v["refs"]])
        if len(parts) == before:
            break
    active.update(m for m, refs in tasks.items() if refs & parts)
    while True:
        new = {m for m, refs in tasks.items() if refs & active} - active
        if not new:
            return sorted(active)
        active.update(new)


def compare(record, doc, raw, reader):
    record = record.resolve()
    path = local(record) / "connection.json"
    if not path.is_file():
        return {}, None
    cfg = read(path)
    if not cfg.get("enabled"):
        return dict(
            unknown=True, status="연결 해제", pending=len(cfg["events"]), busy=bool(attempt_busy(cfg))
        ), None
    if cfg["project"] != doc["project"] or cfg["record"] != str(record):
        return dict(unknown=True, status="연결 대상 불일치"), None
    state, _ = reader.management(raw, doc)
    paths = watched(state)
    files = snapshot(record.parent, cfg["allow"], reader)
    delta = {k for k in files if files[k] != cfg["baseline"].get(k)}
    changed = {k.split("/")[0] for k, rels in paths.items() if delta.intersection(rels)}
    git = git_state(record.parent, cfg["allow"])
    git_delta = git != cfg.get("git", {})
    gap = any(n not in files or files[n] is None for rels in paths.values() for n in rels)
    mismatch = cfg["documentHash"] != digest(raw.encode())
    linked = inside(record.parent, cfg["facts"], reader) if cfg.get("facts") else None
    if linked and not linked.is_file():
        gap = True
        linked = None
    missing_watch = any(
        "watch" not in output for t in state.get("tasks", {}).values() for output in t["outputs"].values()
    )
    unknown = (
        mismatch or git_delta or gap or missing_watch or not files or not paths or cfg.get("scope") != paths
    )
    return dict(
        changed=sorted(changed),
        covered=len(files),
        pending=len(cfg["events"]),
        busy=bool(attempt_busy(cfg) or cfg.get("paused")),
        busyIds=blocked_tasks(cfg, doc),
        paused=bool(cfg.get("paused")),
        pauseId=cfg.get("pauseId"),
        controlled=bool(cfg.get("control")),
        documentHash=digest(raw.encode()),
        unknown=unknown,
        checkedAt=clock(),
        baselineAt=cfg["checkedAt"],
        status="차이 있음" if mismatch or delta else "미확인" if unknown else "일치",
        gitChanged=git_delta,
        dirty=bool(delta or mismatch or git_delta),
    ), linked


GUIDES = {
    "codex": "AGENTS.md",
    "claude": "CLAUDE.md",
    "gemini": "GEMINI.md",
    "antigravity": "AGENTS.md",
    "copilot": ".github/copilot-instructions.md",
    "kiro": "AGENTS.md",
}


def instructions(record, tools):
    import shlex
    import subprocess

    def command(action):
        args = [sys.executable, "-I", str(Path(__file__).resolve()), action, record.name]
        return subprocess.list2cmdline(args) if os.name == "nt" else shlex.join(args)

    return {
        GUIDES[tool]: (
            "<!-- vmodel-skill:begin -->\n"
            "이 프로젝트의 변경 작업 전에는 " + command("status") + " 로 범위와 대기분을 확인한다.\n"
            "변경 후 응답 전에 "
            + command("sync")
            + " 를 실행한다. 복구 직후 새 변경이 남으면 한 번 더 동기화한다. "
            "정본을 다시 읽고 " + command("status") + " 로 미반영 여부를 확인한다.\n"
            "현재 산출물의 확인 범위, 차단 이유와 다음 후보를 설명한다. 인수나 실행 허가를 추정하지 않는다.\n"
            "결정과 장애는 근거가 있을 때만 정본에 기록한다. 조회·검토는 저장하지 않는다. "
            "불확실한 귀속은 미확인으로 남기고 추가 시험·외부 행동을 임의 실행하지 않는다.\n"
            "<!-- vmodel-skill:end -->\n"
        )
        for tool in tools
    }


def guides(record, reader, cfg, enable):
    edits = []
    for name, section in cfg["guides"].items():
        reader.require(name in GUIDES.values(), "알 수 없는 지침 파일")
        path = inside(record.parent, name, reader, guide=True)
        raw = path.read_bytes() if path.exists() else None
        data = (raw or b"").decode("utf-8")
        separators = cfg.setdefault("separators", {})
        if section in data:
            reader.require(data.count("<!-- vmodel-skill:") == 2, "중복 지침 · 먼저 대조 필요")
            if enable:
                continue
            chunk = separators.get(name, "") + section
            new = data.replace(chunk if chunk in data else section, "", 1)
        else:
            reader.require("<!-- vmodel-skill:" not in data, "직접 편집된 지침 구간 · 대조 필요")
            if not enable:
                continue
            separators[name] = "" if not data or data.endswith("\n") else "\n"
            new = data + separators[name] + section
        edits.append((path, raw, new))
    for path, raw, new in edits:
        path.parent.mkdir(exist_ok=True)
        replace(path, new.encode(), raw)


def ingest(doc, state, facts, core):
    """Only an explicit connected source may introduce evidence. Never execute its content."""
    if not facts:
        return []
    require = core.require
    require(
        facts["project"] == doc["project"] and facts["target"] == doc["target"], "대상 변경 · 기준 재확인"
    )
    ev = state.setdefault("evidence", {})
    added = []
    runs = {(e["run"], e["case"]): k for k, e in ev.items() if "run" in e}
    for key, receipt in facts.get("records", {}).items():
        e = receipt["entry"]
        if receipt.get("collect") is not True or receipt.get("authorized") is not True:
            continue
        require(e["kind"] in ("artifact", "observation"), "결정·승인은 자동 수집할 수 없음")
        if key in ev:
            require(e == ev[key], "근거 ID 충돌 · 원기록 유지")
            continue
        if "run" in e:
            pair = (e["run"], e["case"])
            if pair in runs:
                prior = runs[pair]

                def comparable(entry):
                    return {k: v for k, v in entry.items() if k not in ("source", "by")}

                require(
                    comparable(ev[prior]) == comparable(e)
                    and facts["records"].get(prior, {}).get("bindings") == receipt.get("bindings")
                    and facts["records"].get(prior, {}).get("samples") == receipt.get("samples"),
                    "같은 실행의 상충 결과 · 반영 보류",
                )
                continue
            runs[pair] = key
        ev[key] = e
        added.append(key)
        if e["kind"] != "observation":
            continue
        for k in e["refs"]:
            if not k.startswith("V-"):
                continue
            result = {name: e[name] for name in ("target", "basis", "env")}
            result.update(source=key, status=receipt["samples"][k]["status"])
            if any(e[f] != v for f, v in core.expectation(doc, doc["items"][k]).items()):
                doc.setdefault("history", []).append(dict(id=k, result=result))
                continue
            prior = doc.setdefault("results", {}).get(k)
            if prior:
                doc.setdefault("history", []).append(dict(id=k, result=prior))
                if (
                    prior["status"] == "conflict"
                    or {result["status"], prior["status"]} == {"pass", "fail"}
                    and prior.get("source") not in e.get("supersedes", [])
                ):
                    result["status"] = "conflict"
                if prior["status"] == "fail" and result["status"] == "skipped":
                    continue
            doc["results"][k] = result
    return added


def sync(record, raw, doc, state, cfg, base, core):
    reader = core.reader
    require = core.require
    original = record.read_bytes()
    require(original.decode("utf-8-sig") == raw, "문서가 변경됨 · 대조 필요")
    files = snapshot(record.parent, cfg["allow"], reader)
    delta = {k for k in files if files[k] != cfg["baseline"].get(k)}
    paths = watched(state)
    require(paths == cfg["scope"], "출력 감시 범위 변경 · 다시 연결 필요")
    require(all(f in files for names in paths.values() for f in names), "미승인 감시 경로")
    roots = {k.split("/")[0] for k, v in paths.items() if delta.intersection(v)}
    roots.update(d for m in list(roots) for d in doc["items"][m]["refs"] if d.startswith(("D-", "I-")))
    facts = core.load_facts(inside(record.parent, cfg["facts"], reader) if cfg["facts"] else None)
    git = git_state(record.parent, cfg["allow"])
    require(git.get("branch") == cfg.get("git", {}).get("branch"), "작업 브랜치 변경 · 기준 대조 필요")
    marker = digest(
        text_json(
            [cfg["documentHash"], cfg["checkedAt"], cfg["baseline"], files, sorted(cfg["events"]), git]
        ).encode()
    )
    already = any(isinstance(x, dict) and x.get("event") == marker for x in doc.get("history", []))
    # An edit or a second signal may arrive between document replacement and checkpoint.
    # Recover only the verified draft and its original checkpoint. Leave later edits pending.
    checkpoint = base / "checkpoint.json"
    if checkpoint.is_file() and cfg["documentHash"] != digest(raw.encode()):
        saved = read(checkpoint)
        if saved["parent"] == cfg["documentHash"] and saved["child"] == digest(raw.encode()):
            require((base / "unapplied.md").read_bytes() == original, "복구본 불일치")
            for event in saved["events"]:
                cfg["events"].pop(event, None)
            cfg.update(
                git=saved["git"], baseline=saved["files"], documentHash=saved["child"], checkedAt=saved["at"]
            )
            return dict(
                saved=False,
                recovered=True,
                added=[],
                affected=saved["affected"],
                pending=len(cfg["events"]),
                changedSinceRecovery=files != saved["files"] or git != saved["git"],
            )
    changes = core.impact(doc, None, roots)["affected"] if roots else []
    added = []
    if already:
        draft = base / "unapplied.md"
        require(not draft.exists() or draft.read_bytes() == original, "복구 중 수동 변경 · 대조 필요")
    if not already:
        for k in changes:
            old = doc.get("results", {}).get(k)
            if old and old["status"] in ("pass", "fail"):
                doc.setdefault("history", []).append(dict(id=k, result=old))
                doc["results"][k] = dict(old, status="stale")
        added = ingest(doc, state, facts, core)
    write = bool(not already and (delta or added or cfg["events"]))
    if write:
        doc.setdefault("history", []).append(
            dict(
                event=marker,
                at=clock(),
                affected=changes,
                filesChanged=len(delta),
                sources=added,
                signals=len(cfg["events"]),
            )
        )
        updated = raw
        ending = "\r\n" if "\r\n" in raw else "\n"
        for pattern, value in ((core.FENCE, doc), (reader.STATE, state)):
            match = pattern.search(updated)
            if not match:
                continue
            payload = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").replace("\n", ending)
            updated = updated[: match.start(1)] + payload + updated[match.end(1) :]
        data = (b"\xef\xbb\xbf" if original.startswith(b"\xef\xbb\xbf") else b"") + updated.encode()
        draft = base / "unapplied.md"
        replace(draft, data, draft.read_bytes() if draft.exists() else None)
        test, txt, _ = core.read_record(draft)
        report = core.evaluate(test, raw=txt, facts=facts, strict=True)
        require(not report["errors"], "검사 실패 · 미반영본 보존")
        require(cfg["documentHash"] == digest(raw.encode()), "문서 수정 충돌 · 미반영본 비교 필요")
        require(cfg["exclusive"], "단독 작성 보장 필요 · 미반영본 보존")
        require(not attempt_busy(cfg), "실행 미결 · 대기분 유지")
        require(files == snapshot(record.parent, cfg["allow"], reader), "저장 중 대상 변경")
        save(
            checkpoint,
            dict(
                parent=cfg["documentHash"],
                child=digest(updated.encode()),
                at=clock(),
                files=files,
                git=git,
                events=list(cfg["events"]),
                affected=changes,
            ),
        )
        replace(record, data, original)
        raw = updated
    elif not already:
        require(cfg["documentHash"] == digest(raw.encode()), "정본 변경 · 대조 후 acknowledge 필요")
    cfg.update(git=git, documentHash=digest(raw.encode()), baseline=files, checkedAt=clock(), events={})
    return dict(saved=bool(write), recovered=already, added=added, affected=changes)


def confirm(args, cfg, doc, raw, record, core, prior):
    """Consume one receipt issued by the connected, trusted external coordinator."""
    require = core.require
    phase = "resume" if args.action == "resume" else args.phase
    require(core.known(args.proof), "외부 확인 ID 필요")
    entries = read(inside(record.parent, cfg["control"], core.reader))
    proof = entries.get(args.proof, {})
    require(args.proof not in cfg.setdefault("consumed", {}), "이미 사용한 확인 ID")
    expected = dict(project=doc["project"], phase=phase, rev=doc["rev"], target=doc["target"])
    if phase != "resume":
        expected.update(event=args.event, task=args.ref)
    require(
        all(proof.get(k) == v for k, v in expected.items())
        and proof.get("authorized") is True
        and core.known(proof.get("by")),
        "확인 범위·권한·담당 불일치",
    )
    if phase in ("running", "reserved", "resume"):
        require(proof.get("documentHash") == digest(raw.encode()), "승인한 정본과 불일치")
        require(proof.get("pauseId") == cfg.get("pauseId"), "중단 전 승인 · 재확인 필요")
        require(
            not cfg["events"]
            and cfg["baseline"] == snapshot(record.parent, cfg["allow"], core.reader)
            and git_state(record.parent, cfg["allow"]) == cfg["git"],
            "미반영 변경 대조 필요",
        )
    if phase in ("running", "reserved"):
        scope = proof.get("scope")
        mode = proof.get("mode")
        require(
            mode in ("step", "continuous")
            and isinstance(scope, list)
            and args.ref in scope
            and (mode == "continuous" or scope == [args.ref]),
            "허용 범위·단계 경계 위반",
        )
        require(
            all(core.known(proof.get(k)) for k in ("request", "runner", "environment", "effects", "action")),
            "요청·담당·환경·외부 영향·행위 확인 필요",
        )
        require(proof.get("exclusive") is True, "외부 실행권 미확인")
        require(
            not prior or (prior.get("mode") == mode and prior.get("scope") == scope),
            "예약 범위 변경 · 취소 확인 필요",
        )
        require(
            not any(
                row.get("request") == proof["request"]
                and row["task"] != args.ref
                and (row.get("mode") == "step" or mode == "step")
                for row in cfg["attempts"].values()
            ),
            "단계 경계 도달 · 새 승인 필요",
        )
        require(
            not any(
                k != args.event
                and row.get("request") == proof["request"]
                and row["task"] == args.ref
                and row.get("effect") != "none"
                for k, row in cfg["attempts"].items()
            ),
            "반영된 요청 또는 대조 필요",
        )
        require(
            not any(
                row.get("request") == proof["request"] and row.get("scope") != scope
                for row in cfg["attempts"].values()
            ),
            "기존 요청 범위 변경 · 새 승인 필요",
        )
        facts = core.load_facts(inside(record.parent, cfg["facts"], core.reader) if cfg["facts"] else None)
        report = core.evaluate(doc, raw=raw, facts=facts, strict=True)
        require(not any("순환" not in e for e in report["errors"]), "설계 오류 또는 상충 근거 · 대조 필요")
        require(
            not facts.get("busy")
            or args.ref
            not in blocked_tasks(
                {"attempts": {m: {"task": m, "phase": "unknown"} for m in facts["busy"]}}, doc
            ),
            "원자료에 실행·예약 미결",
        )
        job = next((j for j in report["next"] if j["id"] == args.ref), None)
        require(
            job and job["action"] == proof["action"] and report["work"][args.ref]["tests"],
            "선행·차단·허용 작업 대조 필요",
        )
        if job["action"] == "검증":
            require(proof.get("tests") and set(proof["tests"]) <= set(job["tests"]), "검증 범위 위반")
    if phase in ("cancelled", "stopped", "settled", "resume"):
        require(proof.get("queueEmpty") is True and proof.get("stopped") is True, "정지와 예약 해제 미확인")
    if phase in ("cancelled", "settled", "resume"):
        require(
            proof.get("effect") in (("none",) if phase == "cancelled" else ("none", "applied", "partial")),
            "실제 반영 대조 필요",
        )
    if phase != "resume":
        for k in ("runner", "request", "action", "environment", "effects", "tests"):
            if k in prior:
                require(proof.get(k) == prior[k], "시도 도중 실행 범위 변경")
    cfg["consumed"][args.proof] = digest(text_json(proof).encode())
    return {
        k: proof[k]
        for k in ("runner", "request", "effect", "action", "environment", "effects", "tests", "scope", "mode")
        if k in proof and (k != "effect" or phase in ("settled", "cancelled"))
    }


def run(args, core):
    core.require(not args.record.is_symlink(), "정본은 링크가 아닌 실제 경로를 지정하세요")
    record = args.record.resolve(strict=args.action != "disconnect")
    if args.action == "disconnect":
        base = local(record)
        with writer(base):
            path = base / "connection.json"
            cfg = read(path)
            core.require(cfg["record"] == str(record), "연결 대상 불일치")
            cfg["enabled"] = False
            save(path, cfg)
            preserved = []
            for name, section in cfg["guides"].items():
                try:
                    guides(record, core.reader, dict(cfg, guides={name: section}), False)
                except (OSError, ValueError):
                    preserved.append(name)
            return dict(
                status="연결 해제",
                pending=len(cfg["events"]),
                checkedAt=cfg["checkedAt"],
                preserved=preserved,
                busy=bool(attempt_busy(cfg)),
            )
    doc, raw, _ = core.read_record(record)
    state = core.reader.parse(raw, doc)[0]
    base = local(record)
    path = base / "connection.json"
    require = core.require
    if args.action == "status":
        return compare(record, doc, raw, core.reader)[0] or {"status": "미연결"}
    with writer(base):
        cfg = read(path) if path.is_file() else {}
        if args.action == "connect":
            require(state, "형식 3의 관리 정보 필요")
            guides_map = instructions(record, args.tool)
            allow = sorted(set(args.allow + ([args.facts] if args.facts else [])))
            if args.control:
                require(
                    args.control not in {*allow, *GUIDES.values(), record.name}
                    and inside(record.parent, args.control, core.reader).is_file(),
                    "실행 증빙은 별도 파일 필요",
                )
            require(
                all(n in allow for names in watched(state).values() for n in names), "watch는 --allow로 명시"
            )
            require(
                record.name not in allow and not set(allow).intersection(guides_map), "자기 기록 감시 제외"
            )
            current = snapshot(record.parent, allow, core.reader)
            if (
                cfg.get("enabled")
                or cfg.get("events")
                or attempt_busy(cfg)
                or cfg.get("paused")
                or (
                    cfg
                    and (cfg.get("baseline") != current or cfg.get("documentHash") != digest(raw.encode()))
                    and cfg.get("allow") == allow
                )
            ):
                require(
                    cfg["project"] == doc["project"]
                    and cfg["allow"] == allow
                    and cfg["guides"] == guides_map
                    and cfg["scope"] == watched(state)
                    and cfg["facts"] == args.facts
                    and cfg.get("control") == args.control
                    and cfg["exclusive"] == args.exclusive,
                    "기존 연결과 다름 · 미반영분 확인 후 해제 필요",
                )
            else:
                require(not attempt_busy(cfg) and not cfg.get("events"), "미반영 신호·실행 대조 필요")
                cfg = dict(
                    enabled=True,
                    project=doc["project"],
                    record=str(record),
                    guides=guides_map,
                    allow=allow,
                    git=git_state(record.parent, allow),
                    scope=watched(state),
                    baseline=current,
                    facts=args.facts,
                    exclusive=args.exclusive,
                    documentHash=digest(raw.encode()),
                    checkedAt=clock(),
                    events={},
                    seen=cfg.get("seen", {}),
                    attempts=cfg.get("attempts", {}),
                    control=args.control,
                    consumed=cfg.get("consumed", {}),
                    pauseId=cfg.get("pauseId"),
                )
            require(not (set(allow) & set(GUIDES.values())), "지침 자체의 감시 제외")
            cfg["enabled"] = True
            guides(record, core.reader, cfg, True)
            result = dict(status="연결", guides=list(cfg["guides"]), covered=len(allow))
        else:
            require(
                cfg.get("enabled") and cfg["project"] == doc["project"] and cfg["record"] == str(record),
                "프로젝트 연결 필요",
            )
            if args.action in ("pause", "resume"):
                if args.action == "resume":
                    require(
                        cfg.get("paused") and args.proof and not attempt_busy(cfg),
                        "정지·반영 대조와 재개 승인 필요",
                    )
                    require(
                        cfg["documentHash"] == digest(raw.encode()) and not cfg["events"],
                        "미반영 기록 대조 필요",
                    )
                    if cfg.get("control"):
                        confirm(args, cfg, doc, raw, record, core, {})
                    cfg["resumeProof"] = args.proof
                else:
                    cfg["pauseId"] = os.urandom(16).hex()
                cfg["paused"] = args.action == "pause"
                result = dict(
                    paused=cfg["paused"], pauseId=cfg.get("pauseId"), busyIds=blocked_tasks(cfg, doc)
                )
            elif args.action == "acknowledge":
                require(
                    git_state(record.parent, cfg["allow"]).get("branch") == cfg.get("git", {}).get("branch"),
                    "브랜치 변경 · 재연결 필요",
                )
                require(args.digest == digest(raw.encode()), "대조한 정본 지문 필요")
                cfg["documentHash"] = args.digest
                result = dict(status="문서 대조", pending=len(cfg["events"]))
            elif args.action == "signal":
                require(
                    args.event and args.producer and args.ref in cfg["allow"], "생산자·이벤트·허용 경로 필요"
                )
                key = digest(text_json([args.producer, args.event]).encode())
                before = cfg["seen"].get(key)
                require(before is None or before == args.ref, "같은 이벤트의 경로 불일치")
                if not before:
                    cfg["events"][key] = dict(ref=args.ref, at=clock())
                    cfg["seen"][key] = args.ref
                result = dict(pending=len(cfg["events"]), duplicate=bool(before))
            elif args.action == "attempt":
                require(
                    args.event and args.ref in state.get("tasks", {}) and args.phase, "시도 ID·작업·단계 필요"
                )
                prior = cfg["attempts"].get(args.event, {})
                require(not prior or prior["task"] == args.ref, "다른 작업의 시도 ID")
                phases = {
                    "new": ["reserved", "running"],
                    "reserved": ["running", "stopping", "cancelled"],
                    "running": ["stopping", "unknown", "settled"],
                    "stopping": ["unknown", "stopped"],
                    "unknown": ["stopped", "settled"],
                    "stopped": ["settled"],
                }
                require(args.phase in phases.get(prior.get("phase", "new"), []), "중복 또는 잘못된 순서")
                if args.phase in ("running", "reserved"):
                    rest = dict(cfg, attempts={k: v for k, v in cfg["attempts"].items() if k != args.event})
                    require(args.ref not in blocked_tasks(rest, doc), "선행 실행·예약·반영 미확인")
                    require(cfg["documentHash"] == digest(raw.encode()), "정본 대조 필요")
                require(
                    args.phase not in ("settled", "cancelled", "stopped") or args.proof,
                    "실제 반영·정지 증빙 ID 필요",
                )
                fields = {}
                if cfg.get("control") and args.phase not in ("stopping", "unknown"):
                    fields = confirm(args, cfg, doc, raw, record, core, prior)
                row = dict(prior, task=args.ref, phase=args.phase, at=clock(), proof=args.proof)
                row.update(fields)
                cfg["attempts"][args.event] = row
                result = dict(
                    row,
                    busy=bool(attempt_busy(cfg)),
                    permit=bool(cfg.get("control") and args.phase == "running"),
                )
            else:
                result = sync(record, raw, doc, state, cfg, base, core)
        save(path, cfg)
        if args.action == "sync" and (result["saved"] or result["recovered"]):
            (base / "unapplied.md").unlink(missing_ok=True)
            (base / "checkpoint.json").unlink(missing_ok=True)
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action",
        choices=[
            "connect",
            "disconnect",
            "signal",
            "sync",
            "status",
            "acknowledge",
            "attempt",
            "pause",
            "resume",
        ],
    )
    p.add_argument("record", type=Path)
    p.add_argument("--allow", action="append", default=[])
    p.add_argument("--tool", action="append", choices=GUIDES, default=[])
    p.add_argument(
        "--exclusive", action="store_true", help="all writers coordinate or this is the sole writer"
    )
    for key in ("facts", "control", "event", "producer", "ref", "digest", "phase", "proof"):
        p.add_argument("--" + key)
    args = p.parse_args()
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        "core", Path(__file__).resolve().with_name("check_design.py")
    )
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    try:
        print(text_json(run(args, core)))
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as e:
        print(text_json({"error": str(e), "local": str(local(args.record))}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    # Isolated Python on Windows ignores PYTHONIOENCODING. Pipes carry UTF-8 JSON and paths.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())

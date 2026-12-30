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


def connection_state(cfg):
    """Remember observed paths and recover partial effects in older connections."""
    cfg["seenPaths"] = sorted(set(cfg.get("seenPaths", ())) | {
        name for name, value in cfg.get("baseline", {}).items() if value is not None
    })
    if "residual" not in cfg:
        cfg["residual"] = {
            key: {f: row.get(f, "") for f in ("task", "effects", "request", "at")}
            for key, row in cfg.get("attempts", {}).items()
            if row.get("phase") == "settled" and row.get("effect") == "partial"
        }
    return cfg


def residual_effects(config):
    """Applied-in-part attempts whose remainder nobody has reconciled yet."""
    return [dict(v, attempt=k) for k, v in config.get("residual", {}).items()]


def blocked_tasks(config, doc):
    tasks = {k: set(v.get("refs", [])) for k, v in doc["items"].items() if k.startswith("M-")}
    active = {v["task"] for v in attempt_busy(config)}
    active.update(r["task"] for r in residual_effects(config))
    if config.get("paused") or active - set(tasks):
        return sorted(tasks)
    # Two tasks that share a real read/write target or an external effect conflict even when
    # the design graph keeps them apart. Structure alone cannot see a shared device.
    files = {
        m: {f for key, rels in (config.get("scope") or {}).items() if key.split("/")[0] == m for f in rels}
        for m in tasks
    }
    effects = {}
    for row in attempt_busy(config) + residual_effects(config):
        if row.get("effects"):
            effects.setdefault(row["task"], set()).add(row["effects"])
    for shared in (files, effects):
        held = {x for m in active for x in shared.get(m, ())}
        if held:
            active.update(m for m, owned in shared.items() if set(owned) & held)
    # With complete, explicitly separate watch sets, an interface alone is not a
    # shared resource. Keep the broader fallback for undeclared outputs.
    fully_watched = set(config.get("fullyWatched", ()))
    held_tasks = active.copy()
    parts = {r for m in active for r in tasks[m] if r.startswith(("D-", "I-"))}
    while True:
        before = len(parts)
        for k, v in doc["items"].items():
            if k.startswith("I-") and (k in parts or parts.intersection(v["refs"])):
                parts.update([k, *v["refs"]])
        if len(parts) == before:
            break
    active.update(m for m, refs in tasks.items() if refs & parts
                  and not (m in fully_watched and held_tasks <= fully_watched))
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
    cfg = connection_state(read(path))
    if not cfg.get("enabled"):
        return dict(
            unknown=True,
            unknownScope="전체",
            status="연결 해제",
            pending=len(cfg["events"]),
            busy=bool(attempt_busy(cfg)),
            residual=residual_effects(cfg),
        ), None
    if cfg["project"] != doc["project"] or cfg["record"] != str(record):
        return dict(unknown=True, unknownScope="전체", status="연결 대상 불일치"), None
    state, notes, *_ = reader.parse(raw, doc, partial=True)
    unreadable = not state or any(n.startswith("읽기 제한") for n in notes)
    paths = watched(state)
    files = snapshot(record.parent, cfg["allow"], reader)
    delta = {k for k in files if files[k] != cfg["baseline"].get(k)}
    changed = {k.split("/")[0] for k, rels in paths.items() if delta.intersection(rels)}
    git = git_state(record.parent, cfg["allow"])
    git_delta = git != cfg.get("git", {})
    # A gap with a known boundary stays local. A gap in a shared source is held widely.
    gaps = {
        key.split("/")[0]
        for key, rels in paths.items()
        if any(n not in files or files[n] is None for n in rels)
    }
    mismatch = cfg["documentHash"] != digest(raw.encode())
    linked = inside(record.parent, cfg["facts"], reader) if cfg.get("facts") else None
    shared = False
    if linked and not linked.is_file():
        shared = True
        linked = None
    missing_watch = any(
        "watch" not in output for t in state.get("tasks", {}).values() for output in t["outputs"].values()
    )
    broad = bool(
        unreadable
        or mismatch
        or git_delta
        or shared
        or missing_watch
        or not files
        or not paths
        or cfg.get("scope") != paths
    )
    reasons = [
        name
        for name, flag in (
            ("기록 일부 판독 불가", unreadable),
            ("정본 지문 불일치", mismatch),
            ("Git 상태 변경", git_delta),
            ("대조 자료 없음", shared),
            ("감시 경로 미지정 출력", missing_watch),
            ("감시 범위 변경", bool(paths) and cfg.get("scope") != paths),
            ("감시 대상 없음", not files or not paths),
            ("감시 파일 누락", bool(gaps)),
        )
        if flag
    ]
    unknown = bool(broad or gaps)
    return dict(
        changed=sorted(changed),
        covered=len(files),
        pending=len(cfg["events"]),
        busy=bool(attempt_busy(cfg) or cfg.get("paused") or cfg.get("residual")),
        busyIds=blocked_tasks(cfg, doc),
        residual=residual_effects(cfg),
        paused=bool(cfg.get("paused")),
        pauseId=cfg.get("pauseId"),
        controlled=bool(cfg.get("control")),
        documentHash=digest(raw.encode()),
        unknown=unknown,
        unknownScope="전체" if broad else "국소" if gaps else "",
        unknownIds=sorted(gaps),
        unknownReasons=reasons,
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


def guide_id(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not info.st_ino or info.st_nlink != 1:
        return None
    return [info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns]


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
        edits.append((name, path, raw, new))
    created = cfg.setdefault("createdGuides", {})
    for name, path, raw, new in edits:
        path.parent.mkdir(exist_ok=True)
        # Old connections have no proof of creation. Preserve pre-existing empty
        # files and replacements, even when the managed block is all they contain.
        owned = created.get(name)
        if not enable and not new and owned and guide_id(path) == owned:
            reader.require(path.read_bytes() == raw and guide_id(path) == owned, "지침 파일 변경 · 정리 보류")
            path.unlink()
            continue
        replace(path, new.encode(), raw)
        if enable and raw is None:
            created[name] = guide_id(path)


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
    modern = state.get("schema") == 4
    runs = {}
    for key, entry in ev.items():
        if "run" in entry:
            for v in entry["refs"] if modern else [None]:
                runs[entry["run"], entry["case"], v] = key
    # Process superseded observations before corrections, regardless of export order.
    from graphlib import TopologicalSorter
    receipts = facts.get("records", {})
    incoming = {k: row for k, row in receipts.items()
                if row.get("collect") is True and row.get("authorized") is True}
    order = TopologicalSorter({k: set(row["entry"].get("supersedes", ())).intersection(incoming)
                               for k,row in incoming.items()})
    for key in order.static_order():
        receipt = incoming[key]
        e = receipt["entry"]
        require(e["kind"] in ("artifact", "observation"), "결정·승인은 자동 수집할 수 없음")
        if key in ev:
            stored = {x: y for x, y in ev[key].items() if x != "intake"}
            # An exact redelivery adds nothing. Different content behind the same ID is a
            # conflict to isolate, never a silent replacement of the first collection.
            require(stored == e, "근거 ID 충돌 · 원기록 유지")
            require(
                not ev[key].get("intake")
                or ev[key]["intake"] == core.engine.intake_digest(receipt),
                "최초 수집본과 다른 원자료 · 반영 보류",
            )
            continue
        if "run" in e:
            fresh = False
            for v in e["refs"] if modern else [None]:
                pair = (e["run"], e["case"], v)
                prior = runs.get(pair)
                if prior and prior not in e.get("supersedes", []):
                    original = facts["records"].get(prior, {})
                    require(original and (not ev[prior].get("intake")
                            or ev[prior]["intake"] == core.engine.intake_digest(original)),
                            "기존 실행 원본 대조 필요")
                    if not modern:
                        def comparable(entry):
                            return {k: v for k, v in entry.items() if k not in ("source", "by", "intake")}
                        require(comparable(ev[prior]) == comparable(e), "같은 실행의 상충 결과 · 반영 보류")
                    require(core.engine.run_digest(original, v) == core.engine.run_digest(receipt, v),
                            "같은 실행의 상충 결과 · 반영 보류")
                    continue
                runs[pair] = key
                fresh = True
            if not fresh:
                continue
        if state.get("schema", 0) >= 4:
            # Fix the whole accepted content once, so a later swap behind the same ID shows up.
            e = dict(e, intake=core.engine.intake_digest(receipt))
        ev[key] = e
        added.append(key)
        if e["kind"] != "observation":
            continue
        criteria = state.get("criteria", {})
        for k in e["refs"]:
            if not k.startswith("V-"):
                continue
            result = {name: e[name] for name in ("target", "basis", "env")}
            result.update(source=key, status=receipt["samples"][k]["status"])
            if any(e[f] != v for f, v in core.expectation(doc, doc["items"][k], criteria.get(k)).items()):
                doc.setdefault("history", []).append(dict(id=k, result=result))
                continue
            # Same adoption rules as a JUnit import, so the collection path cannot differ.
            supersedes = e.get("supersedes", [])
            if supersedes:
                # Corrections must identify the same fact before they can clear a failure.
                require(all(p in ev and core.engine.identity(ev[p], state["schema"]) ==
                            core.engine.identity(e, state["schema"]) for p in supersedes),
                        "정정 대상 불일치")
            core.adopt(doc, k, result, criteria, supersedes)
    return added


def patch_json(source, updated):
    """Keep spelling and whitespace of unchanged JSON spans in a sync.

    Sync changes object members and appends to history. Walk only changed
    containers using the standard decoder for keys and value boundaries.
    """
    decoder = json.JSONDecoder()
    def skip(pos):
        while pos < len(source) and source[pos] in " \n\t\r":
            pos += 1
        return pos

    def encode(value):
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ": "))

    def render(start, end, before, after):
        if before == after and encode(before) == encode(after):
            return source[start:end]
        if isinstance(before, dict) and isinstance(after, dict) and before.keys() <= after.keys():
            keys = list(before)
            extras = [encode(k) + ": " + encode(v) for k, v in after.items() if k not in before]
        elif isinstance(before, list) and isinstance(after, list) and len(before) <= len(after):
            keys = range(len(before))
            extras = [encode(v) for v in after[len(before):]]
        else:
            return encode(after)
        cursor = start + 1
        first = skip(cursor)
        pieces = []
        for i, k in enumerate(keys):
            pos = skip(cursor)
            if i:
                if source[pos] != ",":
                    raise ValueError("동기화 구분자 확인 필요")
                pos = skip(pos + 1)
            if isinstance(before, dict):
                key, pos = decoder.raw_decode(source, pos)
                pos = skip(pos)
                if key != k or source[pos] != ":":
                    raise ValueError("동기화 키 확인 필요")
                pos = skip(pos + 1)
            _, next_pos = decoder.raw_decode(source, pos)
            pieces.extend((source[cursor:pos], render(pos, next_pos, before[k], after[k])))
            cursor = next_pos
        if extras:
            gap = source[start + 1:first]
            if not keys:
                gap = ""
            pieces.append(("," + gap if keys else "") + ("," + gap).join(extras))
        return source[start:start + 1] + "".join(pieces) + source[cursor:end]

    pos = skip(0)
    original, end = decoder.raw_decode(source, pos)
    result = source[:pos] + render(pos, end, original, updated) + source[end:]
    if json.dumps(json.loads(result), sort_keys=True) != json.dumps(updated, sort_keys=True):
        raise ValueError("동기화 결과 불일치 · 원본 유지")
    return result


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
    modified_outputs = {k for k, v in paths.items() if delta.intersection(v)}
    roots = {k.split("/")[0] for k in modified_outputs}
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
        scopes = core.engine.binding_rows(doc, state, facts, core.impact)[0] if state.get("schema") == 4 else {}
        for k in changes:
            if k in scopes and not modified_outputs.intersection(scopes[k]):
                continue
            old = doc.get("results", {}).get(k)
            if old and old["status"] in ("pass", "fail"):
                doc.setdefault("history", []).append(dict(id=k, result=old))
                doc["results"][k] = dict(old, status="stale")
        added = ingest(doc, state, facts, core)
        if changes and added and state.get("schema") == 4:
            # A copy with a different ID cannot settle an unreviewed file change. The
            # draft is checked against the updated management block before committing.
            for k in changes:
                current = doc.get("results", {}).get(k, {})
                if current.get("source") not in added or k not in scopes or not modified_outputs.intersection(scopes[k]):
                    continue
                old = next((x["result"] for x in reversed(doc.get("history", []))
                            if x.get("id") == k and x.get("result",{}).get("status") in ("pass","fail")), None)
                if not old:
                    continue
                records = facts.get("records", {})
                before = records.get(old.get("source"), {}).get("bindings", {}).get(k)
                after = records.get(current["source"], {}).get("bindings", {}).get(k)
                if not before or before == after:
                    doc.setdefault("history", []).append(dict(id=k,result=current))
                    doc["results"][k] = dict(current, status="stale")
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
        for pattern, value in ((core.FENCE, doc), (reader.STATE, state)):
            match = pattern.search(updated)
            if not match:
                continue
            payload = patch_json(match[1], value)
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


def consumed_start(cfg, entries, event, task, phases):
    """Only the unchanged receipt actually consumed for this attempt can recover its scope."""
    for phase in phases:
        matches = [
            row for key, row in entries.items()
            if isinstance(row, dict) and row.get("event") == event and row.get("task") == task
            and row.get("phase") == phase and row.get("project") == cfg["project"]
            and row.get("authorized") is True
            and cfg["consumed"].get(key) == digest(text_json(row).encode())
        ]
        if len(matches) == 1:
            return matches[0]
    return {}


def matches_residual(cfg, entries, key, proof):
    row = cfg["residual"][key]
    required = ("task", "effects", "environment", "target", "action")
    if any(not row.get(f) for f in required):
        # Never infer missing attributes from the new request or the current document.
        old = cfg["attempts"].get(key, {})
        start = consumed_start(cfg, entries, key, row["task"], ("running",))
        if not start or old.get("phase") != "settled" or old.get("effect") != "partial":
            return False
        if any(row.get(f) != start.get(f) for f in ("request", "effects", "task")):
            return False
        if any(old.get(f) != start.get(f) for f in ("request", "effects", "task", "runner", "action", "environment")):
            return False
        if any(row.get(f) and row[f] != start.get(f) for f in required):
            return False
        row = start
    return all(row.get(f) == proof[f] for f in required)


def confirm(args, cfg, doc, raw, record, core, prior, state):
    """Consume one receipt issued by the connected, trusted external coordinator."""
    require = core.require
    phase = "resume" if args.action == "resume" else args.phase
    require(core.known(args.proof), "외부 확인 ID 필요")
    entries = read(inside(record.parent, cfg["control"], core.reader))
    proof = entries.get(args.proof, {})
    require(args.proof not in cfg.setdefault("consumed", {}), "이미 사용한 확인 ID")
    finishing = phase in ("cancelled", "stopped", "settled")
    if finishing:
        # Never validate a historical attempt against a later revision. Older installations
        # may have only the consumed receipt digest. Recover from the exact original if possible.
        start = prior.get("start")
        if not start:
            start = consumed_start(cfg, entries, args.event, args.ref, ("running", "reserved"))
            require(start, "시작 당시 원본 증빙 필요")
    else:
        start = doc
    expected = dict(project=cfg["project"], phase=phase, rev=start["rev"], target=start["target"])
    if phase != "resume":
        expected.update(event=args.event, task=args.ref)
    require(
        all(proof.get(k) == v for k, v in expected.items())
        and proof.get("authorized") is True
        and core.known(proof.get("by")),
        "확인 범위·권한·담당 불일치",
    )
    if phase in ("running", "reserved", "resume"):
        require(cfg["documentHash"] == digest(raw.encode()), "정본 대조 필요")
        require(not cfg.get("paused") or phase == "resume", "전체 중단 중")
        require(not prior or not prior.get("stopRequested"), "중단 요청한 예약")
        require(not prior or prior.get("start") == {
            "rev": doc["rev"], "target": doc["target"], "documentHash": digest(raw.encode())
        }, "예약 당시 범위와 불일치")
        require(proof.get("documentHash") == digest(raw.encode()), "승인한 정본과 불일치")
        require(proof.get("pauseId") == cfg.get("pauseId"), "중단 전 승인 · 재확인 필요")
        require(
            not cfg["events"]
            and cfg["baseline"] == snapshot(record.parent, cfg["allow"], core.reader)
            and git_state(record.parent, cfg["allow"]) == cfg["git"],
            "미반영 변경 대조 필요",
        )
    if phase in ("running", "reserved", "resume"):
        facts = core.load_facts(inside(record.parent, cfg["facts"], core.reader) if cfg["facts"] else None)
        report = core.evaluate(doc, raw=raw, facts=facts, strict=True)
        context = report["context"]
        require(not context["example"], "예시·가상 자료로 실제 착수 불가")
        require(not context["targetMismatch"], "원자료 대상 불일치 · 실제 허가 없음")
        require(context["verified"] and facts.get("reviewed") is True,
                "연결한 원자료와 현재 구성 대조 필요 · 실제 허가 없음")
        require(not context["degraded"] and not report["errors"], "읽기 제한 · 설계·근거 대조 필요")
        unresolved = context["openChanges"]
        require(not unresolved or (phase != "resume" and args.ref not in report["impact"]["affected"]
                and not set(report["work"][args.ref]["tests"]).intersection(report["impact"]["affected"])),
                "미결 변경 대조 필요")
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
        # An applied-in-part remainder is not reauthorized by a new request ID or another task.
        claimed = proof.get("reconciles", [])
        residual = cfg.get("residual", {})
        require(
            isinstance(claimed, list) and all(core.known(k) for k in claimed)
            and len(set(claimed)) == len(claimed) and set(claimed) <= set(residual)
            and all(matches_residual(cfg, entries, k, proof) for k in claimed),
            "정산 대상 시도 ID 확인",
        )
        require(
            not {k for k, r in cfg.get("residual", {}).items() if r["task"] == args.ref} - set(claimed),
            "미확인 잔여 효과 · 잔여분 정산 후 새 승인",
        )
        require(not any(
            row.get("effects") == proof["effects"] for key, row in cfg["attempts"].items()
            if key != args.event and row["phase"] not in ("settled", "cancelled")
        ) and not any(row.get("effects") == proof["effects"] for key, row in residual.items()
                      if key not in claimed), "같은 외부 효과 실행·잔여 대조 필요")
        require(
            not facts.get("busy")
            or args.ref
            not in blocked_tasks(
                {"attempts": {m: {"task": m, "phase": "unknown"} for m in facts["busy"]}, "scope": cfg["scope"]}, doc
            ),
            "원자료에 실행·예약 미결",
        )
        require(not any(r.get("task") == args.ref or r.get("effects") == proof["effects"]
                        for r in facts.get("residual", [])), "원자료 잔여 효과 대조 필요")
        job = next((j for j in report["next"] if j["id"] == args.ref), None)
        require(
            job and job["action"] == proof["action"] and report["work"][args.ref]["tests"],
            "선행·차단·허용 작업 대조 필요",
        )
        # Missing at connection is a valid baseline for a new output only.
        # A deleted file still fails the snapshot comparison before this point.
        required_tasks = {args.ref, *core.engine.ancestors(doc, args.ref)}
        recorded_outputs = {
            e["task"] + "/" + e["output"] for e in state.get("evidence", {}).values()
            if e.get("kind") == "artifact" and not e.get("historical") and e["target"] == doc["target"]
        }
        seen_paths = set(cfg.get("seenPaths", ()))
        for output, paths in cfg["scope"].items():
            task = output.split("/")[0]
            if task not in required_tasks:
                continue
            first_output = (
                task == args.ref and job["action"] == "구현"
                and output not in facts.get("outputs", {}) and output not in recorded_outputs
            )
            require(
                all(p in cfg["baseline"] and (cfg["baseline"][p] or (first_output and p not in seen_paths))
                    for p in paths),
                "감시 파일 누락 · 실제 허가 없음",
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
    if phase not in ("running", "reserved"):
        require("reconciles" not in proof, "잔여 정산은 별도 승인 범위에서 확인")
    if phase != "resume":
        for k in ("runner", "request", "action", "environment", "effects", "tests"):
            if k in prior:
                require(proof.get(k) == prior[k], "시도 도중 실행 범위 변경")
    if phase in ("running", "reserved", "resume"):
        require(record.read_bytes().decode("utf-8-sig") == raw
                and cfg["baseline"] == snapshot(record.parent, cfg["allow"], core.reader)
                and read(inside(record.parent, cfg["control"], core.reader)).get(args.proof) == proof,
                "확인 중 입력 변경 · 재확인 필요")
    cfg["consumed"][args.proof] = digest(text_json(proof).encode())
    return {
        k: proof[k]
        for k in (
            "runner",
            "request",
            "effect",
            "action",
            "environment",
            "effects",
            "tests",
            "scope",
            "mode",
            "reconciles",
        )
        if k in proof and (k != "effect" or phase in ("settled", "cancelled"))
    }


def run(args, core):
    core.require(not args.record.is_symlink(), "정본은 링크가 아닌 실제 경로를 지정하세요")
    halting = args.action == "pause" or (args.action == "attempt" and args.phase in (
        "stopping", "unknown", "cancelled", "stopped", "settled"
    ))
    record = args.record.resolve(strict=not halting and args.action != "disconnect")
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
    unreadable = ""
    # A broken document must never stop a stop. Stop intent is recorded either way, and the
    # actual halt is still confirmed against the runner.
    try:
        doc, raw, _ = core.read_record(record)
        state = core.reader.parse(raw, doc, partial=args.action == "status" or halting)[0]
        if args.action in ("sync", "acknowledge", "connect", "resume") or (
            args.action == "attempt" and not halting
        ):
            core.require(state, "지원하는 관리 기록 필요")
            if args.action in ("sync", "acknowledge"):
                core.require(not core.inspect(doc)[0], "설계 구조 오류 · 반영 보류")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        if not halting:
            raise
        doc, raw, state, unreadable = None, None, {}, str(exc)
    base = local(record)
    path = base / "connection.json"
    require = core.require
    if args.action == "status":
        return compare(record, doc, raw, core.reader)[0] or {"status": "미연결"}
    with writer(base):
        cfg = connection_state(read(path)) if path.is_file() else {}
        if args.action == "connect":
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
                or cfg.get("residual")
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
                    fullyWatched=[m for m,t in state.get("tasks", {}).items()
                                  if all(o.get("watch") for o in t["outputs"].values())],
                    baseline=current,
                    seenPaths=sorted(set(cfg.get("seenPaths", ())).intersection(allow)),
                    facts=args.facts,
                    exclusive=args.exclusive,
                    documentHash=digest(raw.encode()),
                    checkedAt=clock(),
                    events={},
                    seen=cfg.get("seen", {}),
                    attempts=cfg.get("attempts", {}),
                    residual=cfg.get("residual", {}),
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
                (cfg.get("enabled") or halting)
                and cfg["record"] == str(record)
                and (halting or cfg["project"] == doc["project"]),
                "프로젝트 연결 필요",
            )
            if args.action in ("pause", "resume"):
                if args.action == "resume":
                    require(
                        cfg.get("paused") and args.proof and not attempt_busy(cfg),
                        "정지·반영 대조와 재개 승인 필요",
                    )
                    # Resume only releases the global pause. Residuals remain locked individually.
                    require(not cfg.get("residual") or cfg.get("control"), "미대조 잔여 효과")
                    require(
                        cfg["documentHash"] == digest(raw.encode()) and not cfg["events"],
                        "미반영 기록 대조 필요",
                    )
                    if cfg.get("control"):
                        confirm(args, cfg, doc, raw, record, core, {}, state)
                else:
                    cfg["pauseId"] = os.urandom(16).hex()
                    for row in cfg.get("attempts", {}).values():
                        if row["phase"] not in ("settled", "cancelled"):
                            row["stopRequested"] = clock()
                cfg["paused"] = args.action == "pause"
                result = dict(
                    paused=cfg["paused"],
                    pauseId=cfg.get("pauseId"),
                    busyIds=(
                        sorted({v["task"] for v in cfg.get("attempts", {}).values()})
                        if doc is None
                        else blocked_tasks(cfg, doc)
                    ),
                    stopRequested=sorted(
                        k for k, v in cfg.get("attempts", {}).items() if v.get("stopRequested")
                    ),
                    residual=residual_effects(cfg),
                    documentUnreadable=unreadable,
                    stopConfirmed=False,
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
                require(args.event and args.phase, "시도 ID·단계 필요")
                prior = cfg["attempts"].get(args.event, {})
                if halting:
                    # Only an existing attempt can be halted while the record is unreadable.
                    require(prior, "판독 불가 · 기존 시도에만 중지 기록 가능")
                    args.ref = args.ref or prior["task"]
                else:
                    require(args.ref in state.get("tasks", {}), "시도 ID·작업·단계 필요")
                require(not prior or prior["task"] == args.ref, "다른 작업의 시도 ID")
                phases = {
                    "new": ["reserved", "running"],
                    "reserved": ["running", "stopping", "unknown", "cancelled"],
                    "running": ["stopping", "unknown", "settled"],
                    "stopping": ["unknown", "stopped"],
                    "unknown": ["stopped", "settled"],
                    "stopped": ["settled"],
                }
                require(args.phase in phases.get(prior.get("phase", "new"), []), "중복 또는 잘못된 순서")
                require(
                    args.phase not in ("settled", "cancelled", "stopped") or args.proof,
                    "실제 반영·정지 증빙 ID 필요",
                )
                fields = {}
                if cfg.get("control") and args.phase not in ("stopping", "unknown"):
                    # The receipt is the authority on what this approval may also reconcile.
                    fields = confirm(args, cfg, doc, raw, record, core, prior, state)
                if args.phase in ("running", "reserved"):
                    require(watched(state) == cfg["scope"], "감시 범위 변경 · 재연결 필요")
                    fields["start"] = dict(rev=doc["rev"], target=doc["target"], documentHash=digest(raw.encode()))
                    cleared = set(fields.get("reconciles", []))
                    rest = dict(
                        cfg,
                        attempts={k: v for k, v in cfg["attempts"].items() if k != args.event},
                        residual={k: v for k, v in cfg.get("residual", {}).items() if k not in cleared},
                    )
                    require(args.ref not in blocked_tasks(rest, doc), "선행 실행·예약·반영 미확인")
                    require(cfg["documentHash"] == digest(raw.encode()), "정본 대조 필요")
                row = dict(prior, task=args.ref, phase=args.phase, at=clock(), proof=args.proof)
                row.update(fields)
                if args.phase == "stopping":
                    row["stopRequested"] = clock()
                cfg["attempts"][args.event] = row
                # Stopping the runner and reconciling what it actually applied are separate.
                # A remainder stays open against its task and effects until it is reconciled.
                residual = cfg.setdefault("residual", {})
                if args.phase == "running":
                    for key in fields.get("reconciles", []):
                        residual.pop(key, None)
                if args.phase == "settled" and row.get("effect") == "partial":
                    residual[args.event] = dict(
                        task=args.ref,
                        request=row.get("request", ""),
                        effects=row.get("effects", ""),
                        target=row.get("start", {}).get("target"),
                        environment=row.get("environment"),
                        action=row.get("action"),
                        at=clock(),
                    )
                result = dict(
                    row,
                    busy=bool(attempt_busy(cfg)),
                    documentUnreadable=unreadable,
                    stopConfirmed=bool(cfg.get("control") and args.phase in ("stopped", "settled", "cancelled")),
                    residual=residual_effects(cfg),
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

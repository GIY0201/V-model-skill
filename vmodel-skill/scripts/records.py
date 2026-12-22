# SPDX-License-Identifier: MPL-2.0
"""Design input contract and scenario parser."""

import json
import re
from collections import defaultdict
from pathlib import PureWindowsPath


def require(ok, message):
    if not ok:
        raise ValueError(message)


def string(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip() == value


def known(value):
    return string(value) and value.casefold() not in {
        "?",
        "-",
        "—",
        "unknown",
        "tbd",
        "todo",
        "tba",
        "none",
        "null",
        "n/a",
        "미정",
        "미확인",
        "미결",
        "미확정",
        "없음",
    }


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"중복 키 또는 ID {key}")
        result[key] = value
    return result


def fields(obj, allowed, context):
    require(isinstance(obj, dict), f"{context} 객체 필요")
    unknown = sorted(set(obj) - set(allowed))
    require(not unknown, f"{context} 알 수 없는 필드 {unknown}")


HEADER = "Scenario From Event To Via If State V".split()
LOCAL_HEADER = "상황 주체 동작 상대 연결 분기 전이 검증".split()
STATE = re.compile(r"^```project-state[ \t]*\r?\n(.*?)^```[ \t]*\r?$", re.M | re.S)


def cell_list(line):
    return [v.strip() for v in line.strip().removeprefix("|").removesuffix("|").split("|")]


def prose(raw):
    """Keep source line numbers and table boundaries, skipping fenced examples."""
    fence = ""
    for n, line in enumerate(raw.splitlines() + [""], 1):
        code = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            if line.strip().rstrip(fence[0]) == "" and len(line.strip()) >= len(fence):
                fence = ""
            continue
        if code:
            fence, start = code[1], n
        yield n, line.strip()
    if fence:
        raise ValueError(f"{start}행 닫히지 않은 코드 블록")


def records(raw):
    """Reject ambiguous tables before any partial scenario is published."""
    title, table, titles = "", None, {}
    count = 0
    for n, line in prose(raw):
        if not line.startswith("|"):
            require(not table or count > 0, f"{n}행 {table} 시나리오 데이터 없음")
            table = None
            if line.startswith("#"):
                title = line.lstrip("# ").strip()
            continue
        cells = cell_list(line)
        is_header = cells in (LOCAL_HEADER, HEADER)
        if is_header or table is None:
            likely = (
                cells[0] in ("상황", "Scenario")
                and len(cells) >= 6
                or max(len(set(cells) & set(h)) for h in (LOCAL_HEADER, HEADER)) >= 5
            )
            require(
                is_header or not likely, f"{n}행 {title} 시나리오 머리글 오류 · " + " / ".join(LOCAL_HEADER)
            )
            if not is_header:
                continue
            require(title, f"{n}행 시나리오 기능 제목 필요")
            require(title not in titles, f"{n}행 {title} 기능 중복 · 첫 표 {titles.get(title)}행")
            titles[title] = n
            table, count = title, 0
            continue
        require(len(cells) == 8, f"{n}행 {table} 시나리오 8열 필요")
        if count == 0:
            require(all(re.fullmatch(r":?-+:?", c) for c in cells), f"{n}행 {table} 구분선 오류")
            count = -1
            continue
        require(not all(re.fullmatch(r":?-+:?", c) for c in cells), f"{n}행 중복 구분선")
        count = max(count, 0) + 1
        yield table, n, ["" if c in ("-", "—") else c for c in cells]


def split_pair(text, sep, line):
    if not text:
        return []
    fields = [x.strip() for x in text.split(sep)]
    require(len(fields) == 2 and all(map(known, fields)), f"{line}행 {sep} 양쪽 값 확인")
    return fields


def structure(items, state):
    arch = state.get("architecture", {})
    fields(arch, {"groups", "flows"}, "architecture")
    groups, signals = arch.get("groups", {}), arch.get("flows", {})
    require(isinstance(groups, dict) and isinstance(signals, dict), "groups·flows 객체 필요")
    parent = {}
    for key, group in groups.items():
        fields(group, {"name", "children"}, key)
        require(
            re.fullmatch(r"N-[A-Za-z0-9][\w-]*", key)
            and known(group.get("name"))
            and isinstance(group.get("children"), list)
            and group["children"],
            f"{key} 구성 그룹 오류",
        )
        for part in group["children"]:
            require(
                isinstance(part, str)
                and part not in parent
                and (part in groups or part.startswith("D-") and part in items),
                f"{key} 하위 구성 누락 또는 부모 중복 {part}",
            )
            parent[part] = key
    for key in groups:
        seen = set()
        while key in parent:
            require(key not in seen, f"구성 그룹 순환 {key}")
            seen.add(key)
            key = parent[key]
    links = []
    for key, flows in signals.items():
        require(
            key in items and key.startswith("I-") and isinstance(flows, list) and flows,
            f"{key} 인터페이스 확인",
        )
        ends = items[key].get("refs", [])
        for row in flows:
            fields(row, {"from", "payload", "unit", "onFailure"}, key)
            require(
                len(ends) == 2
                and row.get("from") in ends
                and known(row.get("payload"))
                and all(map(string, row.values())),
                f"{key} 방향·신호 확인",
            )
            links.append(
                dict(
                    via=key,
                    src=row["from"],
                    dst=next(e for e in ends if e != row["from"]),
                    failure=row.get("onFailure", ""),
                    label=row["payload"] + (f" ({row['unit']})" if "unit" in row else ""),
                )
            )
    return groups, links


def scenarios(raw, items, links):
    by_feature = {}
    declared = {link["via"] for link in links}
    inferred = []
    for name, line, cells in records(raw):
        case, src, event, dst, via, guard, transition, checks = cells
        require(known(case) and known(event) and src, f"{line}행 상황·주체·동작 확인")
        for k in (src, dst or src):
            require(
                (k.startswith("D-") and k in items) or (k.startswith("@") and known(k[1:])),
                f"{line}행 알 수 없는 참여자 {k}",
            )
        tests = [v.strip() for v in checks.split(",")] if checks else []
        require(
            len(tests) == len(set(tests)) and all(k.startswith("V-") and k in items for k in tests),
            f"{line}행 검증 참조 확인",
        )
        kind = "send"
        for prefix in ("reply", "missing", "unsent"):
            if via == prefix or via.startswith(prefix + " "):
                kind, via = prefix, via[len(prefix) :].strip()
                break
        if not dst or src == dst:
            require(not via and kind == "send", f"{line}행 로컬 동작에는 연결 없음")
            kind, dst = "local", src
        require(not (src.startswith("@") and dst.startswith("@")), f"{line}행 시스템 구성요소 필요")
        if via:
            require(
                via.startswith("I-") and via in items and set(items[via].get("refs", [])) == {src, dst},
                f"{line}행 {via} 연결 양끝 불일치",
            )
            if via in declared:
                require(
                    any(e["via"] == via and e["src"] == src and e["dst"] == dst for e in links),
                    f"{line}행 {via} 신호 방향 불일치",
                )
        elif kind != "local":
            require(src.startswith("@") or dst.startswith("@"), f"{line}행 내부 신호의 인터페이스 누락")
        if kind not in ("local", "missing", "unsent") and via not in declared:
            link = dict(src=src, dst=dst, via=via, label=event)
            if link not in inferred:
                inferred.append(link)
        change = split_pair(transition.replace("->", "→"), "→", line)
        decision = split_pair(guard, "=", line)
        steps = by_feature.setdefault(name, {}).setdefault(case, [])
        if change:
            prior = next((s["change"][1] for s in reversed(steps) if s["change"]), None)
            require(not prior or change[0] == prior, f"{line}행 이전 상태 {prior}와 전이 불일치")
        steps.append(
            dict(
                src=src,
                dst=dst,
                event=event,
                via=via,
                kind=kind,
                decision=decision,
                change=change,
                tests=tests,
                line=line,
            )
        )
    links.extend(inferred)
    features = []
    for name, cases in by_feature.items():
        branches = defaultdict(dict)
        for steps in cases.values():
            for s in steps:
                if s["decision"]:
                    question, answer = s["decision"]
                    action = (s["src"], s["event"], s["dst"], s["kind"], s["via"])
                    prev = branches[question].setdefault(answer, action)
                    require(prev == action, f"{s['line']}행 같은 분기 조건에 상충하는 동작")
        decisions = [k for k, routes in branches.items() if len(set(routes.values())) > 1]
        rows = []
        for case, steps in cases.items():
            modes = []
            if any(s["kind"] != "local" for s in steps):
                modes.append("sequence")
            if any(s["change"] and s["change"][0] != s["change"][1] for s in steps):
                modes.append("state")
            guarded = [s for s in steps if s["decision"] and s["decision"][0] in decisions]
            # Do not repeat a state chart for guards that only choose the next state.
            if guarded and ("state" not in modes or any(not s["change"] for s in guarded)):
                modes.append("activity")
            rows.append(dict(name=case, steps=steps, modes=modes or ["steps"]))
        features.append(dict(name=name, cases=rows))
    return features


def relative(name):
    return (
        known(name)
        and not PureWindowsPath(name).anchor
        and "\\" not in name
        and not any(
            x in ("", ".", "..")
            # `.github` holds ordinary project files; `.git` itself stays out.
            or x.lower() != ".github"
            and x.lower().startswith((".env", ".git", ".ssh"))
            or x.lower() in ("credentials", "secrets", "id_rsa", "id_ed25519")
            or x.lower().endswith((".key", ".pem", ".p12"))
            for x in name.split("/")
        )
    )


def strings(values):
    return (
        isinstance(values, list) and values and all(map(string, values)) and len(set(values)) == len(values)
    )


def valid_fields(value, required, optional, context, structured=()):
    fields(value, (required + " " + optional).split(), context)
    for name in set(required.split()) | value.keys():
        if name not in structured:
            require(string(value.get(name)), f"{context}.{name} 문자열 필요")


def migration_hints(state, doc):
    """Give read-only conversion candidates. Old facts cannot authorize new results."""
    schema = state["schema"]
    notes = []
    if schema not in (1, 2):
        return notes
    if state.get("project") != doc["project"] or state.get("designRev") != doc["rev"]:
        return ["프로젝트 또는 개정 불일치 · 변환 후보 보류"]
    tasks = state.get("tasks", {})
    if isinstance(tasks, dict):
        for k, task in tasks.items():
            members = task.get("outputs") if isinstance(task, dict) else None
            if isinstance(members, list):
                valid = k in doc["items"] and k.startswith("M-") and strings(members)
                notes.append(
                    k
                    + (
                        " 출력 키 후보 · " + ", ".join(members) + " · 각 watch 확인 필요"
                        if valid
                        else " 출력 대응 미확인"
                    )
                )
    flows = state.get("flows", [])
    if isinstance(flows, dict):
        flows = [
            dict(row, interface=k)
            for k, rows in flows.items()
            if isinstance(rows, list)
            for row in rows
            if isinstance(row, dict)
        ]
    if not isinstance(flows, list):
        return notes + ["기존 flows 형식 확인 필요"]
    arch = state.get("architecture", {})
    current = arch.get("flows", {}) if isinstance(arch, dict) else {}
    for i, row in enumerate(flows):
        if not isinstance(row, dict):
            notes.append(f"flows[{i}] 양끝·방향 확인 필요")
            continue
        k = row.get("interface")
        text = f"flows[{i}] {k}"
        ends = doc["items"].get(k, {}).get("refs", []) if isinstance(k, str) else []
        src, dst = row.get("from"), row.get("to")
        if (
            len(ends) != 2
            or not k.startswith("I-")
            or src == dst
            or src not in ends
            or dst not in ends
            or not known(row.get("payload"))
        ):
            notes.append(text + " 양끝·방향 대조 필요")
            continue
        candidate = {f: row[f] for f in ("from", "payload", "unit", "onFailure") if f in row}
        if (
            isinstance(current, dict)
            and k in current
            and (not isinstance(current[k], list) or candidate not in current[k])
        ):
            notes.append(text + " · architecture.flows와 불일치 · 변환 보류")
        else:
            notes.append(text + f" · 방향 후보 {src} → {dst} · 원문 확인 필요")
    return notes


SCHEMA = 4
READABLE = (3, 4)


def revision_block(state, doc):
    """Record revision: who wrote this revision, from which parent content, what is still open."""
    rev = state.get("revision", {})
    require(isinstance(rev, dict), "revision 객체 필요")
    if not rev:
        return rev
    valid_fields(
        rev,
        "parentRev",
        "parent by at openChanges changedContracts mergeParents",
        "revision",
        ("openChanges", "changedContracts", "mergeParents"),
    )
    for name in ("openChanges", "changedContracts"):
        value = rev.get(name, [])
        require(
            isinstance(value, list)
            and all(isinstance(x, str) and x in doc["items"] for x in value)
            and len(set(value)) == len(value),
            f"revision.{name} 현행 ID 배열 오류",
        )
    parents = rev.get("mergeParents", [])
    require(isinstance(parents, list), "revision.mergeParents 배열 필요")
    for p in parents:
        require(isinstance(p, dict), "revision.mergeParents 항목 오류")
        valid_fields(p, "rev", "parent", "mergeParents")
    require(len(parents) != 1 and len({(p["rev"],p.get("parent")) for p in parents}) == len(parents)
            and all(known(p.get("parent")) for p in parents), "서로 다른 병합 부모와 지문 둘 이상 필요")
    return rev


def criteria_block(state, items):
    """Pinned verification criteria. The basis is fixed here, never inferred from the record revision."""
    rows = state.get("criteria", {})
    require(isinstance(rows, dict), "criteria 객체 필요")
    for k, c in rows.items():
        require(k in items and k.startswith("V-"), f"{k} 판정 기준 대상 오류")
        valid_fields(
            c, "basis by at dependsDigest", "depends artifacts note", k + " 기준", ("depends", "artifacts")
        )
        depends = c.get("depends", items[k].get("refs", []))
        require(
            isinstance(depends, list)
            and len(set(depends)) == len(depends)
            and all(isinstance(r, str) and r in items for r in depends),
            f"{k} 기준 의존 ID 오류",
        )
        # Pinning a criterion to nothing would make every later change invisible.
        require(
            depends or not items[k].get("refs"),
            f"{k} 기준 의존 ID 필요 · 빈 목록은 모든 변경을 가린다",
        )
        scope = c.get("artifacts")
        if scope is not None:
            require(
                scope == "none"
                or strings(scope)
                and all(x.count("/") == 1 and all(map(known, x.split("/"))) for x in scope),
                f"{k} 산출물 범위 오류",
            )
            require(scope != "none" or known(c.get("note")), f"{k} 비해당 사유 필요")
    return rows


def risk_block(state, items, evidence):
    """A failure mode closes only with a linked review, the control it accepted and a reopen condition."""
    rows = state.get("risks", {})
    require(isinstance(rows, dict), "risks 객체 필요")
    for k, r in rows.items():
        require(k in items and k.startswith("H-"), f"{k} 위험 종료 대상 오류")
        valid_fields(r, "acceptedBy scope controlDigest reopenIf", "residual by at", k + " 종료")
        require(r["acceptedBy"] in evidence, f"{k} 종료 근거 없음 {r['acceptedBy']}")
    return rows


def management(raw, doc):
    matches = STATE.findall(raw)
    require(
        len(matches) == len(re.findall(r"^```project-state\b", raw, re.M)) <= 1,
        "project-state 블록 중복 또는 닫는 줄 누락",
    )
    if not matches:
        return {}, ["관리 정보 없음 · 산출물과 검증 원자료를 확인하세요"]
    state = json.loads(matches[0], object_pairs_hook=unique)
    require(isinstance(state, dict) and type(state.get("schema")) is int, "관리 형식 번호 확인")
    if state["schema"] not in READABLE:
        hint = {1: "outputs 배열과 watch 경로의 대응", 2: "flows 양끝과 architecture.flows의 차이"}
        schema = state["schema"]
        return {}, [
            f"형식 {schema} · 관리 판정 미확인 · {hint.get(schema, '지원 형식')} 확인 후 "
            f"사본에서 형식 {SCHEMA}로 변환"
        ] + migration_hints(state, doc)
    schema = state["schema"]
    allowed = "project schema designRev tasks conditions evidence architecture".split()
    if schema >= 4:
        allowed += ["minReader", "revision", "criteria", "risks"]
    fields(state, allowed, "project-state")
    require(
        schema < 4 or type(state.get("minReader", schema)) is int and 1 <= state.get("minReader", schema) <= schema,
        "minReader 정수 확인",
    )
    require(
        state.get("project") == doc["project"] and state.get("designRev") == doc["rev"],
        "project-state 프로젝트·개정 불일치",
    )
    for name in ("tasks", "conditions", "evidence", "architecture"):
        require(isinstance(state.get(name, {}), dict), f"{name} 객체 필요")
    items = doc["items"]
    for k, task in state.get("tasks", {}).items():
        require(k in items and k.startswith("M-"), f"{k} 작업 확인")
        valid_fields(task, "outputs", "owner due", k, ("outputs",))
        outputs = task.get("outputs")
        require(isinstance(outputs, dict) and outputs, f"{k} 출력 정의 필요")
        for name, output in outputs.items():
            require(known(name) and "/" not in name, f"{k} 출력 키 오류")
            fields(output, ["watch"], k + "/" + name)
            if "watch" in output:
                paths = output["watch"]
                require(strings(paths) and all(map(relative, paths)), f"{k}/{name} watch 상대 경로 확인")
    conditions = state.get("conditions", {})
    for k, c in conditions.items():
        require(re.fullmatch(r"[QB]-[A-Za-z0-9][\w-]*", k), f"{k} 조건 ID 오류")
        valid_fields(c, "text release blocks", "owner due resolvedBy", k, ("blocks",))
        blocks = c.get("blocks")
        require(isinstance(blocks, list) and blocks, f"{k} 차단 대상 필요")
        seen = set()
        for b in blocks:
            valid_fields(b, "id phase", "", k)
            key, phase = b["id"], b["phase"]
            require(
                key in items
                and (key, phase) not in seen
                and (
                    phase == "close"
                    or phase == "start"
                    and key.startswith("M-")
                    or phase == "verify"
                    and key.startswith("V-")
                ),
                f"{k} {key} 단계·대상 오류",
            )
            seen.add((key, phase))
        require("resolvedBy" not in c or c["resolvedBy"].startswith("E-"), f"{k} 해제 근거 오류")
    evidence = state.get("evidence", {})
    # Schema 4 keeps every schema 3 meaning and only adds optional provenance fields.
    extra = {
        "artifact": " historical intake",
        "observation": " historical intake",
        "review": " difference priorJudgment reviewedContracts",
    }
    shapes = {
        "artifact": ("task output target identity", ""),
        "scope": ("rev acceptance", "acceptor"),
        "decision": ("rev summary", ""),
        "acceptance": ("scope target outcome", ""),
        "review": ("refs outcome summary", "target env basis"),
        "observation": ("refs target env basis method summary", "run case"),
    }
    if schema >= 4:
        for kind, names in extra.items():
            shapes[kind] = (shapes[kind][0], shapes[kind][1] + names)
    for k, e in evidence.items():
        require(
            re.fullmatch(r"E-[A-Za-z0-9][\w-]*", k)
            and isinstance(e, dict)
            and string(e.get("kind"))
            and e["kind"] in shapes,
            f"{k} 근거 종류 오류",
        )
        kind = e["kind"]
        req, opt = shapes[kind]
        valid_fields(
            e, "kind source at by " + req, "supersedes " + opt, k, ("refs", "supersedes", "historical", "reviewedContracts")
        )
        require("historical" not in e or type(e["historical"]) is bool, f"{k} historical 불리언 필요")
        for field in ("refs", "supersedes"):
            if field in req or field in e:
                require(strings(e.get(field)), f"{k} {field} 참조 배열 오류")
                for ref in e[field]:
                    require(
                        ref in evidence
                        or field == "refs"
                        and (ref in items or ref in conditions or ref in doc.get("retired", [])),
                        f"{k} {field} 없는 대상 {ref}",
                    )
        if kind == "artifact":
            # Past work keeps its own spec. A retired task or a renamed output may not be
            # re-read through today's task table, and it never counts as a current artifact.
            retired = e["task"] in doc.get("retired", []) or (schema == 4 and e.get("historical") is True)
            require(
                retired
                or e["output"] in state.get("tasks", {}).get(e["task"], {}).get("outputs", {}),
                f"{k} 산출물 대상 오류 · 과거 기록은 historical 또는 철회 ID로 보존",
            )
        if kind == "observation":
            require(
                e["method"] in ("simulation", "software", "physical", "inspection", "use")
                and all(r.startswith(("V-", "B-")) for r in e["refs"])
                and ("run" in e) == ("case" in e),
                f"{k} 관측 방식·사례 오류",
            )
        if kind == "review":
            if "reviewedContracts" in e:
                reviewed = e["reviewedContracts"]
                require(strings(reviewed) and all(r in items or r in doc.get("retired", []) for r in reviewed),
                        f"{k} 대조 계약 ID 배열 오류")
            require(
                e["outcome"] in ("confirm", "retest", "reuse", "rejudge", "withdraw")
                and (e["outcome"] != "withdraw" or e.get("supersedes")),
                f"{k} 검토 결론 확인",
            )
        if kind == "scope":
            require(e["acceptance"] in ("unknown", "required", "not_required"), f"{k} 인수 조건 확인")
        if kind == "acceptance":
            require(
                e["outcome"] in ("accepted", "conditional", "rejected")
                and evidence.get(e["scope"], {}).get("kind") == "scope",
                f"{k} 인수 근거 확인",
            )
    notes = []
    if schema >= 4:
        revision_block(state, doc)
        criteria_block(state, items)
        risk_block(state, items, evidence)
    else:
        for name in ("revision", "criteria", "risks"):
            require(name not in state, f"형식 {schema}에 {name} 사용 불가 · 형식 {SCHEMA} 필요")
        drifted = [
            k
            for k, r in doc.get("results", {}).items()
            if r.get("status") in ("pass", "fail")
            and "basis" not in items.get(k, {})
            and r.get("basis") != doc["rev"]
        ]
        if drifted:
            notes.append(
                f"형식 {schema} · 기준 개정이 생략된 V {len(drifted)}건이 현재 개정과 달라 재검토로 읽힌다 · "
                f"당시 기준을 확인한 뒤 형식 {SCHEMA}의 criteria로 고정 · 사본에서 전환 예상표 먼저 확인"
            )
    return state, notes


def parse(raw, doc, partial=False):
    """`partial` keeps the readable areas visible and names the broken one.

    It never turns a broken document into a passing one: the caller marks the read degraded.
    """
    degraded = []

    def stage(label, run, fallback):
        try:
            return run()
        except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
            if not partial:
                raise
            degraded.append(label + " · " + str(exc))
            return fallback

    state, notes = stage("관리 블록", lambda: management(raw, doc), ({}, []))
    groups, links = stage("구성도", lambda: structure(doc["items"], state), ({}, []))
    features = stage("시나리오", lambda: scenarios(raw, doc["items"], links), [])
    def close_links():
        for k, item in doc["items"].items():
            if k.startswith("I-") and not any(e["via"] == k for e in links):
                ends = item.get("refs", [])
                require(
                    len(ends) == 2 and all(x.startswith("D-") and x in doc["items"] for x in ends),
                    f"{k} 두 구성요소 필요",
                )
                links.append(dict(src=ends[0], dst=ends[1], via=k, label=item.get("text", k), unknown=True))

    stage("인터페이스", close_links, None)
    return state, list(notes) + ["읽기 제한 · " + m for m in degraded], groups, links, features

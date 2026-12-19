# SPDX-License-Identifier: MPL-2.0
"""Interpret a record against an independently supplied, trusted snapshot.
No filesystem reads, clock or rendering in these decisions.
"""

from collections import defaultdict
from datetime import datetime
import hashlib
import json
import math
import operator

OPS = {"<=": operator.le, "<": operator.lt, "==": operator.eq, ">=": operator.ge, ">": operator.gt}


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def fingerprint(item, rule):
    data = dict(item, refs=sorted(item.get("refs", [])))
    data.pop("need", None)
    return digest([data, dict(rule, allowedMethods=sorted(rule.get("allowedMethods", [])))])


def scope_digest(doc, state):
    """Scope decisions bind actual definitions, even when a revision label was reused."""
    outputs = {k: sorted(t["outputs"]) for k, t in state.get("tasks", {}).items()}
    items = {k: dict(v, refs=sorted(v.get("refs", []))) for k, v in doc["items"].items()}
    return digest([doc["project"], doc["rev"], items, outputs])


def configuration(doc, state, facts):
    return digest(
        [
            scope_digest(doc, state),
            doc["target"],
            doc["env"],
            facts.get("outputs", {}),
            sorted(facts.get("components", [])),
            facts.get("rules", {}),
        ]
    )


def bindings(doc, state, facts, impact):
    """Compute expected output bindings. Receipts must retain the values from the original run."""
    rows = {k: {} for k in doc["items"] if k.startswith("V-")}
    for task, spec in state.get("tasks", {}).items():
        seeds = {task} | {r for r in doc["items"][task].get("refs", []) if r.startswith(("D-", "I-"))}
        affected = impact(doc, None, seeds)["affected"]
        for name in spec["outputs"]:
            key = task + "/" + name
            for v in affected:
                if v in rows:
                    rows[v][key] = facts.get("outputs", {}).get(key)
    return {
        k: digest([doc["project"], doc["target"], row]) if all(row.values()) else None
        for k, row in rows.items()
    }


def instant(value):
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t if t.tzinfo is not None else None
    except (AttributeError, ValueError):
        return None


def identity(e):
    k = e["kind"]
    if k == "artifact":
        return (k, e["task"], e["output"])
    if k == "acceptance":
        return (k, e["scope"], e["target"])
    if k in ("observation", "review"):
        return (k, tuple(sorted(e["refs"])))
    return (k, e.get("rev"))


def sources(state, facts, now):
    """Check against source copies before applying any replacement links."""
    source = state.get("evidence", {})
    verified, invalid, replaced, conflicts = {}, {}, set(), set()
    owners = defaultdict(set)
    for key, e in source.items():
        stamp = instant(e["at"])
        saved = facts.get("records", {}).get(key, {})
        if not stamp or stamp > now:
            invalid[key] = "근거 시각·시간대 확인"
        elif not saved or saved.get("entry") != e or saved.get("authorized") is not True:
            invalid[key] = "원자료 또는 권한 확인 필요"
        elif any(e[f].lower() in ("미정", "미확인", "tbd", "unknown", "?", "-") for f in ("by", "source")):
            invalid[key] = "수행자·출처 미확인"
        else:
            verified[key] = saved
    for k in list(verified):
        e = source[k]
        for old in e.get("supersedes", []):
            if e.get("outcome") != "withdraw" and identity(e) != identity(source[old]):
                invalid[k] = "정정 대상 불일치"
                conflicts.update((old, k))
            if instant(source[old]["at"]) and instant(e["at"]) < instant(source[old]["at"]):
                conflicts.update((old, k))
            owners[old].add(k)
    for old, keys in owners.items():
        if len(keys) > 1:
            conflicts.update({old} | keys)
        queue = [(old, set())]
        while queue:
            node, seen = queue.pop()
            if node in seen:
                conflicts.update(seen)
                break
            queue.extend((new, seen | {node}) for new in owners.get(node, ()))
    for old, keys in owners.items():
        if keys.isdisjoint(conflicts) and not keys.intersection(invalid):
            replaced.add(old)
    runs = defaultdict(list)
    for key, row in verified.items():
        e = row["entry"]
        if e.get("run") and key not in replaced:
            runs[(e["run"], e["case"])].append(key)
    for keys in runs.values():
        if len({digest([verified[k].get("samples"), verified[k].get("bindings")]) for k in keys}) > 1:
            conflicts.update(keys)
    for k in replaced:
        invalid[k] = "근거 철회 또는 대체"
    for k in conflicts:
        invalid[k] = "정정 충돌"
    return {k: v for k, v in verified.items() if k not in invalid}, invalid, conflicts


def conditions(state, doc, active, invalid):
    rows = []
    for k, c in state.get("conditions", {}).items():
        ref = c.get("resolvedBy", "")
        saved = active.get(ref, {})
        e = saved.get("entry", {})
        if k.startswith("Q-"):
            valid = (
                e.get("kind") in ("scope", "decision")
                and e["rev"] == doc["rev"]
                and (
                    not c.get("owner") or c["owner"] == e.get("by") or saved.get("delegateFor") == c["owner"]
                )
            )
        else:
            valid = (
                e.get("kind") in ("artifact", "review", "observation")
                and (e.get("kind") != "review" or e.get("outcome") == "confirm")
                and e.get("target", saved.get("target")) == doc["target"]
                and (e.get("kind") == "artifact" or k in e.get("refs", []))
            )
        valid = valid and saved.get("releases", {}).get(k) == digest(
            {n: c[n] for n in ("text", "release", "blocks", "owner") if n in c}
        )
        status = (
            "해제 확인"
            if valid
            else "미등록"
            if not ref
            else "철회"
            if invalid.get(ref) == "근거 철회 또는 대체"
            else "확인 대기"
        )
        rows.append(
            dict(
                key=k,
                text=c["text"],
                release=c["release"],
                blocks=c["blocks"],
                owner=c.get("owner", "미등록"),
                due=c.get("due", ""),
                resolution=status,
                resolved=ref if valid else "",
                evidence=ref,
            )
        )
    return rows


def score(rule, sample):
    if "boundary" not in rule:
        return sample.get("status")
    bound = rule["boundary"]
    value = sample.get("value")
    if (
        sample.get("unit") != rule.get("unit")
        or not rule.get("unit")
        or type(value) not in (int, float)
        or type(bound.get("value")) not in (int, float)
        or any(isinstance(n, float) and not math.isfinite(n) for n in (value, bound["value"]))
        or bound.get("op") not in OPS
    ):
        return None
    return "pass" if OPS[bound["op"]](value, bound["value"]) else "fail"


def validate(k, item, want, result, active, facts, invalid, binding):
    ref = result.get("source", "")
    saved = active.get(ref, {})
    entry = saved.get("entry", {})
    review = entry.get("kind") == "review"
    rule = facts.get("rules", {}).get(k, {})
    if not rule or rule.get("basis") != want["basis"] or rule.get("level") != item["level"]:
        return "기준 보존본 미확인"
    if (
        rule.get("verification") != k
        or rule.get("project") != facts["project"]
        or rule.get("case") != item.get("case")
    ):
        return "기준 대상·사례 불일치"
    methods = rule.get("allowedMethods")
    if (
        not isinstance(methods, list)
        or not methods
        or not all(isinstance(s, str) for s in methods)
        or len(set(methods)) != len(methods)
        or not isinstance(rule.get("expected"), str)
        or not rule["expected"].strip()
    ):
        return "판정 방법·기대값 미확인"
    if review:
        refs = [r for r in entry["refs"] if r.startswith("E-")]
        if (
            entry["outcome"] not in ("reuse", "rejudge")
            or k not in entry["refs"]
            or len(refs) != 1
            or any(entry.get(f) != v for f, v in want.items())
            or saved.get("criteria", {}).get(k) != fingerprint(item, rule)
            or saved.get("equivalent") is not True
        ):
            return "검토 대상·동일성 근거 확인 필요"
        saved = active.get(refs[0], {})
    e = saved.get("entry", {})
    if e.get("kind") != "observation" or k not in e["refs"]:
        return invalid.get(ref, "관측 출처·연결 미확인")
    if not review and any(e.get(f) != v for f, v in want.items()):
        return "관측 구성·기준 불일치"
    if (
        not binding
        or (active[ref] if review and entry["outcome"] == "reuse" else saved).get("bindings", {}).get(k)
        != binding
    ):
        return "시험 당시 산출물과 현 구성 불일치 또는 지문 미확인"
    if e["env"] != want["env"] or e["method"] not in rule.get("allowedMethods", []):
        return "허용 방식·시험 환경 불일치"
    sample = saved.get("samples", {}).get(k, {})
    if item.get("case") or e.get("run") or sample.get("run"):
        if (
            not e.get("run")
            or e.get("case") != item.get("case")
            or sample.get("case") != e.get("case")
            or sample.get("run") != e["run"]
            or len(e["run"].split("/")) < 3
            or not all(e["run"].split("/"))
        ):
            return "실행처·회차·시도·사례 불일치"
    if review and entry["outcome"] == "rejudge":
        prior = sample.get("rule", {})
        if (
            "boundary" not in rule
            or not rule.get("measure")
            or any(prior.get(f) != rule.get(f) for f in ("measure", "unit", "conditions", "case"))
            or prior.get("basis") != e["basis"]
            or prior.get("verification") != k
            or prior.get("project") != facts["project"]
            or sample.get("definition") != fingerprint(sample.get("item", item), prior)
            or score(prior, sample) != sample.get("status")
            or sample.get("status") not in ("pass", "fail")
        ):
            return "재판정할 원값·측정 조건 미확인"
    elif sample.get("definition") != fingerprint(item, rule):
        return "판정 기준 변경 · 재검토"
    outcome = score(rule, sample)
    if outcome != result["status"] or (not review and sample.get("status") != outcome):
        return "관측값·단위 또는 판정 불일치"
    if review and entry["outcome"] == "reuse" and sample.get("status") != outcome:
        return "재사용 근거 불일치"
    if want["target"] != facts.get("target") and want["target"] not in facts.get("components", []):
        return "현 구성에 포함된 대상인지 미확인"
    return ""


def paths(doc, old, seeds, impact):
    diff = impact(doc, old, seeds)
    edges = defaultdict(set)
    for graph in ((old or {}).get("items", {}), doc["items"]):
        for key, it in graph.items():
            for r in it.get("refs", []):
                edges[r].add(key)
                if key.startswith("I-"):
                    edges[key].add(r)
    direct = set().union(*(edges[k] for k in diff["changed"]))
    tests = {t for t in diff["affected"] if t.startswith("V-") and t in doc["items"]}
    # Store one deterministic witness per candidate, retaining deleted links from either graph.
    from collections import deque

    witness = {k: [k] for k in diff["changed"]}
    queue = deque(witness)
    parents = defaultdict(set)
    for graph in ((old or {}).get("items", {}), doc["items"]):
        for key, it in graph.items():
            parents[key].update(it.get("refs", []))
    while queue:
        k = queue.popleft()
        for dst in sorted(edges[k]):
            if dst not in witness:
                witness[dst] = witness[k] + [dst]
                queue.append(dst)
    queue = deque(k for k in witness if not k.startswith(("V-", "H-")))
    seen = set(queue)
    while queue:
        k = queue.popleft()
        if k.startswith(("R-", "G-")):
            for v in sorted(edges[k] & tests):
                witness.setdefault(v, witness[k] + [v])
        for parent in sorted(parents[k] - seen):
            seen.add(parent)
            witness.setdefault(parent, witness[k] + [parent])
            queue.append(parent)
    diff["paths"] = {k: witness[k] for k in sorted(tests) if k in witness}
    diff.update(direct=sorted(tests & direct), indirect=sorted(tests - direct))
    return diff


def evaluate(
    core,
    doc,
    raw,
    old=None,
    changed=(),
    junit=(),
    final=False,
    completion=False,
    facts=None,
    now=None,
    live=None,
    strict=False,
):
    reader = core.reader
    facts = facts or {}
    live = live or {}
    errors, matrix = core.inspect(doc)
    diagnostics = []
    try:
        state, notes, groups, links, features = reader.parse(raw, doc)
    except (TypeError, AttributeError, ValueError, KeyError, IndexError) as exc:
        if strict or isinstance(exc, json.JSONDecodeError):
            raise ValueError(str(exc)) from exc
        state, notes, groups, links, features = {}, [], {}, [], []
        errors.append("입력 확인 · " + str(exc))
        diagnostics.append("불완전 · " + str(exc))
    diagnostics += notes
    if notes and state == {} and any(t.startswith("형식 ") for t in notes):
        if strict and not notes[0].startswith(("형식 1 ·", "형식 2 ·")):
            raise ValueError(notes[0])
        errors.append(notes[0])
    if facts:
        core.require(facts.get("project") == doc["project"], "다른 프로젝트 원자료")
        if facts.get("target") != doc["target"]:
            diagnostics.append("실제 대상 변경 · 구성 대조 필요")
            facts = {}
    items = doc["items"]
    active, invalid, conflicts = sources(state, facts, now)
    changed = set(changed) | set(live.get("changed", []))
    for key, row in facts.get("records", {}).items():
        e = row.get("entry", {})
        if (
            e.get("kind") == "artifact"
            and e.get("target") == doc["target"]
            and e.get("task") in items
            and state.get("evidence", {}).get(key) == e
            and key in active
        ):
            observed = facts.get("outputs", {}).get(e["task"] + "/" + e["output"])
            if observed and observed != e["identity"]:
                changed.add(e["task"])
    for m, task in state.get("tasks", {}).items():
        if m in changed:
            changed.update(k for k in items[m]["refs"] if k.startswith(("D-", "I-")))
    diff = paths(doc, old, changed, core.impact)
    if old:
        for k in (set(old.get("retired", [])) | set(diff["removed"])) - set(doc.get("retired", [])):
            errors.append(f"{k} 철회 이력 누락")
    prior = (old or doc).get("results", {}).copy()
    imported, ignored, failures = core.import_results(doc, junit, active)
    if failures:
        errors.append("매핑 밖 실패 · " + ", ".join(failures))
    if conflicts:
        errors.append("정정 충돌 · " + ", ".join(sorted(conflicts)))
    rows = conditions(state, doc, active, invalid)
    for c in rows:
        if c["evidence"] and c["evidence"] not in state.get("evidence", {}):
            errors.append(c["key"] + " 해제 근거 없음")
    blocks = defaultdict(list)
    for c in rows:
        if not c["resolved"]:
            for b in c["blocks"]:
                blocks[b["id"], b["phase"]].append(c["key"])
    verdicts = {}
    expected_bindings = bindings(doc, state, facts, core.impact)
    counts = {"required": defaultdict(list), "optional": defaultdict(list)}
    for k, item in items.items():
        if not k.startswith("V-"):
            continue
        r = doc.get("results", {}).get(k, {})
        want = core.expectation(doc, item)
        recorded = r.get("status", "pending")
        status = core.status(doc, k, r)
        source = r.get("source", "")
        cond = blocks[k, "verify"]
        cause = []
        if status in ("pass", "fail"):
            reason = validate(k, item, want, r, active, facts, invalid, expected_bindings[k])
            if reason:
                cause.append(reason)
                status = "stale"
            if k in diff["affected"] and (prior.get(k, {}).get("source") == source or changed):
                cause.append("변경 영향 확인 필요")
                status = "stale"
        if status == "pass":
            for other, row in active.items():
                e = row["entry"]
                if (
                    other != source
                    and e["kind"] == "observation"
                    and k in e["refs"]
                    and all(e.get(f) == v for f, v in want.items())
                    and row.get("samples", {}).get(k, {}).get("status") == "fail"
                ):
                    status = "conflict"
                    cause.append("미해결 실패 " + other)
        if source in conflicts:
            status = "conflict"
        if status == "stale" and not cause:
            cause.append("기준·대상·출처 확인 필요")
        if (
            status == "blocked"
            and not cond
            and any(b["id"] == k and b["phase"] == "verify" for c in rows for b in c["blocks"])
        ):
            status = "pending"
        if cond and status == "pending":
            status = "blocked"
        if status in ("blocked", "skipped") and not cond:
            cause.append("사유 미등록")
        if status == "conflict":
            errors.append(f"{k} 상충 근거 검토 필요")
        need = item.get("need", "required")
        display = status
        if status not in ("stale", "fail", "conflict") and cond:
            display = "blocked"
        if status == "pass" and live.get("unknown") and not cond:
            display = "unknown"
        effective = display == "pass"
        if (final or completion) and need != "optional" and not effective:
            errors.append(f"{k} 필수 검증 {display}")
        e = state.get("evidence", {}).get(source, {})
        verdicts[k] = dict(
            want,
            status=status,
            need=need,
            recorded=recorded,
            effective=effective,
            display=display,
            source=source if source in state.get("evidence", {}) else "",
            blocks=cond,
            reasons=cause,
            observed={
                f: e[f] for f in ("method", "summary", "by", "at", "target", "env", "basis", "case") if f in e
            },
        )
        counts["optional" if need == "optional" else "required"][display].append(k)
    diff["disposition"] = {}
    for k in diff["paths"]:
        verdict = verdicts[k]
        outcome = active.get(verdict["source"], {}).get("entry", {}).get("outcome")
        diff["disposition"][k] = (
            "확인 대기"
            if verdict["blocks"] or verdict["display"] in ("unknown", "conflict", "blocked")
            else "재판정"
            if outcome == "rejudge" and verdict["status"] in ("fail", "pass")
            else "재사용"
            if outcome == "reuse" and verdict["effective"]
            else "새 관측"
            if verdict["effective"]
            else "재시험"
        )
    if not old and changed:
        diagnostics.append("직전 기준본 없음 · 삭제된 연결 미확인")
    risks = [k for k, it in items.items() if k.startswith("H-") and it.get("open", True)]
    if final or completion:
        errors.extend(k + " 잔여 위험 검토 미결" for k in risks)
    report = dict(
        project=doc["project"],
        rev=doc["rev"],
        mode="completion" if completion else "final" if final else "plan",
        matrix=matrix,
        verdicts=verdicts,
        counts=counts,
        impact=diff,
        imported=imported,
        unmapped=ignored,
        unmapped_failures=failures,
        conditions=rows,
        diagnostics=diagnostics,
        groups=groups,
        links=links,
        features=features,
        risks=risks,
        context=dict(
            project=doc["project"],
            rev=doc["rev"],
            checkedAt=now.isoformat(),
            target=doc["target"],
            previous=bool(old),
            verified=bool(facts),
            example=facts.get("example") is True or "<!-- vmodel:example -->" in raw,
            live=live,
        ),
    )
    manage(report, doc, state, active, facts, blocks, errors, completion)
    report["errors"] = sorted(set(errors))
    return report


def manage(report, doc, state, active, facts, blocks, errors, completion):
    items, vs = doc["items"], report["verdicts"]
    live = report["context"]["live"]
    tasks = [k for k in items if k.startswith("M-")]
    pending = set(tasks)
    work = {}
    prereqs = {m: [k for k in items[m].get("refs", []) if k.startswith("M-")] for m in tasks}
    candidates = []
    risk_targets = {r: set(items[r].get("refs", [])) for r in report["risks"]}
    while pending:
        ready = [m for m in tasks if m in pending and not pending.intersection(prereqs[m])]
        cyclic = not ready
        if cyclic:
            ready = sorted(pending)
        for m in ready:
            pending.remove(m)
            task = state.get("tasks", {}).get(m, {})
            outputs = {}
            tests = [v for v in vs if m in items[v].get("refs", []) and vs[v]["need"] != "optional"]
            deps = [d for d in prereqs[m] if work.get(d, {}).get("status") != "종료"]
            unmet = [t for t in tests if not vs[t]["effective"]]
            for key in task.get("outputs", {}):
                expected = facts.get("outputs", {}).get(m + "/" + key)
                ids = {
                    a["entry"]["identity"]
                    for a in active.values()
                    if a["entry"]["kind"] == "artifact"
                    and a["entry"]["task"] == m
                    and a["entry"]["output"] == key
                    and a["entry"]["target"] == doc["target"]
                }
                outputs[key] = (
                    "확인"
                    if (
                        expected
                        and ids == {expected}
                        and m not in live.get("changed", [])
                        and not live.get("unknown")
                    )
                    else "미확인"
                )
            confirmed = bool(outputs) and all(x == "확인" for x in outputs.values())
            targets = set(items[m].get("refs", [])) | {m} | set(tests)
            holds = [k for t in sorted(targets) for k in blocks[t, "close"]]
            hazards = [r for r, refs in risk_targets.items() if refs.intersection(targets)]
            reasons = deps + holds + unmet + hazards
            if not confirmed:
                reasons.append("산출물 미확인" if outputs else "출력 정의 필요")
            if not tests:
                reasons.append("필수 검증 필요")
            if cyclic:
                reasons.append("선행 순환")
            occupied = m in live.get("busyIds", tasks if live.get("busy") else []) or m in facts.get(
                "busy", []
            )
            if occupied:
                reasons.append("실행·예약 대조 필요")
            if cyclic or deps or blocks[m, "start"] or holds or occupied:
                status = "차단"
                reasons += blocks[m, "start"]
            elif not reasons:
                status = "종료"
            elif not confirmed and not any(vs[t]["effective"] for t in tests) and not hazards and outputs:
                status = "착수 가능"
            elif confirmed and unmet:
                status = "검증 필요"
            else:
                status = "확인 필요"
            work[m] = dict(
                status=status,
                outputs=outputs,
                requires=prereqs[m],
                tests=tests,
                reasons=reasons,
                owner=task.get("owner", "미등록"),
                due=task.get("due", ""),
            )
            if status in ("착수 가능", "검증 필요"):
                todo = [
                    k
                    for k in unmet
                    if vs[k]["display"] not in ("conflict", "blocked") and not vs[k]["blocks"]
                ]
                if status == "착수 가능" or todo:
                    candidates.append(
                        dict(id=m, action="구현" if status == "착수 가능" else "검증", tests=todo)
                    )
    priority = facts.get("priority", [])
    high_impact = {k for k, item in items.items() if item.get("deep")}
    high_impact.update(r for k, item in items.items() if k.startswith("H-") for r in item.get("refs", []))

    incomplete = {k for k in tasks if work[k]["status"] != "종료"}

    def order(job):
        m = job["id"]
        return (
            priority.index(m) if m in priority else len(priority),
            -sum(
                m in deps
                and set(deps).difference({m}).isdisjoint(incomplete)
                and not blocks[child, "start"]
                and "선행 순환" not in work[child]["reasons"]
                for child, deps in prereqs.items()
            ),
            -int(bool(high_impact.intersection(items[m].get("refs", [])))),
            -sum(vs[t]["display"] == "fail" for t in job["tests"]),
            tasks.index(m),
        )

    candidates.sort(key=order)
    for candidate in candidates:
        user_rank, unlocks, risk, failed, _ = order(candidate)
        candidate["reason"] = (
            "사용자 우선순위 " + str(user_rank + 1)
            if user_rank < len(priority)
            else f"후속 작업 {-unlocks}건"
            if unlocks
            else "실패 영향이 큰 작업"
            if risk
            else f"실패 확인 {-failed}건"
            if failed
            else "계획 순서"
        )
    scopes = [
        k
        for k, a in active.items()
        if a["entry"]["kind"] == "scope"
        and a["entry"]["rev"] == doc["rev"]
        and a.get("scopeDigest") == scope_digest(doc, state)
    ]
    scope = scopes[0] if len(scopes) == 1 else ""
    policy = active.get(scope, {}).get("entry", {})
    acceptance = "범위 미확인"
    if scope and (report["impact"]["affected"] or live.get("changed")):
        acceptance = "변경 후 인수 재확인"
    elif scope:
        acceptance = "인수 대기"
        if policy["acceptance"] == "not_required":
            acceptance = "면제 확인"
        elif policy["acceptance"] == "required" and policy.get("acceptor"):
            current = configuration(doc, state, facts)
            replies = [
                a["entry"]["outcome"] if a.get("configuration") == current else "outdated"
                for a in active.values()
                if a["entry"]["kind"] == "acceptance"
                and a["entry"]["scope"] == scope
                and a["entry"]["target"] == doc["target"]
                and a["entry"]["by"] == policy["acceptor"]
            ]
            if replies:
                acceptance = (
                    "수락"
                    if set(replies) == {"accepted"}
                    else "변경 후 인수 재확인"
                    if set(replies) == {"outdated"}
                    else "거절·조건부 또는 상충"
                )
    if acceptance in ("수락", "면제 확인") and any(
        not c["resolved"] and any(b["phase"] == "close" and b["id"].startswith("G-") for b in c["blocks"])
        for c in report["conditions"]
    ):
        acceptance = "인수 조건 재확인"
    reasons = [k for k in work if work[k]["status"] != "종료"] + report["risks"]
    reasons.extend(
        k
        for k, v in vs.items()
        if not v["effective"] and (v["need"] != "optional" or v["display"] in ("fail", "conflict"))
    )
    reasons.extend(c["key"] for c in report["conditions"] if not c["resolved"])
    if not any(v["need"] != "optional" for v in vs.values()):
        reasons.append("필수 검증 없음")
    if acceptance not in ("수락", "면제 확인"):
        reasons.append(acceptance)
    if (
        not facts.get("reviewed") is True
        or facts.get("busy")
        or any(live.get(f) for f in ("busy", "pending", "unknown", "changed", "dirty"))
    ):
        reasons.append("변경·실행·미반영 대조 필요")
    if errors:
        reasons.append("입력·검증 오류")
    report.update(
        work=work,
        next=candidates,
        acceptance=acceptance,
        completion=dict(complete=not reasons, reasons=list(dict.fromkeys(reasons))),
    )
    if completion:
        errors.extend("종료 보류 · " + r for r in report["completion"]["reasons"])

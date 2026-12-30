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
    scope = [doc["project"], doc["rev"], items, outputs]
    if "assurance" in doc:
        scope.append(doc["assurance"])
    if state.get("schema") == 4:
        pins = {k: dict(c, depends=sorted(c.get("depends", []))) for k,c in state.get("criteria", {}).items()}
        for pin in pins.values():
            if isinstance(pin.get("artifacts"), list):
                pin["artifacts"] = sorted(pin["artifacts"])
        scope.extend([contracts(state), pins, state.get("risks", {}), state.get("conditions", {})])
    return digest(scope)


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


def binding_rows(doc, state, facts, impact, criteria=None):
    """Candidate search stays wide. Only a verified narrower artifact spec may reduce it.

    Returns each verification's expected output row and how that row was decided, so an
    unknown row is never read as a verification that deliberately has no artifact.
    """
    criteria = state.get("criteria", {}) if criteria is None else criteria
    rows = {k: {} for k in doc["items"] if k.startswith("V-")}
    for task, spec in state.get("tasks", {}).items():
        # A reference left dangling by a broken or half-edited record narrows this search;
        # it must not stop the whole read. `inspect` reports the dangling link separately.
        seeds = {task} | {
            r
            for r in doc["items"][task].get("refs", [])
            if r.startswith(("D-", "I-")) and r in doc["items"]
        }
        affected = impact(doc, None, seeds)["affected"]
        for name in spec["outputs"]:
            key = task + "/" + name
            for v in affected:
                if v in rows:
                    rows[v][key] = facts.get("outputs", {}).get(key)
    out, kinds, notes = {}, {}, []
    for k, row in rows.items():
        scope = criteria.get(k, {}).get("artifacts")
        kind = "확인" if row else "미상"
        if scope == "none":
            row = {}
            kind = "비해당"
        elif isinstance(scope, list):
            outside = sorted(set(scope) - set(row))
            if outside:
                notes.append(k + " 산출물 범위가 추적된 출력 밖 · 넓은 범위 유지 " + ", ".join(outside))
            else:
                row = {key: row[key] for key in sorted(scope)}
                kind = "명세"
        out[k] = row
        kinds[k] = kind
    return out, kinds, notes


def bindings(doc, state, facts, impact, criteria=None):
    """Compute an observation-time receipt. Schema 3 keeps its exact original formula."""
    criteria = state.get("criteria", {}) if criteria is None else criteria
    rows, kinds, _ = binding_rows(doc, state, facts, impact, criteria)
    expected = criteria_digests(doc, criteria, contracts(state)) if state.get("schema") == 4 else {}
    return binding_digests(doc, criteria, rows, kinds, expected)


def binding_digests(doc, criteria, rows, kinds, contracts_at_test):
    result = {}
    for k, row in rows.items():
        item, spec, kind = doc["items"][k], criteria.get(k, {}), kinds[k]
        data = [doc["project"], doc["target"], row]
        if k in contracts_at_test:
            if kind == "미상" or (kind == "비해당" and not spec.get("note")):
                result[k] = None
                continue
            if kind in ("명세", "비해당") and item["level"] in ("unit", "integration"):
                data[1] = item.get("target", doc["target"])
            # Bind the actual contract, not the editable copy of the digest in criteria.
            data.extend([4, k, kind, contracts_at_test[k], spec.get("note") if kind == "비해당" else None])
        result[k] = digest(data) if all(row.values()) else None
    return result


def contracts(state):
    flows = (state or {}).get("architecture", {}).get("flows", {})
    return {
        k: sorted(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in signals)
        for k, signals in flows.items() if isinstance(signals, list)
    } if isinstance(flows, dict) else {}


def contract_digest(doc, key, rows):
    """One identifier for everything a judgement may depend on in another item.

    `need` and `open` stay out: changing whether a test is required, or closing a risk
    review, reopens scope and completion without invalidating a past observation.
    """
    item = doc["items"].get(key)
    if item is None:
        return None
    base = {k: v for k, v in item.items() if k not in ("refs", "open", "need")}
    return digest([base, sorted(item.get("refs", [])), rows.get(key)])


def ancestors(doc, key, extra=(), *, peers=False):
    """Never let an editable list omit a required upstream contract."""
    items = doc["items"]
    # Follow the same bidirectional interface edges as impact(). A peer's contract
    # can change without the interface text itself changing. Never traverse from
    # a component down into unrelated implementation tasks or their output files.
    incident = defaultdict(set)
    for interface, item in items.items():
        if interface.startswith("I-"):
            for end in item.get("refs", []):
                incident[end].add(interface)
    seen = set(extra)
    queue = [key, *seen]
    while queue:
        current = queue.pop()
        refs = set(items.get(current, {}).get("refs", []))
        if peers:
            refs.update(incident.get(current, ()))
        for ref in refs:
            if ref in items and ref not in seen and ref != key:
                seen.add(ref)
                queue.append(ref)
    if not peers:
        # An impact across the interface is not proof a scenario tested its other end.
        seen.update(i for d in list(seen) for i in incident.get(d, ()))
    return seen


def dependencies(doc, key, criterion, *, peers=True):
    item = doc["items"][key]
    depends = ancestors(doc, key, criterion.get("depends", ()), peers=peers)
    if item["level"] in ("use", "system"):
        parents = set(item.get("refs", []))
        for level in ("R-", "D-", "I-"):
            parents.update(d for d, it in doc["items"].items()
                           if d.startswith(level) and parents.intersection(it.get("refs", ())))
        depends.update(parents)
    return depends


def criteria_digests(doc, criteria, rows):
    return {
        k: digest({d: contract_digest(doc, d, rows) for d in dependencies(doc, k, criteria.get(k, {}))})
        for k in doc["items"] if k.startswith("V-")
    }


def check_scenarios(doc, features, criteria):
    """Keep unrelated results out of a scenario even if the given V exists."""
    notes = []
    for feature in features:
        for case in feature["cases"]:
            for step in case["steps"]:
                subjects = {s for s in (step["src"], step["dst"], step["via"]) if s and not s.startswith("@")}
                for key in step["tests"][:]:
                    if not dependencies(doc, key, criteria.get(key, {}), peers=False).intersection(subjects):
                        notes.append(f'{step["line"]}행 {key} 시나리오 검증 연결 미확인')
                        step["tests"].remove(key)
    return notes


def instant(value):
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t if t.tzinfo is not None else None
    except (AttributeError, ValueError):
        return None


def identity(e, schema=4):
    """What fact a correction corrects.

    The same verification measured in another environment, on another target or against
    another basis is a different fact, so a mislinked correction cannot silently replace it.
    A retry of the same case is still the same fact, so `run` stays out.
    """
    k = e["kind"]
    if k == "artifact":
        return (k, e["task"], e["output"]) + ((e.get("target"),) if schema == 4 else ())
    if k == "acceptance":
        return (k, e["scope"], e["target"])
    if k in ("observation", "review"):
        base = (k, tuple(sorted(e["refs"])))
        return base if schema == 3 else base + tuple(
            e.get(f, "") for f in ("target", "env", "basis", "case")
        )
    return (k, e.get("rev"))


def intake_digest(row):
    """The whole content accepted from a trusted source, fixed at first collection.

    A ledger that later swaps the report, the samples or the then-fingerprints behind the
    same evidence ID changes this value, and the swap surfaces as a conflict.
    """
    entry = {k: v for k, v in (row.get("entry") or {}).items() if k != "intake"}
    return digest(dict({k: v for k, v in row.items() if k not in ("authorized", "collect")}, entry=entry))


def sources(state, facts, now, superseded=None):
    """Check against source copies before applying any replacement links."""
    source = state.get("evidence", {})
    schema = state.get("schema", 3)
    verified, invalid, replaced, conflicts = {}, {}, set(), set()
    owners = defaultdict(set)
    for key, e in source.items():
        stamp = instant(e["at"])
        saved = facts.get("records", {}).get(key, {})
        # Authorization is re-read on every pass: a withdrawn permission stops counting at once.
        held = {k: v for k, v in (saved.get("entry") or {}).items() if k != "intake"}
        want = {k: v for k, v in e.items() if k != "intake"}
        if not stamp or stamp > now:
            invalid[key] = "근거 시각·시간대 확인"
        elif not saved or held != want or saved.get("authorized") is not True:
            invalid[key] = "원자료 또는 권한 확인 필요"
        elif e.get("intake") and e["intake"] != intake_digest(saved):
            invalid[key] = "최초 수집본과 다른 원자료 · 격리"
        elif any(e[f].lower() in ("미정", "미확인", "tbd", "unknown", "?", "-") for f in ("by", "source")):
            invalid[key] = "수행자·출처 미확인"
        else:
            verified[key] = saved
    for k in list(verified):
        e = source[k]
        for old in e.get("supersedes", []):
            if e.get("outcome") != "withdraw" and identity(e, schema) != identity(source[old], schema):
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
            for v in (e["refs"] if schema == 4 else [None]):
                runs[(e["run"], e["case"], v)].append(key)
    for (_, _, v), keys in runs.items():
        if len({run_digest(verified[k], v) for k in keys}) > 1:
            conflicts.update(keys)
    if superseded is not None:
        superseded.update({k: verified[k] for k in replaced - conflicts if k in verified and k not in invalid})
    for k in replaced:
        invalid[k] = "근거 철회 또는 대체"
    for k in conflicts:
        invalid[k] = "정정 충돌"
    return {k: v for k, v in verified.items() if k not in invalid}, invalid, conflicts


def run_digest(row, v):
    if v is None:
        return digest([row.get("samples"), row.get("bindings")])
    entry = {k: val for k, val in row["entry"].items() if k not in ("source", "intake", "refs")}
    return digest([entry, row.get("samples", {}).get(v), row.get("bindings", {}).get(v), row.get("report")])


def conditions(state, doc, active, invalid, facts=None):
    facts = facts or {}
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
            # An artifact releases a block only while that artifact is still the current one.
            # A later build under the same output name does not inherit the release.
            if valid and e.get("kind") == "artifact":
                current = facts.get("outputs", {}).get(e["task"] + "/" + e["output"])
                valid = (bool(current) and current == e["identity"] and not e.get("historical")
                         and e["task"] in doc["items"]
                         and e["output"] in state.get("tasks", {}).get(e["task"], {}).get("outputs", {}))
            if e.get("historical"):
                valid = False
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


def validate(k, item, want, result, active, facts, invalid, binding, strict_review=False):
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
        # A reviewer's tick is not a difference analysis. Name what differed between the
        # original run's artifacts and today's, and which contracts were compared.
        if strict_review and not (
            isinstance(entry.get("difference"), str)
            and entry["difference"].strip()
            and entry.get("reviewedContracts")
        ):
            return "원관측과 현 구성의 차이·대조 계약 명세 필요"
        saved = active.get(refs[0], {})
    e = saved.get("entry", {})
    if e.get("kind") != "observation" or k not in e["refs"] or (not review and e.get("historical")):
        return invalid.get(ref, "관측 출처·연결 미확인")
    if review and strict_review:
        if not set(item.get("refs", ())) <= set(entry["reviewedContracts"]):
            return "필수 대조 계약 누락"
        if not saved.get("bindings", {}).get(k) or active[ref].get("bindings", {}).get(k) != binding:
            return "원관측·검토의 산출물 지문 확인 필요"
        if active[ref].get("originalBindings", {}).get(k) != saved["bindings"][k]:
            return "검토 당시 원관측 지문 불일치"
    if review and entry["outcome"] == "rejudge" and e["target"] != want["target"]:
        return "원관측 대상 변경 · 수치 재판정 불가"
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
            or prior.get("level") != item["level"]
            or e["method"] not in prior.get("allowedMethods", ())
            or prior.get("basis") != e["basis"]
            or prior.get("verification") != k
            or prior.get("project") != facts["project"]
            or sample.get("definition") != fingerprint(sample.get("item", item), prior)
            or score(prior, sample) != sample.get("status")
            or sample.get("status") not in ("pass", "fail")
        ):
            return "재판정할 원값·측정 조건 미확인"
    elif sample.get("definition") != fingerprint(item, rule):
        # A legacy V may have inherited its basis. Require the actual definition,
        # including the absence of a basis, before comparing its effective value.
        old_item = sample.get("item")
        prior_rule = sample.get("rule")
        if not (review and strict_review and entry["outcome"] == "reuse"
                and isinstance(old_item, dict) and isinstance(prior_rule, dict)
                and prior_rule == rule and e["basis"] == want["basis"]
                and old_item.get("basis", e["basis"]) == e["basis"]
                and item.get("basis", want["basis"]) == want["basis"]
                and fingerprint(old_item, prior_rule) == sample.get("definition")
                and fingerprint(dict(old_item, basis=e["basis"]), prior_rule) ==
                    fingerprint(dict(item, basis=want["basis"]), rule)):
            return "판정 기준 변경 · 재검토"
    outcome = score(rule, sample)
    if outcome != result["status"] or (not review and sample.get("status") != outcome):
        return "관측값·단위 또는 판정 불일치"
    if review and entry["outcome"] == "reuse" and sample.get("status") != outcome:
        return "재사용 근거 불일치"
    if want["target"] != facts.get("target") and want["target"] not in facts.get("components", []):
        return "현 구성에 포함된 대상인지 미확인"
    return ""


GROUPS = ("유지 가능", "근거 추가 필요", "수치 재판정 가능", "재시험 필요", "자료 확보 필요", "충돌·철회", "미실행")


WITHDRAWN = ("근거 철회 또는 대체", "정정 충돌", "최초 수집본과 다른 원자료 · 격리")


def forecast(doc, verdicts, criteria, expected, active, mismatch=False, invalid=None):
    """A read-only transition forecast. It writes nothing and authorizes nothing.

    Each verification lands in exactly one group, so a revision bump can be separated from a
    real change before anyone decides to re-run a test.
    """
    out = {}
    invalid = invalid or {}
    results = doc.get("results", {})
    for k, v in verdicts.items():
        r = results.get(k, {})
        item = doc["items"][k]
        # Evidence that was withdrawn or contradicted is not the same as evidence nobody
        # can read yet. A record without a management block falls into the second case.
        withdrawn = v["status"] == "conflict" or invalid.get(r.get("source", "")) in WITHDRAWN
        if withdrawn:
            out[k] = dict(group="충돌·철회", why=invalid.get(r.get("source", "")) or "상충 근거 검토 필요")
        elif v["recorded"] in ("blocked", "pending", "skipped"):
            # Never judged, so there is nothing to carry over and nothing to redo. A blocked
            # test shows its reason, owner and release condition instead.
            out[k] = dict(
                group="미실행",
                why="당시 관측 없음"
                + (" · 차단 " + ", ".join(v["blocks"]) if v["blocks"] else "")
                + (" · " + v["recorded"] if v["recorded"] != "pending" else ""),
            )
        elif mismatch:
            out[k] = dict(group="재시험 필요", why="실제 대상이 원자료와 다름 · 구성 대조 필요")
        elif v["blocks"]:
            out[k] = dict(group="근거 추가 필요", why="차단 해제 확인 · " + ", ".join(v["blocks"]))
        elif v["recoverable"]:
            out[k] = dict(
                group="유지 가능",
                why="같은 원관측이 다시 읽힘 · 가용성 제한만 해제 · 원판정 " + v["recoverable"],
            )
        elif v["effective"] or v["display"] == "fail":
            out[k] = dict(group="유지 가능", why="기준·대상·환경·원관측 일치 · 판정 " + v["display"])
        elif v["availability"] or v["display"] == "unknown" or not v["source"] or v["artifacts"] == "미상":
            out[k] = dict(group="자료 확보 필요", why="원자료 또는 실측 범위를 확인할 수 없음")
        elif (
            not criteria.get(k)
            and r.get("target") == v["target"]
            and r.get("env") == v["env"]
            and r.get("basis")
            and r.get("basis") != v["basis"]
        ):
            out[k] = dict(
                group="근거 추가 필요",
                why="기준 개정만 다름 · 당시 기준 " + r["basis"] + " 확인 후 criteria로 고정",
                criterion=dict(
                    basis=r["basis"], depends=sorted(item.get("refs", [])), dependsDigest=expected.get(k)
                ),
            )
        else:
            sample = (active.get(r.get("source", ""), {}).get("samples", {}) or {}).get(k, {})
            rule = sample.get("rule", {})
            numeric = (
                sample.get("status") in ("pass", "fail")
                and isinstance(rule, dict)
                and "boundary" in rule
                and rule.get("measure") and rule.get("unit")
                and sample.get("status") in ("pass", "fail")
                and score(rule, sample) == sample["status"]
                and not v["bindingMismatch"] and not v["changeDriven"]
            )
            out[k] = dict(
                group="수치 재판정 가능" if numeric else "재시험 필요",
                why="원값·단위·측정 조건 보존" if numeric else " / ".join(v["reasons"]) or "적용 근거 부족",
            )
    return out


def control_digest(item, scope):
    """What a risk acceptance actually accepted: the failure, its controls and the scope."""
    return digest(
        [{f: item.get(f) for f in ("text", "cause", "effect", "control", "residual")},
         sorted(item.get("refs", [])), scope]
    )


def risk_closure(key, item, state, active):
    """A failure mode closes only against a reviewer, the controls they saw and a reopen rule."""
    record = state.get("risks", {}).get(key)
    if not record:
        return {}, "검토 근거·수락 범위·재개 조건 미등록"
    row = active.get(record["acceptedBy"], {})
    entry = row.get("entry", {})
    if entry.get("kind") != "review" or entry.get("outcome") != "confirm" or key not in entry.get("refs", []):
        return record, "확인된 검토 근거 아님 " + record["acceptedBy"]
    if (record["controlDigest"] != control_digest(item, record["scope"])
            or row.get("risks", {}).get(key) != {
                "controlDigest": record["controlDigest"], "scope": record["scope"],
                "reopenIf": record["reopenIf"], "complete": True,
            } or record.get("residual", item.get("residual")) != item.get("residual")):

        return record, "통제·잔여 범위 변경 · 수락 재확인 필요"
    return dict(record, by=entry.get("by", record.get("by", "")), at=entry.get("at", record.get("at", ""))), ""


def paths(doc, old, seeds, impact, contract=None, previous=None):
    diff = impact(doc, old, seeds, contract, previous)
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


def first_legacy_case(key, source, entry, doc, old, previous):
    """Distinguish a newly mapped schema 3 case from a renamed observation.

    Called only after the current run, sample, definition and binding have passed
    validation. Missing or partial previous records cannot establish a first run.
    """
    if (
        not previous
        or key in old.get("results", {})
        or old["items"].get(key, {}).get("case")
        or entry.get("kind") != "observation"
        or not entry.get("run")
        or not entry.get("case")
        or entry.get("supersedes")
    ):
        return False
    if any(
        not isinstance(row, dict) or row.get("id") == key
        for d in (old, doc) for row in d.get("history", [])
    ):
        return False
    ledger = previous.get("evidence", {})
    return source not in ledger and not any(
        e["kind"] == "observation"
        and (key in e["refs"] or (e.get("run"), e.get("case")) == (entry["run"], entry["case"]))
        for e in ledger.values()
    )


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
    old_raw=None,
):
    reader = core.reader
    facts = facts or {}
    live = live or {}
    errors, matrix, depth_candidates = core.inspect(doc)
    core.require(not old or "assurance" not in old or "assurance" in doc, "이전 행동 검증 계획 누락")
    diagnostics = []
    degraded = bool(errors)
    try:
        state, notes, groups, links, features = reader.parse(raw, doc, partial=not strict)
    except (TypeError, AttributeError, ValueError, KeyError, IndexError) as exc:
        if strict or isinstance(exc, json.JSONDecodeError):
            raise ValueError(str(exc)) from exc
        state, notes, groups, links, features = {}, [], {}, [], []
        errors.append("입력 확인 · " + str(exc))
        diagnostics.append("불완전 · " + str(exc))
        degraded = True
    # A readable area stays visible with its source, and the broken one is named. Nothing
    # that could not be read is allowed to count as effective.
    for note in notes:
        if note.startswith("읽기 제한 · "):
            errors.append("입력 확인 · " + note[len("읽기 제한 · ") :])
            degraded = True
    diagnostics += notes
    if notes and state == {} and any(t.startswith("형식 ") for t in notes):
        if strict and not notes[0].startswith(("형식 1 ·", "형식 2 ·")):
            raise ValueError(notes[0])
        errors.append(notes[0])
        degraded = True
    mismatch = False
    if facts:
        core.require(facts.get("project") == doc["project"], "다른 프로젝트 원자료")
        if facts.get("target") != doc["target"]:
            diagnostics.append("실제 대상 변경 · 구성 대조 필요")
            facts = {}
            mismatch = True
    items = doc["items"]
    criteria = state.get("criteria", {})
    rows = core.contracts(state)
    # Without the previous record's own text its interface contracts are unknown; assume they
    # were the current ones rather than reporting every interface as changed.
    before_rows = rows
    legacy_previous = None
    if old is not None and old_raw:
        try:
            previous, previous_notes, *_ = reader.parse(old_raw, old, partial=True)
            before_rows = core.contracts(previous)
            if (state.get("schema") == previous.get("schema") == 3
                    and not any(note.startswith("읽기 제한 · ") for note in previous_notes)):
                legacy_previous = previous
        except (TypeError, AttributeError, ValueError, KeyError, IndexError) as exc:
            diagnostics.append("기준본 관리 블록 미확인 · " + str(exc))
    elif old is not None:
        diagnostics.append("기준본 원문 없음 · 인터페이스 계약 변경 미확인")
    expected_criteria = criteria_digests(doc, criteria, rows)
    modern = state.get("schema") == 4
    if modern:
        mismapped = check_scenarios(doc, features, criteria)
        if mismapped:
            degraded = True
            diagnostics.extend(mismapped)
            errors.extend(mismapped)
    revision = state.get("revision", {})
    open_changes = set(revision.get("openChanges", ()))
    if old and revision.get("mergeParents"):
        parent = {"rev":old["rev"], "parent": hashlib.sha256((old_raw or "").encode()).hexdigest()}
        if not old_raw or parent not in revision["mergeParents"]:
            errors.append("병합 부모 개정·내용 지문 불일치")
            degraded = True
    if old and revision and not revision.get("mergeParents"):
        if revision["parentRev"] != old["rev"] or (revision.get("parent") and (
            not old_raw or revision["parent"] != hashlib.sha256(old_raw.encode()).hexdigest()
        )):
            errors.append("기준본 부모 개정·내용 지문 불일치")
            degraded = True
    drift = {
        k: sorted(dependencies(doc, k, c))
        for k, c in criteria.items()
        if c.get("dependsDigest") != expected_criteria.get(k)
    }
    superseded = {}
    active, invalid, conflicts = sources(state, facts, now, superseded)
    explicit = set(changed)
    changed_outputs = set()
    changed = explicit | set(live.get("changed", [])) | open_changes | set(revision.get("changedContracts", ()))
    pending_tests = set(core.impact(doc, None, open_changes)["affected"]) if open_changes else set()
    if open_changes:
        pending_tests.update(k for k in expected_criteria
                             if dependencies(doc, k, criteria.get(k, {})).intersection(open_changes))
        if final or completion:
            errors.append("미해결 변경 · " + ", ".join(sorted(open_changes)))
    local_changes = set(live.get("changed", []))
    for key, row in facts.get("records", {}).items():
        e = row.get("entry", {})
        if (
            e.get("kind") == "artifact"
            and e.get("target") == doc["target"]
            and e.get("task") in items
            and not e.get("historical")
            and key in active
        ):
            observed = facts.get("outputs", {}).get(e["task"] + "/" + e["output"])
            if observed and observed != e["identity"]:
                changed.add(e["task"])
                changed_outputs.add(e["task"] + "/" + e["output"])
    for m, task in state.get("tasks", {}).items():
        if m in changed:
            changed.update(k for k in items[m]["refs"] if k.startswith(("D-", "I-")))
    diff = paths(doc, old, changed, core.impact, rows, before_rows)
    if old:
        for k in (set(old.get("retired", [])) | set(diff["removed"])) - set(doc.get("retired", [])):
            errors.append(f"{k} 철회 이력 누락")
            degraded = True
    design_changes = {key for key in diff["changed"] if not key.startswith("V-")}
    prior = (old or doc).get("results", {}).copy()
    replayed = set()
    imported, ignored, failures = core.import_results(
        doc, junit, active, criteria, superseded=superseded if modern else {}, replayed=replayed
    )
    if replayed:
        diagnostics.append("정정·철회된 원본 재전달 · 판정 유지 · " + ", ".join(sorted(replayed)))
    if failures:
        errors.append("매핑 밖 실패 · " + ", ".join(failures))
    if conflicts:
        errors.append("정정 충돌 · " + ", ".join(sorted(conflicts)))
    rows = conditions(state, doc, active, invalid, facts)
    for c in rows:
        if c["evidence"] and c["evidence"] not in state.get("evidence", {}):
            errors.append(c["key"] + " 해제 근거 없음")
    blocks = defaultdict(list)
    for c in rows:
        if not c["resolved"]:
            for b in c["blocks"]:
                blocks[b["id"], b["phase"]].append(c["key"])
    assurance = core.assurance.policy(core, doc, facts)
    for task, reason in core.assurance.stops(assurance):
        blocks[task, "start"].append(reason)
    verdicts = {}
    artifact_rows, artifact_kind, artifact_notes = binding_rows(doc, state, facts, core.impact, criteria)
    diagnostics += artifact_notes
    # Shared designs can place an independent, deferred output in the default search.
    # Report the ambiguity but never silently narrow an evidence requirement.
    stopped = set(assurance["holds"]) | set(assurance["tools"])
    for test in doc.get("assurance", {}).get("cases", {}):
        missing = sorted(name for name, identity in artifact_rows[test].items()
                         if not identity and name.split("/", 1)[0] in stopped)
        if missing and artifact_kind[test] == "확인":
            diagnostics.append(test + " 산출물 범위 확인 · 보류·차단된 출력 " + ", ".join(missing)
                               + " · 독립성이 확인되면 기준에 필요한 출력만 명시하고 재시험")
    expected_bindings = binding_digests(
        doc, criteria, artifact_rows, artifact_kind, expected_criteria if modern else {}
    )
    counts = {"required": defaultdict(list), "optional": defaultdict(list)}
    # A gap whose boundary is known hides only what depends on it. An unclear shared source
    # keeps the whole read unknown.
    local_gap = [m for m in live.get("unknownIds", []) if m in items] if live.get("unknownScope") == "국소" else []
    gap_tests = {k for k, row in artifact_rows.items()
                 if any(out.split("/")[0] in local_gap for out in row)}

    def obscured(key):
        return bool(live.get("unknown")) and (not local_gap or key in gap_tests)

    for k, item in items.items():
        if not k.startswith("V-"):
            continue
        r = doc.get("results", {}).get(k, {})
        criterion = criteria.get(k)
        want = core.expectation(doc, item, criterion)
        recorded = r.get("status", "pending")
        status = core.status(doc, k, r, criterion)
        source = r.get("source", "")
        cond = blocks[k, "verify"]
        cause = []
        change_driven = k in drift or k in pending_tests
        saved = active.get(source, {})
        entry = saved.get("entry", {})
        proof = saved.get("bindings", {}).get(k)
        if entry.get("outcome") == "rejudge":
            origin_ref = next((x for x in entry["refs"] if x.startswith("E-")), "")
            proof = active.get(origin_ref, {}).get("bindings", {}).get(k)
        binding_mismatch = bool(proof and expected_bindings[k] and proof != expected_bindings[k])
        # A schema 4 binding also covers contracts. Count an output change only
        # when there is evidence of one, not just a different combined digest.
        artifact_mismatch = binding_mismatch and (
            not modern or bool(changed_outputs.intersection(artifact_rows[k]))
        )
        if status in ("pass", "fail"):
            if k in pending_tests:
                cause.append("미해결 변경 · " + ", ".join(sorted(open_changes)))
                status = "stale"
            if modern and artifact_kind[k] == "미상":
                cause.append("산출물 범위 미상 · 명세 또는 승인된 비해당 근거 필요")
                status = "stale"
            if modern and not (criterion or item.get("basis")):
                cause.append("검증 기준 미고정")
                status = "stale"
            if k in drift:
                # Pinning a basis may not hide a real change in what the test depends on.
                cause.append("의존 계약 변경 · " + ", ".join(drift[k]))
                status = "stale"
                change_driven = True
            reason = validate(
                k, item, want, r, active, facts, invalid, expected_bindings[k], state.get("schema", 0) >= 4
            )
            if reason:
                cause.append(reason)
                status = "stale"
            if k in diff["affected"]:
                # A graph hit alone is not a veto. A fresh receipt must prove an actual
                # change, not merely rename an earlier observation.
                previous_sources = set(entry.get("supersedes", ()))
                if old and prior.get(k, {}).get("source") != source:
                    previous_sources.add(prior.get(k, {}).get("source"))
                receipts = facts.get("records", {})
                renewed = bool(proof and proof == expected_bindings[k] and any(
                    receipts.get(p, {}).get("bindings", {}).get(k) not in (None, proof)
                    for p in previous_sources
                ))
                scoped = modern and artifact_kind[k] in ("명세", "비해당")
                included_tasks = {x.split("/")[0] for x in artifact_rows[k]}
                def involved(ids):
                    return any(not scoped or not t.startswith("M-") or t in included_tasks for t in ids)
                first = (
                    legacy_previous is not None and not changed and not reason
                    and status in ("pass", "fail")
                    and first_legacy_case(k, source, entry, doc, old, legacy_previous)
                    and not design_changes.intersection(
                        dependencies(doc, k, {}) | (dependencies(old, k, {}) if k in old["items"] else set())
                    )
                )
                if first:
                    diagnostics.append(f"{k} 형식 3 첫 관측 확인 · 선택한 기준본 {old['rev']}과 대조")
                needs_check = (
                    (not modern and not renewed and not first)
                    or (involved(explicit) and not renewed)
                    or involved(local_changes)
                )
                if needs_check:
                    cause.append("변경 영향 확인 필요")
                    status = "stale"
                    change_driven = True
        if status == "pass":
            for other, row in active.items():
                e = row["entry"]
                if (
                    other != source
                    and e["kind"] == "observation"
                    and not e.get("historical")
                    and (not modern or row.get("bindings", {}).get(k) == expected_bindings[k])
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
        if k in doc.get("assurance", {}).get("cases", {}):
            original = entry
            if entry.get("kind") == "review":
                refs = [ref for ref in entry.get("refs", []) if ref.startswith("E-")]
                if len(refs) == 1:
                    original = active.get(refs[0], {}).get("entry", {})
            check = core.assurance.judge(core, doc, facts, k, want, expected_bindings.get(k),
                                         source, original.get("run"))
            # A new run is recorded separately and must never overwrite this comparison.
            assurance["cases"][k] = dict(check, mode="replay")
            if check["status"] != "verified":
                cause.append(check["reason"])
                if status == "pass":
                    status = "fail" if check["status"] == "violation" else "pending"
        if status == "conflict":
            errors.append(f"{k} 상충 근거 검토 필요")
        need = item.get("need", "required")
        display = status
        if status not in ("stale", "fail", "conflict") and cond:
            display = "blocked"
        if status == "pass" and obscured(k) and not cond:
            display = "unknown"
        if display == "pass" and degraded:
            display = "unknown"
            cause.append("읽기 제한 · 확인 범위 미확정")
        effective = display == "pass"
        if (final or completion) and need != "optional" and not effective:
            errors.append(f"{k} 필수 검증 {display}")
        # Separate what was measured from who later judged it current. A reviewer never
        # replaces the performer, the original method or the measurement time.
        judged = state.get("evidence", {}).get(source, {})
        origin, applied = judged, {}
        if judged.get("kind") == "review":
            applied = {
                f: judged[f]
                for f in ("outcome", "summary", "by", "at", "difference", "priorJudgment")
                if f in judged
            }
            back = [x for x in judged.get("refs", []) if x.startswith("E-")]
            origin = state.get("evidence", {}).get(back[0], {}) if len(back) == 1 else {}
            applied["observation"] = back[0] if len(back) == 1 else ""
        # Availability alone is not a design change: a source that comes back may be released
        # again, while a change stays open until it is reviewed.
        # A target that does not match the trusted sources is a configuration change, not a
        # gap in what can be read: it must not be reported as a temporary availability limit.
        original_id = applied.get("observation", source)
        original_row = active.get(original_id, {})
        original_status = original_row.get("samples", {}).get(k, {}).get("status", "")
        missing = (
            not facts or not facts.get("rules", {}).get(k) or obscured(k)
            or any(not x for x in artifact_rows[k].values())
            or any(x not in facts.get("records", {}) for x in (source, original_id))
            or (original_row and k not in original_row.get("samples", {}))
        )
        availability = bool(
            recorded in ("pass", "fail") and not change_driven and not mismatch and not binding_mismatch and missing
            and status not in ("conflict", "fail") and not effective
        )
        # A stored invalidation keeps its last original verdict. When the same source reads
        # correctly again, say so instead of leaving a recovered gap looking like a change.
        recoverable = ""
        if (recorded == "stale" and not change_driven and k not in diff["affected"] and not degraded
                and not cond and not obscured(k) and not mismatch):
            for row in reversed(doc.get("history", [])):
                if not isinstance(row, dict) or row.get("id") != k or row.get("result", {}).get("status") not in ("pass", "fail"):
                    continue
                past = row["result"]
                if past.get("source") != source:
                    break
                if core.status(doc, k, past, criterion) in ("pass", "fail") and not validate(
                    k,
                    item,
                    core.expectation(doc, item, criterion),
                    past,
                    active,
                    facts,
                    invalid,
                    expected_bindings[k],
                    state.get("schema", 0) >= 4,
                ):
                    recoverable = past["status"]
                break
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
            availability=availability,
            artifactMismatch=artifact_mismatch,
            bindingMismatch=binding_mismatch,
            changeDriven=change_driven,
            persistChange=status == "stale" and not availability,
            recoverable=recoverable,
            pinned=bool(criterion or item.get("basis")),
            artifacts=artifact_kind.get(k, "미상"),
            applied=applied,
            observed=dict(status=original_status, **{
                f: origin[f]
                for f in ("method", "summary", "by", "at", "target", "env", "basis", "case", "run")
                if f in origin
            }),
        )
        counts["optional" if need == "optional" else "required"][display].append(k)
    diff["disposition"] = {}
    for k in diff["paths"]:
        verdict = verdicts[k]
        outcome = active.get(verdict["source"], {}).get("entry", {}).get("outcome")
        diff["disposition"][k] = (
            "자료 가용성 제한"
            if verdict["availability"]
            else "확인 대기"
            if verdict["blocks"] or verdict["display"] in ("unknown", "conflict", "blocked")
            else "재판정"
            if outcome == "rejudge" and verdict["status"] in ("fail", "pass")
            else "재사용"
            if outcome == "reuse" and verdict["effective"]
            else "새 관측"
            if verdict["effective"]
            else "실패" if verdict["status"] == "fail"
            else "재시험"
        )
    # Every verification gets a currency reading, not only the ones on a change path.
    currency = {}
    for k, verdict in verdicts.items():
        currency[k] = (
            "미판정"
            if verdict["recorded"] == "pending"
            else "원판정 복구 후보"
            if verdict["recoverable"]
            else "자료 가용성 제한"
            if verdict["availability"]
            else diff["disposition"].get(k)
            or ("재판정" if verdict["applied"].get("outcome") == "rejudge" and verdict["display"] in ("pass", "fail")
                else "재사용" if verdict["effective"] and verdict["applied"].get("outcome") == "reuse"
                else "이월"
                if verdict["effective"] and verdict["recorded"] == "pass"
                else "확인 대기"
                if verdict["display"] in ("unknown", "blocked", "conflict")
                else "보류"
                if verdict["status"] == "stale"
                else verdict["display"]
            )
        )
        verdict["currency"] = currency[k]
    if not old and changed:
        diagnostics.append("직전 기준본 없음 · 삭제된 연결 미확인")
    risks, closures, unreviewed = [], {}, []
    for k, it in items.items():
        if not k.startswith("H-"):
            continue
        if it.get("open", True):
            risks.append(k)
            continue
        if not modern:
            continue
        closure, why = risk_closure(k, it, state, active)
        closures[k] = dict(closure, reason=why)
        if why:
            unreviewed.append(k)
            diagnostics.append(f"{k} 위험 종료 근거 미확인 · {why}")
    risks.sort()
    unreviewed.sort()
    if final or completion:
        errors.extend(k + " 잔여 위험 검토 미결" for k in risks)
        errors.extend(k + " 위험 종료 근거 미확인" for k in unreviewed)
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
        closures=closures,
        unreviewedClosures=unreviewed,
        reviewCandidates=depth_candidates,
        criteriaDigest=expected_criteria,
        drift={k: sorted(v) for k, v in drift.items()},
        forecast=forecast(doc, verdicts, criteria, expected_criteria, active, mismatch, invalid),
        context=dict(
            project=doc["project"],
            rev=doc["rev"],
            schema=state.get("schema", 0),
            openChanges=sorted(open_changes),
            revision=revision,
            checkedAt=now.isoformat(),
            target=doc["target"],
            previous=bool(old),
            verified=bool(facts),
            targetMismatch=mismatch,
            degraded=degraded,
            example=facts.get("example") is True or "<!-- vmodel:example -->" in raw,
            live=live,
        ),
    )
    if assurance["enabled"] or assurance["tools"]:
        report["assurance"] = assurance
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
    risk_targets = {r: set(items[r].get("refs", [])) for r in report["risks"] + report["unreviewedClosures"]}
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
                    and not a["entry"].get("historical")
                    and a["entry"]["task"] == m
                    and a["entry"]["output"] == key
                    and a["entry"]["target"] == doc["target"]
                }
                obscured = bool(live.get("unknown")) and (
                    live.get("unknownScope") != "국소" or m in live.get("unknownIds", [])
                )
                outputs[key] = (
                    "확인"
                    if (expected and ids == {expected} and m not in live.get("changed", []) and not obscured)
                    else "미확인"
                )
            confirmed = bool(outputs) and all(x == "확인" for x in outputs.values())
            targets = set(items[m].get("refs", [])) | {m} | set(tests)
            holds = [k for t in sorted(targets) for k in blocks[t, "close"]]
            hazards = [r for r, refs in risk_targets.items()
                       if refs.intersection(targets) or r in set().union(*(set(items[t].get("refs", [])) for t in tests))]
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
            residual = [
                "미대조 잔여 " + r["task"] + "/" + r.get("request", "")
                for r in facts.get("residual", []) + live.get("residual", [])
                if r.get("task") == m
            ]
            reasons += residual
            # Only a start-phase block, a prerequisite or an occupied resource stops a start.
            # A close-phase condition holds the end of the work, not the beginning of it.
            if cyclic or deps or blocks[m, "start"] or occupied or residual:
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
                startBlocks=blocks[m, "start"],
                closeHolds=holds,
                residual=residual,
                owner=task.get("owner", "미등록"),
                due=task.get("due", ""),
            )
            if status in ("착수 가능", "검증 필요") and not hazards:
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
    reasons.extend(k + " 종료 근거 미확인" for k in report["unreviewedClosures"])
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
        facts.get("reviewed") is not True
        or facts.get("busy")
        or any(live.get(f) for f in ("busy", "pending", "unknown", "changed", "dirty"))
    ):
        reasons.append("변경·실행·미반영 대조 필요")
    if live.get("residual") or facts.get("residual") or report["context"]["openChanges"]:
        reasons.append("미해결 변경·잔여 효과 대조 필요")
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

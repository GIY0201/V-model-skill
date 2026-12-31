#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Read one vmodel JSON fence, report trace gaps, impacts and effective verdicts."""

import argparse
from datetime import datetime, timezone
from types import SimpleNamespace
from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

FENCE = re.compile(r"^```vmodel[ \t]*\r?\n(.*?)^```[ \t]*\r?$", re.M | re.S)
ID = re.compile(r"[GRDIMHV]-[A-Za-z0-9][A-Za-z0-9_-]*")
LEVEL = {"G": "use", "R": "system", "I": "integration", "D": "unit"}
# References point to prerequisites, except that interfaces link both ends.
ALLOWED = {"G": "", "R": "G", "D": "RDI", "I": "D", "M": "DIM", "V": "GRDIMH", "H": "DRI"}
EXTRA = {
    "D": {"component", "deep"},
    "H": {"cause", "effect", "control", "residual", "open"},
    "V": {"level", "need", "case", "target", "env", "basis"},
}
STATES = {"pass", "fail", "blocked", "skipped", "pending", "stale", "conflict"}


def load_module(name):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    flag = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = flag
    return module


# Only the managed ZIP carries this marker. A damaged full install must fail closed.
MANAGED = Path(__file__).resolve().with_name("managed-v4.txt").is_file()
reader = load_module("records")
require, string, known = reader.require, reader.string, reader.known
fields, unique = reader.fields, reader.unique


def read_record(path):
    raw = path.read_bytes().decode("utf-8-sig")
    matches = list(FENCE.finditer(raw))
    require(
        len(matches) == 1 and len(re.findall(r"^```vmodel\b", raw, re.M)) == 1,
        "vmodel 블록 1개 필요. 기존 기록은 원문과 대조해 수동 검사하거나 변환하세요.",
    )
    match = matches[0]
    doc = json.loads(match[1], object_pairs_hook=unique)
    fields(doc, ("project", "rev", "target", "env", "items", "results", "retired", "history", "assurance"), "기록")
    for key in ("project", "rev", "target", "env"):
        require(string(doc.get(key)), f"{key} 문자열 필요")
    items = doc.get("items")
    require(isinstance(items, dict), "items 객체 필요")
    retired = doc.get("retired", [])
    require(
        isinstance(retired, list)
        and all(isinstance(k, str) and ID.fullmatch(k) for k in retired)
        and len(set(retired)) == len(retired),
        "retired ID 배열 오류",
    )
    require(not set(retired).intersection(items), "철회 ID 재사용")
    require(isinstance(doc.get("history", []), list), "history 배열 필요")
    cases = set()
    for key, item in items.items():
        require(ID.fullmatch(key), f"ID 형식 오류 {key}")
        kind = key[0]
        fields(item, {"text", "refs"} | EXTRA.get(kind, set()), key)
        refs = item.get("refs", [])
        require(
            isinstance(refs, list)
            and all(isinstance(r, str) and ID.fullmatch(r) for r in refs)
            and len(set(refs)) == len(refs),
            f"{key} refs ID 배열 오류",
        )
        for field, value in item.items():
            if field in ("component", "deep", "open"):
                require(type(value) is bool, f"{key} {field} 불리언 필요")
            elif field != "refs":
                require(string(value), f"{key} {field} 빈 값 또는 문자열 형식 오류")
        if kind == "V":
            require(item.get("need", "required") in ("required", "proposed", "optional"), f"{key} need 오류")
            require(item.get("level") in LEVEL.values(), f"{key} level 오류")
            if "case" in item:
                case = item["case"]
                require(
                    case.count("#") == 1 and all(map(string, case.split("#"))) and case not in cases,
                    f"{key} 시험 매핑 중복 또는 형식 오류",
                )
                cases.add(case)
    results = doc.get("results", {})
    require(isinstance(results, dict), "results 객체 필요")
    for key, evidence in results.items():
        require(key in items and key.startswith("V-"), f"대상 없는 현행 판정 {key}")
        fields(evidence, ("status", "source", "target", "env", "basis"), key)
        require(
            all(map(string, evidence.values())) and evidence.get("status") in STATES, f"{key} 판정 형식 오류"
        )
    return doc, raw, match.span(1)


def expectation(doc, item, criterion=None):
    """The basis is pinned per verification. A record revision alone never redefines it.

    Precedence: the schema 4 `criteria` entry, then the item's own `basis`, then the record
    revision as the schema 3 fallback. The pin states which criteria version a result was
    judged against; whether that criteria version still describes today's contracts is a
    separate question answered by `drifted` below.
    """
    basis = (criterion or {}).get("basis") or item.get("basis", doc["rev"])
    return {
        "target": item.get("target", doc["target"]),
        "env": item.get("env", doc["env"]),
        "basis": basis,
    }


def status(doc, key, evidence, criterion=None):
    state = evidence.get("status", "pending")
    if state in ("pass", "fail"):
        expected = expectation(doc, doc["items"][key], criterion)
        if (
            not known(evidence.get("source"))
            or not known(doc["project"])
            or any(not known(v) or evidence.get(k) != v for k, v in expected.items())
        ):
            return "stale"
    return state


def inspect(doc):
    items = doc["items"]
    errors = []
    children = defaultdict(set)
    by_type = defaultdict(set)
    for key, item in items.items():
        kind, refs = key[0], item.get("refs", [])
        by_type[kind].add(key)
        if not known(item.get("text")):
            errors.append(f"{key} 설명 또는 판정 기준 누락")
        for ref in refs:
            if ref not in items or ref == key or ref[0] not in ALLOWED[kind]:
                errors.append(f"{key} 잘못된 연결 {ref}")
            else:
                children[ref].add(key)
        parents = {r[0] for r in refs if r in items}
        needed = {"R": "G", "D": "R", "M": "D"}.get(kind)
        if needed and needed not in parents:
            errors.append(f"{key} 상위 {needed} 연결 누락")
        if kind == "I" and sum(r.startswith("D-") and r in items for r in refs) != 2:
            errors.append(f"{key} 인터페이스 양끝 D 두 개 필요")
        if kind == "H":
            for field in EXTRA["H"] - {"open"}:
                if not known(item.get(field)):
                    errors.append(f"{key} 고장 분석 {field} 누락")
            if not parents:
                errors.append(f"{key} 위험 대상 누락")
        if kind == "V":
            levels = {LEVEL[p] for p in parents if p in LEVEL}
            if levels != {item["level"]} and not (not levels and parents.intersection("MH")):
                errors.append(f"{key} 검증 수준과 대상 불일치")
    for kind in "GRDMV":
        if not by_type[kind]:
            errors.append(f"{kind} 항목 없음")
    matrix = []
    for key, item in sorted(items.items()):
        kind = key[0]
        linked = sorted(children[key])
        if kind in "GRD":
            child = {"G": "R", "R": "D", "D": "M"}[kind]
            if not any(c[0] == child for c in linked):
                errors.append(f"{key} 하위 {child} 연결 누락")
        tests = [c for c in linked if c[0] == "V"]
        if item.get("deep") and not any(c[0] == "H" for c in linked):
            errors.append(f"{key} 심층 고장 분석 H 누락")
        required = [
            v
            for v in tests
            if items[v].get("need") != "optional" and (kind not in LEVEL or items[v]["level"] == LEVEL[kind])
        ]
        if (kind in "GRIMH" or item.get("component")) and not required:
            errors.append(f"{key} 필수 검증 누락")
        matrix.append(
            {
                "id": key,
                "refs": sorted(item.get("refs", [])),
                "dependents": [k for k in linked if k[0] != "V"],
                "tests": tests,
            }
        )
    # Only M prerequisites impose execution order. Design feedback may be cyclic.
    indegree = {key: sum(r in by_type["M"] for r in items[key].get("refs", [])) for key in by_type["M"]}
    ready = deque(key for key, n in indegree.items() if not n)
    while ready:
        for key in children[ready.popleft()] & by_type["M"]:
            indegree[key] -= 1
            if not indegree[key]:
                ready.append(key)
    blocked = sorted(key for key, n in indegree.items() if n)
    if blocked:
        errors.append("작업 순환 또는 그 종속 " + ", ".join(blocked))
    # An unclassified decision sitting on a declared boundary is a review candidate, not a
    # finding: depth follows scale, complexity, risk and uncertainty, and a small project
    # should not be forced into a failure analysis for every decision it writes down.
    boundary = {r for key, item in items.items() if key[0] in "IH" for r in item.get("refs", [])}
    candidates = sorted(
        key
        for key in by_type["D"]
        if key in boundary and not items[key].get("component") and not items[key].get("deep")
    )
    return errors, matrix, candidates


def contracts(state):
    return engine.contracts(state)


def definition(item, extra=None):
    if item is None:
        return None
    # Reference order and closing a residual-risk review don't change the design.
    return ({k: v for k, v in item.items() if k not in ("refs", "open", "need")}, set(item.get("refs", [])), extra)


def impact(doc, old, changed, contract=None, previous=None):
    """Union both graphs. Upstream context is reported without flooding sibling branches."""
    items, before = doc["items"], old["items"] if old else {}
    contract, previous = contract or {}, previous or {}
    seeds = set(changed)
    edges, parents = defaultdict(set), defaultdict(set)
    if old:
        require(doc["project"] == old["project"], "다른 프로젝트 기준본")
        require(not set(old.get("retired", [])) & items.keys(), "이전 철회 ID 재사용")
        for key in set(items) | set(before):
            new, prev = items.get(key), before.get(key)
            if definition(new, contract.get(key)) != definition(prev, previous.get(key)):
                seeds.add(key)
            elif key.startswith("V-"):
                # A global revision increment alone is not a design change.
                if any(new.get(k, doc[k]) != prev.get(k, old[k]) for k in ("env", "target")):
                    seeds.add(key)
    for key in seeds:
        require(key in items or key in before, f"변경 ID 없음 {key}")
    for graph in (before, items):
        for key, item in graph.items():
            for ref in item.get("refs", []):
                edges[ref].add(key)
                parents[key].add(ref)
                if key[0] == "I":
                    edges[key].add(ref)

    def walk(graph, start):
        seen, queue = set(start), deque(sorted(start))
        while queue:
            for nxt in sorted(graph[queue.popleft()] - seen):
                seen.add(nxt)
                queue.append(nxt)
        return seen

    affected = walk(edges, seeds)
    context = walk(parents, affected) - affected
    # A changed component can invalidate the system and use checks above it.
    for key in walk(parents, {k for k in affected if k[0] not in "VH"}) - affected:
        if key[0] in "RG":
            affected.update(c for c in edges[key] if c[0] == "V")
    return {
        "changed": sorted(seeds),
        "affected": sorted(affected),
        "context": sorted(context - affected),
        "removed": sorted(before.keys() - items.keys()),
    }


def read_junit(path):
    """Only an explicit suite identity may bind machine results to a design."""
    with path.open("rb") as stream:
        data = stream.read(8 * 1024 * 1024 + 1)
    require(len(data) <= 8 * 1024 * 1024, "JUnit 파일당 8 MiB 초과")
    xml = data.decode("utf-8-sig")
    require(
        "\0" not in xml and "<!DOCTYPE" not in xml and "<!ENTITY" not in xml, "JUnit UTF-8 일반 XML만 허용"
    )
    root = ET.fromstring(xml)
    require(root.tag in ("testsuites", "testsuite"), "JUnit testsuite 형식 필요")
    file_id = hashlib.sha256(data).hexdigest()
    for suite in root.iter("testsuite"):
        props = unique(
            (p.get("name"), p.get("value"))
            for p in suite.findall("./properties/property")
            if p.get("name") in ("project", "basis", "env", "target", "run", "method")
        )
        cases = suite.findall("testcase")
        if cases and not suite.findall("testsuite"):
            # Avoid turning truncated reports into all-green evidence.
            for attr, tag in (
                ("tests", None),
                ("errors", "error"),
                ("failures", "failure"),
                ("skipped", "skipped"),
            ):
                if attr in suite.attrib:
                    count = sum(tag is None or case.find(tag) is not None for case in cases)
                    require(suite.get(attr) == str(count), f"JUnit {attr} 집계와 사례 불일치")
        for case in cases:
            name = case.get("classname", "") + "#" + case.get("name", "")
            flags = {child.tag for child in case}
            if flags.intersection(("failure", "error")) or case.get("status") in ("failed", "error"):
                verdict = "fail"
            elif (
                "skipped" in flags
                or case.get("status", "run") not in ("run", "passed")
                or case.get("result", "completed") not in ("completed", "passed")
                or flags - {"system-out", "system-err", "properties"}
            ):
                verdict = "skipped"
            else:
                verdict = "pass"
            yield name, dict(props, status=verdict, source=f"sha256:{file_id} {name}")


def import_results(doc, paths, active=None, criteria=None, *, superseded=None, replayed=None):
    mapping = {item["case"]: key for key, item in doc["items"].items() if "case" in item}
    criteria = criteria or {}
    applied, ignored, failures = {}, set(), set()
    replayed = replayed if replayed is not None else set()
    for path in paths:
        for name, observation in read_junit(path):
            key = mapping.get(name)
            if not key:
                ignored.add(name)
                if observation["status"] == "fail":
                    failures.add(name)
                continue
            require(
                observation.pop("project", None) == doc["project"]
                and status(doc, key, dict(observation, status="pass"), criteria.get(key)) == "pass",
                f"{key} JUnit project/target/env/basis 누락 또는 불일치",
            )
            run, method = observation.pop("run", None), observation.pop("method", None)
            if active is not None:
                def matches(row):
                    entry = row["entry"]
                    return (
                        entry["kind"] == "observation"
                        and entry.get("case") == name
                        and run
                        and entry.get("run") == run
                        and entry["method"] == method
                        and key in entry["refs"]
                        and row.get("report") == observation["source"].split()[0]
                    )

                receipts = [k for k, row in active.items() if matches(row)]
                # A trusted correction can arrive before the report it supersedes.
                # Ignore only an exact, verified copy, never a new failure on the same case.
                if not receipts and any(
                    matches(row)
                    and row.get("samples", {}).get(key, {}).get("status") == observation["status"]
                    and all(row["entry"].get(f) == observation.get(f) for f in ("target", "basis", "env"))
                    for row in (superseded or {}).values()
                ):
                    replayed.add(key)
                    continue
                require(len(receipts) <= 1, f"{key} 중복 실행 근거")
                if receipts:
                    observation["source"] = receipts[0]
            require(key not in applied, f"{key} JUnit 중복 사례 {name}")
            applied[key] = observation
    if paths:
        require(applied or replayed, "JUnit과 일치하는 명시적 case 없음")
    for key, evidence in applied.items():
        receipt = (active or {}).get(evidence["source"], {})
        adopt(doc, key, evidence, criteria, receipt.get("entry", {}).get("supersedes", ()))
    return sorted(applied), sorted(ignored), sorted(failures)


def adopt(doc, key, result, criteria=None, supersedes=()):
    """The single place that decides how an incoming result meets a stored one.

    A JUnit report, an automatic collection and a manual handover all pass through here, so
    the order of arrival cannot change the outcome. An omission or a pass obtained in another
    configuration never closes a failure; a correction that names the result it replaces does.
    """
    results = doc.setdefault("results", {})
    prior = results.get(key)
    if prior == result:
        return "unchanged"
    if not prior:
        results[key] = result
        return "applied"
    prior_state = status(doc, key, prior, (criteria or {}).get(key))
    if prior_state == "stale" and prior.get("source") == result.get("source"):
        return "unchanged"
    if prior_state == "fail" and result["status"] == "skipped":
        # Skipping a rerun cannot clear the preceding failure.
        row = {"id": key, "result": result}
        if not any(entry == row for entry in doc.get("history", [])):
            doc.setdefault("history", []).append(row)
        return "history"
    corrected = prior.get("source") and prior["source"] in tuple(supersedes)
    if (prior_state == "conflict" and not corrected) or ({prior_state, result["status"]} == {"pass", "fail"} and not corrected):
        result = dict(result, status="conflict")
    if prior == result:
        return "unchanged"
    doc.setdefault("history", []).append({"id": key, "result": prior})
    results[key] = result
    return "conflict" if result["status"] == "conflict" else "applied"


engine = load_module("evaluation")
assurance = load_module("assurance")


def evaluate(
    doc,
    old=None,
    changed=(),
    junit=(),
    final=False,
    *,
    raw="",
    old_raw=None,
    completion=False,
    facts=None,
    now=None,
    live=None,
    strict=False,
):
    api = SimpleNamespace(
        reader=reader,
        assurance=assurance, digest=engine.digest, fields=fields, known=known,
        inspect=inspect,
        require=require,
        impact=impact,
        contracts=contracts,
        expectation=expectation,
        status=status,
        import_results=import_results,
    )
    return engine.evaluate(
        api,
        doc,
        raw,
        old,
        changed,
        junit,
        final,
        completion,
        facts,
        now or datetime.now(timezone.utc),
        live,
        strict,
        old_raw,
    )


def load_facts(path):
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    fields(
        data,
        "project target rules records outputs priority components reviewed busy example residual checks toolBlocks".split(),
        "대조 자료",
    )
    for k in ("rules", "records", "outputs"):
        require(isinstance(data.get(k, {}), dict), f"{k} 객체 필요")
    for k in ("priority", "components", "busy"):
        value = data.get(k, [])
        require(
            isinstance(value, list) and all(known(x) for x in value) and len(value) == len(set(value)),
            f"{k} 목록 오류",
        )
    for k in ("rules", "records"):
        require(all(isinstance(v, dict) for v in data.get(k, {}).values()), k + " 항목 오류")
    require(all(known(v) for v in data.get("outputs", {}).values()), "산출물 식별값 오류")
    require(isinstance(data.get("residual", []), list) and all(
        isinstance(r, dict) and known(r.get("task")) and known(r.get("effects"))
        for r in data.get("residual", [])
    ), "잔여 효과의 작업·대상 필요")
    json.dumps(data, allow_nan=False)
    require(known(data.get("project")) and known(data.get("target")), "실제 프로젝트·대상 필요")
    return data


PLAN_HELP = (
    "추적표만 보려면 기본 검사로 다시 열고 완료는 보류하세요. "
    "각 G·R에 필수 V를 연결하고 vmodel.assurance.cases에 순서·금지 동작·대조 결함을 적은 뒤 "
    "실제 근거와 함께 --require-assurance --completion으로 재검사하세요. "
    "references/assurance.md · examples/lesson.ko.md"
)


def compare(
    record,
    doc,
    raw,
    *,
    facts_path=None,
    old=None,
    old_raw=None,
    changed=(),
    junit=(),
    final=False,
    completion=False,
    strict=False,
    review_context=False,
):
    live = {}
    local = Path(__file__).with_name("progress.py")
    if local.is_file():
        live, linked = load_module("progress").compare(record, doc, raw, reader)
        facts_path = facts_path or linked
    snapshot = load_facts(facts_path)
    result = evaluate(
        doc,
        old,
        changed,
        junit,
        final,
        raw=raw,
        old_raw=old_raw,
        completion=completion,
        facts=snapshot,
        live=live,
        strict=strict,
    )
    result["context"]["digest"] = hashlib.sha256(raw.encode()).hexdigest()
    if review_context:
        state = reader.parse(raw, doc)[0]
        result["context"]["configuration"] = engine.configuration(doc, state, snapshot or {})
        result["context"]["reviewed"] = (snapshot or {}).get("reviewed") is True
    review = assurance.weakened(old, doc)
    result["verification"] = dict(mode="replay", executed=False, reviewRequired=review)
    if "assurance" not in doc:
        if MANAGED and not Path(__file__).resolve().with_name("live_checks.py").exists():
            # Keep the original result of old pipelines distinct from behavior verification.
            result["verification"]["legacy"] = True
            result["diagnostics"].append("기존 기준 판정 · 행동 검증 미확인 · --require-assurance로 별도 확인")
        else:
            assurance.block(result, "행동 검증 계획 필요", final or completion)
        result["diagnostics"].append(PLAN_HELP)
    if review:
        assurance.block(result, "이전 검증 조건 변경 검토 필요 · " + ", ".join(review), final or completion)
    result["completion"]["evidenceMode"] = "replay"
    if result["mode"] == "plan" and not result["completion"]["complete"] and not result["errors"]:
        result["diagnostics"].append(
            "설계 조회 · 출력 정의와 관측 원자료는 완료 판정에 필요합니다. 설계 단계에서는 미확인으로 둘 수 있습니다."
        )
    if any("출력 정의 필요" in row["reasons"] for row in result["work"].values()):
        result["diagnostics"].append(
            "출력 정의 필요 · 완료를 확인하려면 project-state의 tasks에서 각 M의 outputs에 산출물 이름을 "
            "등록하고 --facts로 실제 산출물 식별값을 대조하세요. references/evidence.md"
        )
    if junit and any(row["status"] == "stale" for row in result["verdicts"].values()):
        result["diagnostics"].append(
            "JUnit 재검토 · project-state와 --facts에서 기준 보존본, 관측 출처, 실행 ID와 "
            "원본 XML 지문을 확인하세요. references/checks.md"
        )
    return result


def markdown(report):
    def names(values):
        return ", ".join(values) or "—"

    yield "## " + ("보완 필요" if report["errors"] else "기록 검사 통과")
    yield (
        f"검사 범위 {report['mode']} · 관리 형식 {report['context']['schema'] or '없음'}"
        + (" · 읽기 제한" if report["context"]["degraded"] else "")
        + " · 제품 완료와 실제 시험 적합성은 별도 확인"
    )
    receipt = report.get("verification", {})
    if receipt.get("executed"):
        yield "행동 시험 실행 · " + ("통과" if receipt["passed"] else "실패") + " · " + receipt["run"]
    else:
        yield "저장된 자료 대조 · 이번에 실행한 시험 없음"
    if report["context"].get("example"):
        yield "예제 자료 · 실제 프로젝트의 인수·실행 근거로 사용하지 마세요."
    if receipt.get("reason"):
        yield "이번 실행 보류 사유 · " + receipt["reason"]
    for message in report["diagnostics"]:
        yield "- " + message
    if report["drift"]:
        yield "- 기준 고정 후 의존 계약 변경 " + names(sorted(report["drift"]))
    if report["unreviewedClosures"]:
        yield "- 위험 종료 근거 미확인 " + names(report["unreviewedClosures"])
    if report["reviewCandidates"]:
        yield "- 경계의 미분류 결정 · 깊이 검토 후보 " + names(report["reviewCandidates"])
    yield (
        "인수 · "
        + report["acceptance"]
        + " / 전체 · "
        + ("충족" if report["completion"]["complete"] else "보류")
        + (" · 기존 기준 적용 · 행동 검증 미확인" if receipt.get("legacy") else "")
        + (" · 저장 근거와 이번 실행을 함께 판정" if receipt.get("executed") else " · 저장 자료 대조")
    )
    for key, row in report.get("assurance", {}).get("cases", {}).items():
        yield f"- {key} · {row['case']} · 저장 자료 대조 · {row['reason']} · 기준 {row['contract']}"
        if receipt.get("mode") == "run":
            actual = receipt["cases"].get(key)
            label = actual["reason"] if actual else "확인하지 못함"
            yield f"  - {key} · 이번 실행 · {label}"
    for k, w in report["work"].items():
        yield f"- {k} {w['status']} · {names(w['reasons'])}"
    for issue in report["errors"]:
        yield "- " + issue
    for key, label in (
        ("changed", "변경"),
        ("affected", "재검토 후보"),
        ("context", "상위 맥락"),
        ("removed", "철회 후보"),
    ):
        if report["impact"][key]:
            yield f"- {label} {names(report['impact'][key])}"
    if report["imported"]:
        yield "- JUnit 반영 " + names(report["imported"])
        yield f"- 매핑 밖 사례 {len(report['unmapped'])}개"
    yield "\n| ID | 참조 | 종속 | 검증 | 구분 · 현행 판정 |"
    yield "|---|---|---|---|---|"
    for row in report["matrix"]:
        v = report["verdicts"].get(row["id"])
        verdict = v["need"] + " · " + v["display"] if v else "—"
        yield (
            "| "
            + " | ".join(
                [row["id"], names(row["refs"]), names(row["dependents"]), names(row["tests"]), verdict]
            )
            + " |"
        )


def forecast_markdown(report):
    """Read-only transition forecast. Nothing here is a decision to re-run a test."""
    rows = report["forecast"]
    groups = {}
    for key, row in sorted(rows.items()):
        groups.setdefault(row["group"], []).append(key)
    yield "\n## 전환 예상표 · 쓰기 없음"
    yield f"검증 {len(rows)}건 · 중복 없이 한 묶음에만 속한다. 승인된 전환에서만 적용 근거를 추가한다."
    yield "\n| 묶음 | 건수 | 검증 ID |"
    yield "|---|---|---|"
    for group in engine.GROUPS:
        if groups.get(group):
            yield f"| {group} | {len(groups[group])} | " + ", ".join(groups[group]) + " |"
    for key, row in sorted(rows.items()):
        if row["group"] != "유지 가능":
            yield f"- {key} · {row['group']} · {row['why']}"
            if row.get("criterion"):
                yield "  - criteria 후보 " + json.dumps(row["criterion"], ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--previous", type=Path, help="previous design record")
    parser.add_argument("--changed", action="append", default=[], metavar="ID")
    parser.add_argument("--junit", type=Path, action="append", default=[], metavar="XML")
    parser.add_argument("--save-as", type=Path, help="new Markdown file for reviewed import, never overwrite")
    parser.add_argument("--final", action="store_true", help="also check required verdicts")
    parser.add_argument("--require-assurance", action="store_true", help="require behavioral checks, even for imported records")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument(
        "--completion", action="store_true", help="also check outputs, scope, unresolved work and acceptance"
    )
    parser.add_argument("--facts", type=Path, help="trusted source and current configuration export")
    parser.add_argument(
        "--forecast", action="store_true", help="read-only transition forecast per verification"
    )
    parser.add_argument("--run-dir", type=Path, help="new, empty receipt directory to create")
    parser.add_argument("--watch", action="append", type=Path, default=[], help="test or input file to fingerprint")
    parser.add_argument("--run", nargs=argparse.REMAINDER, help="explicit trusted adapter command, must come last")
    args = parser.parse_args()
    try:
        if args.run is not None or args.watch or args.run_dir:
            require(not MANAGED, "자동 업데이트판에서는 --run을 제공하지 않습니다. 별도 전체판으로 실행하세요.")
            require(args.run and args.run_dir and args.watch and args.facts and (args.final or args.completion)
                    and not (args.save_as or args.forecast), "--run은 --run-dir, --watch, --facts, --final 또는 --completion과 사용")
            runner = load_module("live_checks")
            before = runner.inputs(args)
        doc, raw, (start, end) = read_record(args.record)
        if args.require_assurance and "assurance" not in doc:
            owners = sorted(k for k in doc["items"] if k.startswith(("G-", "R-")))
            problem = dict(input_error="행동 검증 계획 필요", missingOwners=owners, recovery=PLAN_HELP)
            if args.json:
                print(json.dumps(problem, ensure_ascii=False))
            else:
                print("입력 오류 · 행동 검증 계획 필요 · " + ", ".join(owners), file=sys.stderr)
                print(PLAN_HELP, file=sys.stderr)
            return 2
        old, old_raw = (None, None)
        if args.previous:
            old, old_raw, _ = read_record(args.previous)
        report = compare(
            args.record,
            doc,
            raw,
            facts_path=args.facts,
            old=old,
            old_raw=old_raw,
            changed=args.changed,
            junit=args.junit,
            final=args.final,
            completion=args.completion,
        )
        if args.run:
            runner.execute(sys.modules[__name__], args, doc, report, before)
        if args.save_as:
            require(not args.forecast, "--forecast는 읽기 전용이므로 --save-as와 함께 쓸 수 없음")
            require(
                not report["context"]["degraded"]
                and not any(s.startswith(("불완전", "형식 ")) for s in report["diagnostics"]),
                "불완전한 입력은 저장할 수 없음",
            )
            require(args.junit, "--save-as는 JUnit 반영 시에만 사용")
            require(not report["unmapped_failures"], "매핑 밖 실패를 먼저 검토한 뒤 반영하세요")
            # Persist invalidations too, so reopening the draft cannot resurrect an old pass.
            # A source that merely could not be read right now is not written down as stale:
            # that would freeze a temporary gap into the record.
            for key, verdict in report["verdicts"].items():
                prior = doc.get("results", {}).get(key)
                if verdict["availability"] or not verdict["persistChange"]:
                    continue
                if verdict["status"] == "stale" and prior and prior["status"] != "stale":
                    doc.setdefault("history", []).append({"id": key, "result": prior})
                    doc["results"][key] = dict(prior, status="stale")
            block = json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)
            ending = "\r\n" if "\r\n" in raw else "\n"
            draft = raw[:start] + (block + "\n").replace("\n", ending) + raw[end:]
            with args.save_as.open("x", encoding="utf-8", newline="") as output:
                output.write(draft)
            report["draft"] = str(args.save_as)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            lines = list(markdown(report))
            if args.forecast:
                lines += list(forecast_markdown(report))
            print("\n".join(lines))
            if args.save_as:
                print("\n새 반영본 생성 · 원문과 대조 후 채택 필요")
        return int(bool(report["errors"]))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, ET.ParseError) as exc:
        if args.json:
            print(json.dumps({"input_error": str(exc)}, ensure_ascii=False))
        else:
            print(f"입력 오류 · {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    # Isolated Python on Windows ignores PYTHONIOENCODING. Pipes carry UTF-8 JSON and paths.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())

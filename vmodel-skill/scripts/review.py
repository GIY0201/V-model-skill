#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Opt-in CI review of the existing design, without starting a task or changing its verdict."""
import argparse
import importlib.util
import json
import re
import unicodedata
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

spec = importlib.util.spec_from_file_location("checker", Path(__file__).resolve().with_name("check_design.py"))
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
require, known, fields = core.require, core.known, core.fields
coverage_xml = core.load_module("coverage_xml")
STAGES = ("design", "implement", "integration", "complete")
# Project review prompts, never a normative mapping of objectives or certification levels.
PROFILES = {
    "aerospace": (
        "운용 범위와 기체·소프트웨어에 할당된 요구의 출처를 확인했는가?",
        "격리 경계와 자원 한도, 고장 전파 방지 방법을 검토했는가?",
        "모의와 실장 환경 차이, 경계·고장 시험과 구조 커버리지 한계를 검토했는가?",
        "독립 검토자가 미해결 이상과 잔여 위험의 수락 범위를 확인했는가?",
    ),
    "automotive": (
        "운전 상황과 안전 목표에서 파생된 요구의 출처를 확인했는가?",
        "고장 탐지와 안전 상태 전환의 시간 한도 및 책임을 검토했는가?",
        "차량 통신 지연·신호 유실·복구 시험의 환경과 결과를 검토했는가?",
        "독립 검토자가 변경 영향과 잔여 위험 수락 근거를 확인했는가?",
    ),
    "medical": (
        "사용 목적과 예상되는 사용 오류를 요구사항에 반영했는가?",
        "위험 통제 기능과 실패 시 동작, 외부 구성요소의 책임을 검토했는가?",
        "실제 사용 조건과 위험 통제 실패 시험의 근거를 확인했는가?",
        "독립 검토자가 미해결 문제와 잔여 위험 판단의 출처를 확인했는가?",
    ),
    "systems": (
        "이해관계자의 요구와 인수 조건을 운용 상황에 연결했는가?",
        "구성요소별 책임과 인터페이스 계약, 수명 주기 제약을 검토했는가?",
        "구성 간 통합 순서와 경계 시험, 검증 환경의 차이를 확인했는가?",
        "독립 검토자가 실제 사용 결과와 인수 범위 및 변경 이력을 확인했는가?",
    ),
}
KINDS = dict(zip(STAGES, "RDVG"))


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=core.unique)


def policy_for(args, doc):
    policy = load(args.policy) if args.policy else {"project": doc["project"], "profiles": args.profile}
    fields(policy, ("project", "profiles", "links", "coverage", "objectives"), "policy")
    require(policy.get("project") == doc["project"], "policy 프로젝트 불일치")
    profiles = policy.get("profiles")
    require(isinstance(profiles, list) and all(p in PROFILES for p in profiles)
            and len(profiles) == len(set(profiles)), "분야 목록 오류")
    if args.policy and args.profile:
        require(set(args.profile) == set(profiles), "지정한 분야와 policy 불일치")
    links = policy.get("links", [])
    require(isinstance(links, list), "links 배열 필요")
    seen = set()
    for row in links:
        fields(row, ("kind", "external", "id"), "links")
        key, kind, ref = row.get("id"), row.get("kind"), row.get("external")
        require(known(ref) and key in doc["items"], "외부 참조 또는 설계 ID 오류")
        require((kind == "SysML" and key[0] in "GRDI") or
                (kind in ("MIL", "SIL", "HIL", "static") and key[0] == "V"), "외부 자료 종류와 ID 불일치")
        link = (kind, ref, key)
        require(link not in seen, "외부 연결 중복")
        seen.add(link)
    objectives = policy.get("objectives", {})
    require(isinstance(objectives, dict), "objectives 객체 필요")
    for key, obj in objectives.items():
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", key), "검토 항목 ID 오류")
        fields(obj, ("stage", "reference", "question", "refs", "tasks"), key)
        require(obj.get("stage") in STAGES and known(obj.get("reference")) and
                known(obj.get("question")), key + " 단계·기준 출처·질문 필요")
        for field in ("refs", "tasks"):
            if field == "tasks" and field not in obj:
                continue
            ids = obj.get(field)
            require(core.reader.strings(ids) and all(k in doc["items"] for k in ids),
                    key + " 설계 연결 오류")
            if field == "tasks":
                require(obj["stage"] == "implement" and all(k.startswith("M-") for k in ids),
                        key + " 구현 작업 범위 오류")
    coverage_xml.validate(policy, doc["items"])
    return policy


def questions(policy):
    for name in policy["profiles"]:
        for phase, question in zip(STAGES, PROFILES[name]):
            yield dict(id=name+"."+phase, stage=phase, kind=KINDS[phase], question=question)
    for key, obj in policy.get("objectives", {}).items():
        row = dict(obj, id="project."+key)
        row["requiredRefs"] = row.pop("refs")
        yield row


def identity(value):
    return unicodedata.normalize("NFKC", value).strip().casefold()


def reviews(policy, evidence, items, stage, task, reasons):
    plans = []
    records = evidence.get("reviews", {})
    require(isinstance(records, dict), "reviews 객체 필요")
    for row in questions(policy):
        key, phase = row["id"], row["stage"]
        applicable = stage != "implement" or task in row.get("tasks", [task])
        row.update(status="missing", required=applicable and STAGES.index(phase) <= STAGES.index(stage))
        if key in records:
            rec = records[key]
            fields(rec, ("refs", "source", "author", "reviewer", "outcome"), key)
            refs = rec.get("refs")
            require(core.reader.strings(refs) and all(k in items for k in refs), key + " 설계 연결 오류")
            if "kind" in row:
                require(any(k.startswith(row["kind"]+"-") for k in refs), key + " · " + row["kind"] + " 연결 필요")
            else:
                require(set(row["requiredRefs"]) <= set(refs), key + " 지정된 근거 대상 누락")
            require(all(known(rec.get(k)) for k in ("source", "author", "reviewer"))
                    and rec.get("outcome") in ("accepted", "open", "rejected"), key + " 검토 정보 오류")
            row.update(rec, status=rec["outcome"])
            if phase == "complete" and identity(rec["author"]) == identity(rec["reviewer"]):
                row["status"] = "independent-review-required"
        if row["required"] and row["status"] != "accepted":
            reasons.append(key + " · " + row["status"])
        plans.append(row)
    require(set(records) <= {r["id"] for r in plans}, "정책 밖 검토 항목")
    return plans


def assess(args, doc, report):
    stage, task = args.stage, args.task
    items, work = doc["items"], report["work"]
    require((stage == "implement" and task in work) or (stage != "implement" and task is None),
            "implement에만 활성 --task M-ID 한 개 필요")
    reasons = list(report["errors"])
    context = report["context"]
    if not report.get("assurance", {}).get("enabled"):
        reasons.append("행동 검증 계획 필요")
    if report["verification"]["reviewRequired"]:
        reasons.append("이전 행동 검증 조건 변경 검토 필요")
    if context["targetMismatch"] or context["degraded"]:
        reasons.append("대상 또는 설계 입력 확인 필요")
    if stage != "design":
        if context["example"]:
            reasons.append("예제는 실제 프로젝트 판정에서 제외")
        if not context["verified"]:
            reasons.append("현재 프로젝트와 대조한 원자료 필요")
    if stage == "implement":
        row = work[task]
        candidates = {c["id"] for c in report["next"] if c["action"] == "구현"}
        if task not in candidates or row["status"] != "착수 가능":
            reasons.append(task + " · " + row["status"] + " · " + ", ".join(row["reasons"]))
    elif stage == "integration":
        tests = [k for k, v in report["verdicts"].items()
                 if v["need"] != "optional" and items[k]["level"] in ("unit", "integration")]
        if not any(items[k]["level"] == "integration" for k in tests):
            reasons.append("필수 통합 검증 없음")
        for k in tests:
            verdict = report["verdicts"][k]
            if not verdict["effective"]:
                reasons.append(k + " · " + verdict["display"])
        for key, row in work.items():
            if not row["outputs"] or set(row["outputs"].values()) != {"확인"}:
                reasons.append(key + " · 산출물 미확인")
            if row["status"] == "차단" or row["startBlocks"] or row["closeHolds"] or row["residual"]:
                reasons.append(key + " · 차단 또는 잔여 효과")
        if not context["reviewed"] or any(context["live"].get(k) for k in
                                          ("busy", "pending", "unknown", "changed", "dirty", "residual")):
            reasons.append("실행·변경 상태와 원자료 확인 필요")
        if report["risks"] or report["unreviewedClosures"] or context["openChanges"]:
            reasons.append("열린 위험 또는 변경 확인 필요")
    elif stage == "complete" and not report["completion"]["complete"]:
        if not reasons:
            reasons.extend(report["completion"]["reasons"] or ["완료 조건 미충족"])
    return reasons


def inspect(args):
    doc, raw, _ = core.read_record(args.record)
    old, old_raw = core.read_record(args.previous)[:2] if args.previous else (None, None)
    policy = policy_for(args, doc)
    report = core.compare(args.record, doc, raw, old=old, old_raw=old_raw,
                          facts_path=args.facts, junit=args.junit, strict=True, review_context=True,
                          completion=args.stage == "complete")
    reasons = assess(args, doc, report)
    basis = core.engine.digest([report["context"]["configuration"],
                                report["context"]["example"], policy, report["criteriaDigest"],
                                {p: PROFILES[p] for p in policy["profiles"]}])
    receipt = load(args.evidence) if args.evidence else {}
    fields(receipt, ("basis", "reviews", "coverage"), "evidence")
    if args.evidence and receipt.get("basis") != basis:
        reasons.append("검토 근거와 설계·정책 기준 불일치")
        receipt = {}
    checks = reviews(policy, receipt, doc["items"], args.stage, args.task, reasons)
    coverage = coverage_xml.compare(policy, receipt, args.coverage, args.stage, reasons)
    trace = {}
    for link in report["matrix"]:
        key = link["id"]
        item = doc["items"][key]
        entry = dict(link, text=item.get("text", ""), external=[], details={
            k: v for k, v in item.items() if k not in ("refs", "text")})
        if key in report["verdicts"]:
            v = report["verdicts"][key]
            entry.update(recorded=v["recorded"], status=v["display"], effective=v["effective"],
                         source=v["source"], reasons=v["reasons"], need=v["need"])
        if key in report["work"]:
            entry.update({k: v for k, v in report["work"][key].items() if k != "tests"})
        if key in doc.get("assurance", {}).get("cases", {}):
            entry["behavior"] = doc["assurance"]["cases"][key]
            entry["observation"] = report["assurance"]["cases"].get(key)
        trace[key] = entry
    for row in checks:
        for key in set(row.get("requiredRefs", [])) | set(row.get("refs", [])):
            trace[key].setdefault("reviews", []).append(row["id"])
    for link in policy.get("links", []):
        trace[link["id"]]["external"].append(link)
    return dict(project=doc["project"], revision=doc["rev"], target=doc["target"], environment=doc["env"],
                recordSHA256=report["context"]["digest"], basis=basis, profiles=policy["profiles"],
                gate=dict(stage=args.stage, task=args.task, passed=not reasons,
                          reasons=list(dict.fromkeys(reasons))),
                executed=False, executionAuthorized=False, example=report["context"]["example"],
                evidenceMode="replay", reviews=checks, coverage=coverage, trace=trace,
                diagnostics=report["diagnostics"], impact=report["impact"], acceptance=report["acceptance"],
                candidates=report["next"])


def summary(result):
    gate = result["gate"]
    yield "검토 단계 · " + gate["stage"] + " · " + ("통과" if gate["passed"] else "보류")
    yield "저장 자료 대조 · 새 시험 미실행 · 실행 승인과 인증 판정은 별도"
    yield "기준 지문 · " + result["basis"]
    for reason in gate["reasons"]:
        yield "- " + reason
    for row in result["reviews"]:
        label = "필수" if row["required"] else "이번 판정 제외"
        yield "- " + " · ".join([row["id"], label, row["status"], row["question"]])


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(option_string + " 중복 지정")
        setattr(namespace, self.dest, values)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("record", type=Path)
    parser.add_argument("--stage", choices=STAGES, required=True, action=Once)
    parser.add_argument("--task", action=Once)
    parser.add_argument("--profile", choices=sorted(PROFILES), action="append", default=[])
    for option in ("facts", "previous", "policy", "evidence", "coverage", "export"):
        parser.add_argument("--"+option, type=Path, action=Once)
    parser.add_argument("--junit", action="append", default=[], type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = inspect(args)
        if args.export:
            core.load_module("review_export").write(args.export, result)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
              if args.json else "\n".join(summary(result)))
        return 0 if result["gate"]["passed"] else 1
    except (ValueError, KeyError, TypeError, OSError, AttributeError, IndexError,
            RecursionError, OverflowError, ET.ParseError) as exc:
        if args.json:
            print(json.dumps({"input_error": str(exc)}, ensure_ascii=False))
        else:
            print("입력 오류 · " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())

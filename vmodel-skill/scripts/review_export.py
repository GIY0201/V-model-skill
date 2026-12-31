# SPDX-License-Identifier: MPL-2.0
"""One-way review views with bidirectional links to the canonical record's IDs."""
import html
import json
import re

SECTIONS = (
    ("requirements", "목표와 요구사항", "GR"),
    ("architecture", "구성요소와 인터페이스", "DI"),
    ("modules", "구현 작업과 산출물", "M"),
    ("tests", "검증 계획과 현재 판정", "V"),
    ("risks", "위험과 대응", "H"),
)
PAGES = {kind: page for page, _, kinds in SECTIONS for kind in kinds}
STAGES = {"design": "설계", "implement": "착수", "integration": "통합", "complete": "완료"}
LABELS = {"level": "검증 수준", "case": "시험", "component": "구성요소", "deep": "심층 검토",
          "cause": "원인", "effect": "영향", "control": "대책", "residual": "잔여 위험",
          "open": "미해결", "target": "대상", "env": "환경", "basis": "기준",
          "need": "필요도", "owner": "담당", "due": "기한", "recorded": "기록 당시",
          "status": "현재", "effective": "유효", "source": "근거", "reviews": "검토 항목"}


def text(value):
    if isinstance(value, bool):
        return "예" if value else "아니요"
    if isinstance(value, list):
        return " · ".join(text(v) for v in value) or "없음"
    value = " ".join(str(value).split())
    return re.sub(r"([\\*_{}\[\]()#+!|~\x60])", r"\\\1", html.escape(value, quote=False))


def links(ids):
    return " · ".join(f"[{key}]({PAGES[key[0]]}.md#item-{key.encode().hex()})" for key in ids) or "없음"


def table(rows, headings=("항목", "내용")):
    lines = [" | ".join(headings), " | ".join(["---"]*len(headings))]
    return "\n".join(lines + [" | ".join(row) for row in rows]) if rows else "등록된 항목이 없습니다."


def describe(row):
    key = row["id"]
    yield f'<a id="item-{key.encode().hex()}"></a>'
    yield "## " + key
    yield text(row["text"])
    fields = [(label, links(row[k])) for k, label in (
        ("refs", "참조 대상"), ("dependents", "후속 항목"), ("tests", "연결 시험")) if row[k]]
    details = dict(row["details"], **row)
    for k in ("status", "recorded", "effective", "source", "need", "level", "case", "owner", "due",
              "target", "env", "basis", "component", "deep", "cause", "effect", "control", "open",
              "residual", "reviews"):
        if k in details and details[k] not in ("", [], None):
            fields.append((LABELS[k], text(details[k])))
    for output, status in row.get("outputs", {}).items():
        fields.append(("산출물 " + text(output), text(status)))
    for link in row["external"]:
        fields.append((link["kind"] + " 참조", text(link["external"])))
    if row.get("reasons"):
        fields.append(("판정 사유", text(row["reasons"])))
    if "behavior" in row:
        b = row["behavior"]
        obs = row.get("observation") or {}
        fields.extend([("관측 순서", " → ".join(map(text, b["steps"]))),
                       ("금지 동작", text(b["forbid"])), ("대조 결함", text(b["fault"])),
                       ("사건 목록 완전 일치 요구", text(b.get("exact", False)))])
        for attr, label in (("status", "행동 대조"), ("reason", "대조 근거"),
                            ("run", "정상 실행 ID"), ("controlRun", "결함 실행 ID")):
            if obs.get(attr):
                fields.append((label, text(obs[attr])))
    if fields:
        yield table(fields)


def audit(result):
    gate = result["gate"]
    yield "## " + STAGES[gate["stage"]] + (" 통과" if gate["passed"] else " 보류")
    yield "저장 자료를 대조했습니다. 시험 실행과 작업 승인, 인증 판정은 별도입니다."
    if gate["task"]:
        yield "대상 작업　" + links([gate["task"]])
    if gate["reasons"]:
        yield "\n".join("- " + text(r) for r in gate["reasons"])
    yield "## 기록과 근거"
    yield table([(label, text(result[key])) for key, label in (
        ("target", "대상"), ("example", "예제"), ("acceptance", "인수"),
        ("recordSHA256", "설계 지문"), ("basis", "기준 지문"))])
    yield "## 역할별 문서"
    yield "\n".join(f"- [{title}]({page}.md) · {sum(k[0] in kinds for k in result['trace'])}개"
                    for page, title, kinds in SECTIONS)
    yield "[전체 추적 자료와 판정 상세](trace.json)"
    if result["reviews"]:
        yield "## 분야와 프로젝트 검토"
        yield table([(text(r["id"]), text(r["question"]), text(r["required"]), text(r["status"]),
                      links(r.get("refs", r.get("requiredRefs", []))), text(r.get("source", "미확인")))
                     for r in result["reviews"]], ("항목", "질문", "필수", "결과", "연결", "근거"))
    coverage = result["coverage"]
    if coverage["targets"]:
        yield "## 구조 커버리지"
        rows = []
        for path, target in coverage["targets"].items():
            for metric, label in (("lines", "행"), ("branches", "분기")):
                if metric in target:
                    counts = coverage["files"].get(path, {}).get(metric)
                    rows.append((text(path), links([target["component"]]), label, str(target[metric])+"%",
                                 "%s/%s" % tuple(counts) if counts else "미확인"))
        yield table(rows, ("파일", "구성요소", "구분", "기준", "실행 수/전체"))
    for key, label in (("changed", "직접 변경"), ("affected", "영향 범위"), ("removed", "삭제")):
        if result["impact"].get(key):
            yield " **" + label + "**　" + text(result["impact"][key])
    if result["diagnostics"]:
        yield "## 진단"
        yield "\n".join("- " + text(d) for d in result["diagnostics"])
    if result["candidates"]:
        yield "## 기존 설계의 다음 후보"
        yield table([(links([c["id"]]), text(c["action"]), text(c["reason"])) for c in result["candidates"]],
                    ("작업", "할 일", "선정 근거"))


def write(folder, result):
    folder.mkdir(mode=0o700)
    header = " · ".join(text(result[k]) for k in ("project", "revision", "environment"))
    notice = "생성 시점의 사본입니다. 변경은 원래 설계와 근거에 반영한 뒤 다시 생성하세요."
    for page, title, kinds in SECTIONS:
        entries = ["# " + title, header, "[검토 결과](audit.md)", notice]
        rows = [row for key, row in result["trace"].items() if key[0] in kinds]
        for row in rows:
            entries.extend(describe(row))
        if not rows:
            entries.append("등록된 항목이 없습니다.")
        (folder/(page+".md")).write_text("\n\n".join(entries)+"\n", encoding="utf-8")
    index = ["# 단계별 검토 결과", header, notice, *audit(result)]
    (folder/"audit.md").write_text("\n\n".join(index)+"\n", encoding="utf-8")
    (folder/"trace.json").write_text(json.dumps(result, indent=2, ensure_ascii=False,
                                               allow_nan=False)+"\n", encoding="utf-8")

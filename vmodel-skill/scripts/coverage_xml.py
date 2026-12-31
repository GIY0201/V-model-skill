# SPDX-License-Identifier: MPL-2.0
"""Read mapped Cobertura lines and branches without guessing a source path."""
import hashlib
import re
from xml.etree import ElementTree as ET

LIMIT = 8 * 1024 * 1024


def check(ok, message):
    if not ok:
        raise ValueError("Cobertura · " + message)


def validate(policy, items):
    if "coverage" not in policy:
        return
    mapping = policy["coverage"]
    check(isinstance(mapping, dict) and mapping, "대상 파일 필요")
    for path, row in mapping.items():
        check(path and path.strip() == path and not re.search(r"[:\\\x00-\x1f]", path)
              and not set(path.split("/")) & {"", ".", ".."}, "정확한 상대 경로 필요")
        check(isinstance(row, dict) and {"component", "lines"} <= row.keys()
              <= {"component", "lines", "branches"}, "매핑 필드 오류")
        key = row["component"]
        check(key in items and key.startswith("D-"), "구성요소 D 연결 필요")
        for kind in row.keys() - {"component"}:
            check(type(row[kind]) is int and 1 <= row[kind] <= 100, kind + " 기준은 정수 1~100")


def counts(node):
    seen = set()
    hits = taken = branches = 0
    check(len(node.findall("lines")) == 1, "파일별 lines 한 개 필요")
    for line in node.findall("lines/line"):
        for attr in ("number", "hits"):
            check(re.fullmatch("[0-9]{1,18}", line.get(attr, "")), attr + " 오류")
        number = int(line.get("number"))
        check(number > 0 and number not in seen, "행 번호 중복 또는 범위 오류")
        seen.add(number)
        hit = int(line.get("hits")) > 0
        hits += hit
        flag = line.get("branch", "false").lower()
        check(flag in ("true", "false"), "분기 표시 오류")
        if flag == "true":
            match = re.fullmatch(r"([0-9]{1,3})(?:\.\d+)?%\s*\(([0-9]{1,9})/([0-9]{1,9})\)",
                                 line.get("condition-coverage", ""))
            check(match, "분기별 실행 수와 전체 수 필요")
            pct, n, total = map(int, match.groups())
            check(0 <= n <= total and total > 0 and (hit or not n)
                  and pct <= 100 and abs(n*100 - total*pct) < total, "분기 수 불일치")
            taken += n
            branches += total
        else:
            check("condition-coverage" not in line.attrib and line.find("conditions") is None,
                  "분기 표시 누락")
    return {"lines": [hits, len(seen)], "branches": [taken, branches]}


def compare(policy, receipt, path, stage, reasons):
    mapping = policy.get("coverage", {})
    required = bool(mapping) and stage in ("integration", "complete")
    result = dict(required=required, targets=mapping, files={}, status="pending" if mapping else "off")
    proof = receipt.get("coverage")
    if "coverage" in receipt:
        check(mapping and isinstance(proof, dict) and set(proof) == {"run", "sha256"}
              and isinstance(proof["run"], str) and proof["run"].strip()
              and re.fullmatch("[a-f0-9]{64}", proof["sha256"]), "실행 ID와 지문 필요")
    if not path:
        if required or proof:
            reasons.append("Cobertura XML 필요")
        return result
    check(mapping, "커버리지 정책 필요")
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    check(len(data) <= LIMIT, "8 MiB 초과")
    xml = data.decode("utf-8-sig")
    check("\x00" not in xml and not re.search(r"<!\s*(DOCTYPE|ENTITY)", xml, re.I), "DTD·엔티티 금지")
    root = ET.fromstring(xml)
    check(root.tag == "coverage", "coverage 루트 필요")
    digest = hashlib.sha256(data).hexdigest()
    result.update(sha256=digest, run=proof["run"] if proof else None)
    failed = []
    if not proof or proof["sha256"] != digest:
        failed.append("Cobertura 실행 근거와 파일 지문 대조 필요")
    for node in root.findall("packages/package/classes/class"):
        key = node.get("filename")
        if key not in mapping:
            continue
        check(key not in result["files"], "대상 파일 중복")
        result["files"][key] = counts(node)
    for key, limits in mapping.items():
        if key not in result["files"]:
            failed.append(key + " · 경로 일치 자료 없음")
            continue
        for metric in sorted(limits.keys() - {"component"}):
            value, total = result["files"][key][metric]
            if not total or value * 100 < total * limits[metric]:
                failed.append(f"{key} · {metric} {value}/{total} · {limits[metric]}% 기준 미충족")
    result["status"] = "held" if failed else "matched"
    reasons.extend(failed)
    return result

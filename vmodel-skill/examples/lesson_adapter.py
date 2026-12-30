# SPDX-License-Identifier: MPL-2.0
"""Run only the bundled console lesson and its two local fault copies."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BODY = "1기압에서 순수한 물은 섭씨 0도에서 업니다."
QUESTION = "질문: 물이 어는 온도는?"
EXPLANATION = "설명: " + BODY
ORDER = '    print("설명: " + body)\n    print("' + QUESTION + '")'
CASES = {
    "V-order": (BODY, [EXPLANATION, QUESTION], [QUESTION, EXPLANATION],
                ORDER, "\n".join(reversed(ORDER.splitlines())), "질문과 설명 순서 교환"),
    "V-empty": ("", ["본문이 없습니다."], ["본문이 없습니다.", "설명: ", QUESTION],
                "        return\n", "", "빈 본문에서 종료하는 조건 제거"),
}


def observe(source, folder, label, body):
    file = folder / (label + ".py")
    file.write_bytes(source.encode())
    p = subprocess.run([sys.executable, "-IB", str(file), body], cwd=folder,
                       capture_output=True, timeout=5, check=True,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    lines = p.stdout.decode().splitlines()
    print(json.dumps({"trial": label, "body": body, "lines": lines}, ensure_ascii=True))
    events = []
    for line in lines:
        if line == EXPLANATION:
            events.append("explanation")
        elif line == QUESTION:
            if not body:
                events.append("emptyQuiz")
            elif "explanation" not in events:
                events.append("earlyQuiz")
            events.append("question")
        elif line == "본문이 없습니다.":
            events.append("noBody")
    return events, lines


def collect(request, source):
    rows = {}
    if set(request["cases"]) != set(CASES):
        raise ValueError("이 어댑터는 수업 예제의 두 사례만 검사합니다")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for key, (body, expected, negative, original, altered, change) in CASES.items():
            if source.count(original) != 1:
                raise ValueError("주입할 조건을 찾을 수 없습니다")
            mutant = source.replace(original, altered)
            wrong, bad_lines = observe(mutant, folder, key + "-fault", body)
            events, lines = observe(source, folder, key + "-normal", body)
            fault = "earlyQuiz" if body else "emptyQuiz"
            detected = bad_lines == negative and fault in wrong and bad_lines != expected
            contract = request["cases"][key]["contract"]
            rows[key] = dict(
                contract=contract, boundary="console", observed=" / ".join(lines),
                status="pass" if lines == expected else "fail", events=events,
                control=dict(run=request["run"] + "/fault-" + key, contract=contract,
                             status="fail" if detected else "pass", change=change,
                             events=wrong, detected=fault if detected else ""),
            )
    return rows


if __name__ == "__main__":
    request = json.loads(Path(os.environ["VMODEL_REQUEST"]).read_text(encoding="utf8"))
    pinned = json.loads((HERE / "lesson.facts.json").read_text(encoding="utf8"))
    source = (HERE / "lesson.py").read_bytes()
    if (hashlib.sha256(source).hexdigest() != pinned["target"] or
            {k: v["contract"] for k, v in request["cases"].items()} !=
            {k: v["contract"] for k, v in pinned["checks"].items()}):
        raise ValueError("예제의 대상 또는 검증 기준이 변경됐습니다")
    rows = collect(request, source.decode("utf8").replace("\r\n", "\n"))
    with Path(os.environ["VMODEL_RESULT"]).open("x", encoding="utf8") as f:
        json.dump(dict(run=request["run"], cases=rows), f, ensure_ascii=False)

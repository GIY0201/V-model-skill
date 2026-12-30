# SPDX-License-Identifier: MPL-2.0
"""Execute only a caller-supplied trusted test adapter. A receipt is not a sandbox."""

import hashlib
import json
import os
import secrets
import subprocess
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inputs(args):
    files = [args.record, args.facts, args.previous, *args.junit, *args.watch]
    return {str(path): digest(path) for path in sorted({p for p in files if p})}


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def inspect(core, doc, request, response, receipt):
    require = core.require
    core.fields(response, ("run", "cases"), "실행 결과")
    require(response.get("run") == request["run"], "이번 실행 ID 불일치")
    actual = response.get("cases")
    require(
        isinstance(actual, dict) and actual.keys() == request["cases"].keys(),
        "실행 사례 누락 또는 추가",
    )
    for key, expected in request["cases"].items():
        case = actual[key]
        core.fields(
            case,
            ("contract", "events", "control", "boundary", "observed", "status"),
            key,
        )
        require(case.get("contract") == expected["contract"], key + " 검증 기준 불일치")
        require(case.get("status") == "pass", key + " 실행 미통과")
        require(
            all(core.known(case.get(k)) for k in ("boundary", "observed")),
            key + " 관측 위치·내용 필요",
        )
        ctrl = case.get("control")
        require(
            isinstance(ctrl, dict) and ctrl.get("status") == "fail",
            key + " 결함 대조 미검출",
        )
        require(
            core.known(ctrl.get("run"))
            and ctrl["run"].startswith(request["run"] + "/")
            and len(ctrl["run"]) > len(request["run"]) + 1,
            key + " 과거 결함 실행 또는 잘못된 ID",
        )
        sample = dict(
            case,
            run=request["run"],
            control={k: v for k, v in ctrl.items() if k != "status"},
        )
        row = core.assurance.pair(
            core, key, doc["assurance"]["cases"][key], sample, expected
        )
        receipt["cases"][key] = dict(
            row, mode="run", boundary=case["boundary"], observed=case["observed"]
        )
        require(row["status"] == "verified", key + " " + row["reason"])


def execute(core, args, doc, report, before):
    prior = report["verification"]
    plan = doc.get("assurance", {}).get("cases", {})
    evaluated = report.get("assurance", {}).get("cases", {})
    blocked = [
        key
        for key, row in report["work"].items()
        if row["status"] == "차단"
        and any(key in doc["items"][v]["refs"] or v in row["tests"] for v in plan)
    ]
    if (
        not plan
        or evaluated.keys() != plan.keys()
        or prior["reviewRequired"]
        or blocked
        or report["context"]["degraded"]
    ):
        core.assurance.block(
            report, "실행 보류 · 검증 계획·변경·작업 범위 확인 " + ", ".join(blocked)
        )
        return
    out = args.run_dir.absolute()
    out.mkdir(mode=0o700, exist_ok=False)
    token = secrets.token_hex(20)
    request = dict(
        run=token,
        cases={
            key: {k: row[k] for k in ("case", "owner", "contract")}
            for key, row in evaluated.items()
        },
    )
    req = out / "request.json"
    result = out / "result.json"
    save(req, request)
    receipt = dict(
        prior,
        mode="run",
        run=token,
        started=now(),
        inputs=before,
        passed=False,
        exit=None,
        cases={},
        commandDigest=hashlib.sha256(json.dumps(args.run).encode()).hexdigest(),
    )
    report["verification"] = receipt
    try:
        core.require(before == inputs(args), "착수 전 입력 변경")
        with (
            (out / "stdout.log").open("xb") as stdout,
            (out / "stderr.log").open("xb") as stderr,
        ):
            p = subprocess.Popen(
                args.run,
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                env=dict(
                    os.environ, VMODEL_REQUEST=str(req), VMODEL_RESULT=str(result)
                ),
            )
            receipt["executed"] = True
            report["completion"]["evidenceMode"] = "run"
            try:
                receipt["exit"] = p.wait(timeout=300)
            except BaseException:
                p.kill()
                p.wait()
                raise
        core.require(receipt["exit"] == 0, "명령 실패")
        core.require(before == inputs(args), "실행 중 입력 또는 시험 변경")
        core.require(
            result.is_file() and not result.is_symlink(), "실행 결과 파일 없음"
        )
        data = json.loads(
            result.read_text(encoding="utf8"), object_pairs_hook=core.unique
        )
        inspect(core, doc, request, data, receipt)
        receipt["passed"] = True
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        subprocess.TimeoutExpired,
    ) as exc:
        receipt["reason"] = (
            "명령 시간 초과" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
        )
        core.assurance.block(report, "행동 시험 미충족 · " + receipt["reason"])
    receipt["finished"] = now()
    receipt["files"] = {
        p.name: digest(p)
        for p in (req, result, out / "stdout.log", out / "stderr.log")
        if p.is_file() and not p.is_symlink()
    }
    save(out / "summary.json", receipt)

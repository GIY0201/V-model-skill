# SPDX-License-Identifier: MPL-2.0
"""Behavioral checks against a trusted runner's event sequences. No shell or free-text inference."""


def policy(core, doc, facts):
    """Validate obligations before looking at verdicts. Never infer a hold from a skipped test."""
    items = doc["items"]
    require, known, fields = core.require, core.known, core.fields
    spec = doc.get("assurance", {})
    fields(spec, ("cases", "holds"), "assurance")
    cases, holds = spec.get("cases", {}), spec.get("holds", {})
    tools, checks = facts.get("toolBlocks", {}), facts.get("checks", {})
    for group in (cases, holds, tools, checks):
        require(isinstance(group, dict), "검증·보류·관측은 ID별 객체 필요")
    require(not (set(checks) - set(cases)), "설계 밖 검증 관측")
    result = dict(enabled="assurance" in doc, cases={}, holds=holds, tools=tools)
    for key, reason in holds.items():
        require(
            key in items and key.startswith("M-") and known(reason),
            key + " 사용자 보류 출처 필요",
        )
    for key, tool in tools.items():
        require(key in items and key.startswith("M-"), key + " 도구 차단 작업 불명")
        keys = ("tool", "reason", "recovery", "next")
        fields(tool, keys, key)
        require(
            all(known(tool.get(k)) for k in keys),
            key + " 도구·원인·복구 시도·다음 조치 필요",
        )

    if not result["enabled"]:
        return result
    pending = {k for k in items if k.startswith(("R-", "G-"))}
    names = set()
    for key, spec in cases.items():
        fields(spec, ("owner", "case", "steps", "forbid", "fault", "boundary", "exact"), key)
        require(isinstance(spec.get("exact", False), bool), key + " exact는 true 또는 false 필요")
        require(
            "boundary" not in spec or known(spec["boundary"]), key + " 관측 위치 필요"
        )
        owner, name = spec.get("owner"), spec.get("case")
        item = items.get(key, {})
        require(
            key.startswith("V-") and item and item.get("need") != "optional",
            key + " 필수 시험 필요",
        )
        require(
            known(owner)
            and owner.startswith(("G-", "R-"))
            and owner in items
            and owner in item.get("refs", [])
            and item.get("level") == ("use" if owner[0] == "G" else "system"),
            key + " 목적·요구와 검증 수준 불일치",
        )
        require(
            known(name)
            and name.count("#") == 1
            and all(map(known, name.split("#")))
            and name not in names
            and name == item.get("case", name),
            key + " 사례 식별 불일치 또는 중복",
        )
        names.add(name)
        steps, forbid = spec.get("steps"), spec.get("forbid")
        for seq in (steps, forbid):
            require(
                isinstance(seq, list)
                and seq
                and all(map(known, seq))
                and len(set(seq)) == len(seq),
                key + " 확인 순서·금지 사건은 중복 없는 목록 필요",
            )
        require(
            not set(steps).intersection(forbid) and spec.get("fault") in forbid,
            key + " 대조 결함 정의 오류",
        )
        pending.discard(owner)
    require(not pending, "행동 검증 누락 " + ", ".join(sorted(pending)) +
            " · 각 목적·요구에 연결된 필수 V를 assurance.cases에 추가하세요. references/assurance.md")
    require(cases, "행동 검증 없음")
    return result


def stops(result):
    for task, source in result["holds"].items():
        yield task, "사용자 보류 · " + source
    for task, row in result["tools"].items():
        yield (
            task,
            "도구 차단 · {tool} · {reason} · 복구 시도 {recovery} · 다음 조치 {next}".format(
                **row
            ),
        )


def judge(core, doc, facts, key, expected, binding, source, run):
    spec = doc["assurance"]["cases"][key]
    item = doc["items"][key]
    contract = core.digest(
        [
            doc["project"],
            doc["target"],
            key,
            item,
            doc["items"][spec["owner"]],
            expected,
            binding,
            spec,
        ]
    )
    row = dict(contract=contract, case=spec["case"], owner=spec["owner"])

    def outcome(status, message):
        return dict(row, status=status, reason=message)

    sample = facts.get("checks", {}).get(key)
    if not sample or facts.get("reviewed") is not True:
        return outcome("missing", "검토된 정상·결함 대조 원자료 필요")
    core.fields(
        sample, ("source", "run", "contract", "events", "control", "boundary"), key
    )
    if (
        sample.get("contract") != contract
        or not core.known(source)
        or sample.get("source") != source
        or not core.known(sample.get("run"))
        or (run and run != sample["run"])
    ):
        return outcome("mismatch", "설계·대상·관측 출처·실행 ID 불일치")
    return pair(core, key, spec, sample, row)


def pair(core, key, spec, sample, row):
    """Use the same order and fault rules in replay and fresh observations."""
    row = dict(row)
    contract = row["contract"]

    def outcome(status, message):
        return dict(row, status=status, reason=message)

    if "boundary" in spec:
        if spec["boundary"] != sample.get("boundary"):
            return outcome("mismatch", "계획한 관측 위치와 불일치")
        row["boundary"] = spec["boundary"]
    events = sample.get("events")
    if not isinstance(events, list) or not events or not all(map(core.known, events)):
        return outcome("missing", "정상 동작 관측 없음")
    row["run"] = sample["run"]
    # First occurrences matter. A second, properly ordered attempt cannot hide an early action.
    first = {}
    for index, event in enumerate(events):
        if event in spec["forbid"]:
            return outcome("violation", "금지 동작 관측 · " + event)
        first.setdefault(event, index)
    previous = -1
    for event in spec["steps"]:
        if event not in first:
            return outcome("missing", "필수 동작 미확인 · " + event)
        if first[event] <= previous:
            return outcome("violation", "순서 위반 · " + event)
        previous = first[event]
    if spec.get("exact") and events != spec["steps"]:
        return outcome("violation", "예정한 사건 목록과 불일치 · 추가 또는 반복 동작 관측")
    ctrl = sample.get("control")
    if not ctrl:
        return outcome("missing", "결함 대조 누락")
    core.fields(
        ctrl, ("run", "change", "events", "contract", "detected"), key + " 대조"
    )
    if (
        not core.known(ctrl.get("run"))
        or ctrl["run"] == sample["run"]
        or not core.known(ctrl.get("change"))
    ):
        return outcome("mismatch", "별도 결함 실행과 변경 내역 필요")
    if ctrl.get("contract") != contract:
        return outcome("mismatch", "다른 기준 또는 사례의 결함 대조")
    wrong = ctrl.get("events")
    if not isinstance(wrong, list) or not wrong or not all(map(core.known, wrong)):
        return outcome("missing", "결함 실행 관측 없음")
    row["controlRun"] = ctrl["run"]
    # Crashes, timeouts or unrelated failures do not witness the specified fault.
    if spec["fault"] not in wrong or ctrl.get("detected") != spec["fault"]:
        return outcome("survived", "지정한 결함을 검출하지 못함 · " + spec["fault"])
    message = "사건 목록·횟수와 지정 결함 대조 확인" if spec.get("exact") else "순서와 지정 결함 대조 확인"
    return outcome("verified", message)


def weakened(old, doc):
    prior = (old or {}).get("assurance", {}).get("cases", {})
    current = doc.get("assurance", {}).get("cases", {})
    review = []
    for key, before in prior.items():
        after = current.get(key, {})
        remaining = iter(after.get("steps", []))
        if (
            any(before[k] != after.get(k) for k in ("case", "owner", "fault"))
            or ("boundary" in before and before["boundary"] != after.get("boundary"))
            or (before.get("exact") and
                (not after.get("exact") or before["steps"] != after.get("steps")))
            or not set(before["forbid"]).issubset(after.get("forbid", []))
            or not all(event in remaining for event in before["steps"])
        ):
            review.append(key)
    return sorted(review)


def block(result, reason, requested=True):
    result["completion"]["complete"] = False
    result["completion"]["reasons"].append(reason)
    result["diagnostics"].append(reason)
    if requested and not result["errors"]:
        result["errors"].append(reason)

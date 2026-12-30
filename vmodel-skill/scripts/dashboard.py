#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Render a read-only V-model project. Python 3.9+, no third-party dependencies."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shlex
from socketserver import TCPServer
import sys
import webbrowser

HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("checker", HERE.with_name("check_design.py"))
core = importlib.util.module_from_spec(spec)
_previous = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    spec.loader.exec_module(core)
finally:
    sys.dont_write_bytecode = _previous
require = core.require
TEMPLATE = HERE.parents[1] / "assets" / "dashboard.html"
records = core.reader.records
structure = core.reader.structure
scenarios = core.reader.scenarios


def diagram_text(raw):
    """Read optional display copy without changing the design or its evidence."""
    headers = {
        ("구성도 대상", "쉬운 이름", "하는 일"): "nodes",
        ("연결 원문", "쉬운 표현"): "links",
        ("구성도 용어", "뜻"): "terms",
    }
    copy = dict(nodes={}, links={}, terms={})
    table = None
    for n, line in core.reader.prose(raw):
        if not line.startswith("|"):
            table = None
            continue
        cells = core.reader.cell_list(line)
        if tuple(cells) in headers:
            table = headers[tuple(cells)]
            width = len(cells)
            continue
        if not table or all(re.fullmatch(r":?-+:?", c) for c in cells):
            continue
        require(len(cells) == width and all(map(core.known, cells)), f"{n}행 구성도 설명 확인")
        key, value = cells[:2]
        if table == "nodes":
            key = "root" if key == "전체" else key
            require(key == "root" or key.startswith(("N-", "D-", "@")), f"{n}행 구성도 대상 확인")
            value = dict(name=value, purpose=cells[2])
        require(key not in copy[table], f"{n}행 구성도 설명 중복")
        copy[table][key] = value
    return copy


def snapshot(path, facts=None, *, partial=False):
    try:
        doc, raw, _ = core.read_record(path)
    except ValueError:
        raw = path.read_bytes().decode("utf-8-sig")
        if "```vmodel" in raw or "```project-state" in raw:
            raise
        doc = dict(project="일반 문서 · 설계 연결 필요", rev="미정", target="미정", env="미정", items={})
    report = core.compare(path, doc, raw, facts_path=facts, strict=not partial)
    items = doc["items"]
    summary = {
        k: dict(
            text=v.get("text", k),
            refs=v.get("refs", []),
            component=v.get("component", False),
            level=v.get("level", ""),
        )
        for k, v in items.items()
    }
    # The browser only unions per-selection IDs. No second dependency traversal.
    candidates = {}
    for k in items:
        if k.startswith(("D-", "I-")):
            impact = core.engine.paths(doc, None, [k], core.impact)
            candidates[k] = {
                field: impact[field] for field in ("direct", "indirect", "affected", "context", "paths")
            }
    data = {
        k: report[k]
        for k in (
            "context",
            "counts",
            "groups",
            "links",
            "features",
            "work",
            "next",
            "risks",
            "acceptance",
            "completion",
            "verification",
            "verdicts",
            "errors",
            "diagnostics",
            "conditions",
            "unreviewedClosures",
            "reviewCandidates",
            "drift",
            "forecast",
        )
    }
    try:
        diagram = diagram_text(raw)
    except ValueError as error:
        # Invalid captions must never affect the checker or hide the project.
        diagram = dict(nodes={}, links={}, terms={}, warning=str(error))
    return dict(
        data,
        behavior={k: {name: row[name] for name in ("status", "reason", "mode")}
                  for k, row in report.get("assurance", {}).get("cases", {}).items()},
        diagram=diagram,
        project=doc["project"],
        rev=doc["rev"],
        target=doc["target"],
        env=doc["env"],
        items=summary,
        candidates=candidates,
        digest=report["context"]["digest"][:12],
        readAt=report["context"]["checkedAt"],
    )


def render(data):
    template = TEMPLATE.read_text(encoding="utf-8")
    require(template.count("__VMODEL_SNAPSHOT__") == 1, "현황판 템플릿 확인")
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    return template.replace("__VMODEL_SNAPSHOT__", payload).encode()


def server(record, facts=None):
    """Serve exactly one rendered document on an unguessable loopback URL."""
    route = "/" + secrets.token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != route or self.headers.get("Host") != self.server.address:
                self.send_error(404)
                return
            try:
                data = snapshot(record, facts, partial=True)
                data["live"] = True
                body = render(data)
            except (
                OSError,
                ValueError,
                TypeError,
                RecursionError,
                KeyError,
                AttributeError,
                IndexError,
            ) as error:
                body = (
                    "기록을 다시 읽지 못했습니다. 저장 상태와 형식을 확인하세요.\n"
                    + (
                        "파일 위치와 읽기 권한 확인"
                        if isinstance(error, OSError)
                        else "설계와 원자료 형식 확인"
                    )
                ).encode()
                code, mime = 422, "text/plain"
            else:
                degraded = data["context"].get("degraded") or any(
                    s.startswith(("불완전", "읽기 제한")) for s in data["diagnostics"]
                )
                code, mime = (422 if degraded else 200), "text/html"
            self.send_response(code)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; font-src data:; img-src data:; frame-ancestors 'none'; "
                "base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                # A browser may cancel a previous refresh before reading all of the HTML.
                self.close_connection = True

    class LoopbackServer(ThreadingHTTPServer):
        def server_bind(self):
            # The server only ever advertises its numeric loopback address.
            # HTTPServer.server_bind would wait for an unnecessary reverse DNS lookup.
            TCPServer.server_bind(self)
            self.server_name, self.server_port = self.server_address[:2]

    listener = LoopbackServer(("127.0.0.1", 0), Handler)
    listener.address = "127.0.0.1:" + str(listener.server_port)
    listener.url = "http://" + listener.address + route
    return listener


def launcher(record, windows, facts=None):
    args = [sys.executable, "-I", str(HERE), "--serve"]
    if facts is not None:
        source = facts.resolve(strict=True)
        # Resolve project-local evidence beside the record even after the project moves.
        if record.parent in source.parents:
            source = Path(".") / source.relative_to(record.parent)
            args.append("--facts=" + str(source))
        else:
            args.extend(["--facts", str(source)])
    args.extend(["--", record.name])
    require(not any("\n" in a or "\r" in a for a in args), "실행 경로에 줄바꿈 사용 불가")
    if windows:
        require(all('"' not in a for a in args), "실행 경로에 큰따옴표 사용 불가")
        cmd = " ".join('"' + a.replace("%", "%%") + '"' for a in args)
        return (
            "@echo off\r\nsetlocal DisableDelayedExpansion\r\nchcp 65001 >nul\r\n"
            'cd /d "%~dp0" || exit /b 1\r\n' + cmd + "\r\nif errorlevel 1 pause\r\n"
        )
    return '#!/bin/sh\ncd -P "$(dirname "$0")" || exit 1\nexec ' + shlex.join(args) + "\n"


def main():
    parser = argparse.ArgumentParser(description="V모델 프로젝트 현황판 · 읽기 전용")
    parser.add_argument("record", type=Path, nargs="?", default=Path("design.md"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--json", action="store_true", help="그림 선택과 검증 연결 확인")
    group.add_argument("--output", "-o", type=Path, help="새 독립 HTML 파일")
    group.add_argument("--serve", action="store_true", help="현재 기록을 새로고침마다 다시 읽기")
    group.add_argument("--launcher", action="store_true", help="기록 옆에 운영체제용 실행 파일 한 개 만들기")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--facts", type=Path)
    args = parser.parse_args()
    try:
        record = args.record.resolve(strict=True)
        data = snapshot(record, args.facts, partial=args.serve or args.json)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
        elif args.serve:
            with server(record, args.facts) as listener:
                print(listener.url, flush=True)
                print("종료하려면 Ctrl+C를 누르세요.", file=sys.stderr)
                if not args.no_browser and not os.getenv("VMODEL_NO_BROWSER"):
                    webbrowser.open(listener.url)
                try:
                    listener.serve_forever()
                except KeyboardInterrupt:
                    pass
        elif args.launcher:
            ext = ".bat" if os.name == "nt" else ".command" if sys.platform == "darwin" else ".sh"
            output = record.with_name("VModel" + ext)
            content = launcher(record, os.name == "nt", args.facts).encode()
            with output.open("xb") as f:
                f.write(content)
            if os.name != "nt":
                output.chmod(0o700)
            print(output)
        else:
            output = args.output or record.with_suffix(".dashboard.html")
            require(output.suffix.lower() in (".html", ".htm"), "HTML 파일명 필요")
            body = render(data)
            with output.open("xb") as f:
                f.write(body)
            print(output)
        return 0
    except FileExistsError:
        print(
            "기존 파일을 보존했습니다. 새 이름(-o project-2.html)을 주거나 기존 실행 파일을 열어 새로고침하세요.",
            file=sys.stderr,
        )
        return 2
    except (ValueError, TypeError, OSError, RecursionError, KeyError, AttributeError) as error:
        print(f"현황판 생성 보류 · {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    # Isolated Python on Windows ignores PYTHONIOENCODING. Pipes carry UTF-8 JSON and paths.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""샤시랩 배포 전 문법 자동 검사 (preflight).

저장소의 모든 .html 인라인 <script> 와 sw.js 를 **실행하지 않고 문법만** 검사한다.
- JavaScript 블록: `node --check` 로 파싱 (GitHub Actions 의 setup-node 런타임).
  로컬에 node 가 없으면 quickjs(new Function 컴파일)로 대체한다.
- application/ld+json · application/json · importmap 블록: json.loads 로 검증.
- 오류가 있으면 `파일:줄 (스크립트 시작 줄)` 형식으로 출력하고 종료 코드 1로 끝난다.

배경: 2026-12-27 커밋에서 index.html 5334행의 따옴표 하나가 어긋나
약 6.7일간 홈 전체 탭·버튼·검색 스크립트가 먹통이었다. 같은 사고를 배포 전에 막는다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.S | re.I)
TYPE_RE = re.compile(r"""type\s*=\s*["']?([^"'\s>]+)""", re.I)

JS_TYPES = {"", "text/javascript", "application/javascript", "text/ecmascript", "module"}
JSON_TYPES = {"application/ld+json", "application/json", "importmap"}
SKIP_DIRS = {".git", "node_modules", "__pycache__"}


def walk_html():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.lower().endswith((".html", ".htm")):
                yield Path(dirpath) / name


def extract_scripts(html: str):
    """(type, body, body_start_line) 목록. body_start_line 은 HTML 기준 1부터."""
    out = []
    for m in SCRIPT_RE.finditer(html):
        attrs, body = m.group(1), m.group(2)
        tm = TYPE_RE.search(attrs)
        typ = tm.group(1).strip().lower() if tm else ""
        line = html.count("\n", 0, m.start(2)) + 1
        out.append((typ, body, line))
    return out


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


# ---------- JavaScript 문법 검사 엔진 ----------

def node_available() -> bool:
    return shutil.which("node") is not None


def node_check(code: str, module: bool) -> tuple[int | None, str]:
    """node --check 로 파싱만 한다. (스크립트 내 줄 번호, 메시지). 통과면 (None, "")."""
    suffix = ".mjs" if module else ".cjs"
    with tempfile.TemporaryDirectory(prefix="chassislab-preflight-") as td:
        f = Path(td) / ("snippet" + suffix)
        f.write_text(code, encoding="utf-8")
        p = subprocess.run(
            ["node", "--check", str(f)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if p.returncode == 0:
            return None, ""
        err = (p.stderr or p.stdout or "").strip()
        lines = err.splitlines()
        ln = None
        # 첫 줄 형태: /tmp/.../snippet.cjs:12
        m = re.match(r"^.+?:(\d+)$", lines[0].strip()) if lines else None
        if m:
            ln = int(m.group(1))
        msg = next((s.strip() for s in lines if "SyntaxError" in s or "Error" in s), lines[-1] if lines else "unknown error")
        if not msg:
            msg = err[:300]
        return ln, msg


class QuickJsChecker:
    """node 가 없는 로컬 환경용 대체 검사기 (파싱만: new Function 으로 컴파일)."""

    def __init__(self):
        import quickjs  # type: ignore

        ctx = quickjs.Context()
        self._compile = ctx.eval(
            "(src) => { try { new Function(src); return null; } "
            "catch (e) { return (e.stack || '') + '||' + String(e); } }"
        )
        try:
            import esprima  # type: ignore
            self._esprima = esprima
        except Exception:  # noqa: BLE001
            self._esprima = None

    def check(self, code: str, module: bool) -> tuple[int | None, str]:
        if module:
            # new Function 은 import/export 를 파싱하지 못한다. node --check 가 있을 때만 검사.
            return None, ""
        raw = self._compile(code)
        if not raw:
            return None, ""
        stack, _, msg = raw.partition("||")
        msg = msg.strip() or "SyntaxError"
        # quickjs new Function 오류는 줄 번호가 어긋날 수 있어 esprima 로 정확한 줄을 우선한다.
        if self._esprima is not None:
            try:
                self._esprima.parseScript(code)
            except Exception as e:  # noqa: BLE001
                ln = getattr(e, "lineNumber", None)
                return (ln if ln else None), (str(e) or msg)
        m = re.search(r"at <input>:(\d+)", stack)
        return (int(m.group(1)) if m else None), msg


class EsprimaChecker:
    """quickjs 도 없을 때 마지막 대체 (구문 지원이 좁아 참고용)."""

    def __init__(self):
        import esprima  # type: ignore

        self._esprima = esprima

    def check(self, code: str, module: bool) -> tuple[int | None, str]:
        if module:
            return None, ""
        try:
            self._esprima.parseScript(code, tolerant=False)
            return None, ""
        except Exception as e:  # noqa: BLE001
            ln = getattr(e, "lineNumber", None)
            return ln, str(e)


def make_checker():
    if node_available():
        return "node --check", lambda code, module: node_check(code, module)
    try:
        q = QuickJsChecker()
        return "quickjs (new Function)", q.check
    except Exception:  # noqa: BLE001
        pass
    try:
        e = EsprimaChecker()
        return "esprima", e.check
    except Exception:  # noqa: BLE001
        return None, None


# ---------- 메인 ----------

def main() -> int:
    engine_name, check_js = make_checker()
    if check_js is None:
        print("[preflight] JavaScript 검사기를 찾을 수 없습니다. node 를 설치하거나 quickjs 를 넣어 주세요.", file=sys.stderr)
        return 2

    js_jobs = []   # (relpath, start_line, idx, code, module)
    json_jobs = []  # (relpath, start_line, idx, body)
    skipped = 0
    errors = []

    for path in walk_html():
        try:
            html = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            html = path.read_text(encoding="utf-8", errors="replace")
        for i, (typ, body, line) in enumerate(extract_scripts(html), 1):
            if not body.strip():
                continue
            if typ in JSON_TYPES:
                json_jobs.append((rel(path), line, i, body))
            elif typ in JS_TYPES:
                js_jobs.append((rel(path), line, i, body, typ == "module"))
            else:
                skipped += 1

    for rp, line, i, body in json_jobs:
        try:
            json.loads(body)
        except Exception as e:  # noqa: BLE001
            errors.append(f"[JSON FAIL] {rp}:{line} (script #{i}): {e}")

    # sw.js
    sw = ROOT / "sw.js"
    if sw.exists():
        js_jobs.append(("sw.js", 1, 0, sw.read_text(encoding="utf-8"), False))

    def run(job):
        rp, line, i, code, module = job
        ln, msg = check_js(code, module)
        if ln is not None or msg:
            if ln is not None:
                abs_line = line + ln - 1
                where = f"{rp}:{abs_line} (script #{i} 시작 {line}행)"
            else:
                where = f"{rp}:{line} (script #{i})"
            return f"[JS FAIL] {where}: {msg[:300]}"
        return None

    if engine_name == "node --check":
        # node 프로세스는 병렬로 띄워 빠르게
        workers = min(8, (os.cpu_count() or 4))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(run, js_jobs))
    else:
        # quickjs/esprima 는 한 컨텍스트를 공유하므로 순서대로
        results = [run(j) for j in js_jobs]
    errors.extend(r for r in results if r)

    # 파일 순서대로 정렬해 출력
    errors.sort()
    for e in errors:
        print(e)

    print(
        f"preflight: engine={engine_name} | HTML 스크립트 {len(js_jobs)}개(sw.js 포함), "
        f"JSON 블록 {len(json_jobs)}개, 건너뜀 {skipped}개 | 오류 {len(errors)}건"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""샤시랩 자동 수집 2 : 정비소 210곳 · 부품 품번 데이터 점검

`index.html` 안에 들어 있는 `SHOPS`(정비소)와 `PARTS`(부품·품번) 데이터를 읽어
폐업·번호 변경·오탈자 의심 건과 보강 후보를 `data/workshops_review.json` 으로 리포트한다.
사람이 전화로 확인해야 할 목록만 추려 주는 것이 목적이다.

점검 항목
  정비소
    - 전화번호 자릿수·형식 이상 (예: 055-334-095 = 9자리)
    - 전화번호 없음 → 보강 후보
    - 같은 번호를 쓰는 다른 정비소 → 번호 변경·이전 의심
    - 같은 주소의 다른 정비소 → 한 단지 내 복수 업체인지 확인
    - 이름 중복
    - 권역 코드(r)와 지역/주소 불일치
    - 개인 휴대폰 번호(010) 노출 → 있으면 즉시 삭제 대상
  품번
    - 품번 없음 / 형식 이상 / 품번 중복 / 이름 중복

공공데이터 대조(선택)
  `--standard-csv` 로 '전국자동차정비업체표준데이터'(data.go.kr 배포 CSV)를 주면
    - 공공데이터에 없는 정비소 → 폐업·개명 의심
    - 공공데이터에는 있는데 앱에 없는 정비소 → 신규 추가 후보
  를 뽑는다. 파일이 없으면 이 단계는 건너뛰고 그 사실을 리포트에 남긴다.

사용 예
  python3 scripts/check_workshops.py
  python3 scripts/check_workshops.py --index index.html --out data/workshops_review.json
  python3 scripts/check_workshops.py --standard-csv data/standard_workshops.csv

종료 코드
  0 : 점검 완료(문제 건수와 무관)
  2 : index.html 에서 데이터를 찾지 못함
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REGION_PROVINCES = {
    "bg": ["부산", "경남", "울산"],
    "cap": ["서울", "경기", "인천"],
    "cc": ["대전", "세종", "충북", "충남"],
    "hn": ["광주", "전남", "전북"],
    "dg": ["대구", "경북"],
    "gw": ["강원", "제주"],
}

# 긴 시·도 이름을 짧은 이름으로 맞춘다(주소 표기가 섞여 있어서)
PROVINCE_ALIASES = {
    "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천",
    "광주광역시": "광주", "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종",
    "경기도": "경기", "강원특별자치도": "강원", "강원도": "강원", "충청북도": "충북",
    "충청남도": "충남", "전라북도": "전북", "전북특별자치도": "전북", "전라남도": "전남",
    "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주", "제주도": "제주",
}
MOBILE_RE = re.compile(r"\b01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}\b")


def norm_region_text(s: str) -> str:
    t = s or ""
    for long_name, short in PROVINCE_ALIASES.items():
        t = t.replace(long_name, short)
    return t


TEL_OK = [
    re.compile(r"^0\d{1,2}-\d{3,4}-\d{4}$"),        # 일반 유선
    re.compile(r"^1[5-9]\d{2}-\d{4}$"),             # 1588-0000 대표번호
    re.compile(r"^0\d{1,2}-\d{4}-\d{4}$"),          # 02-1234-5678
    re.compile(r"^0507-\d{4}-\d{4}$"),              # 평생번호
    re.compile(r"^050\d-\d{3,4}-\d{4}$"),
    re.compile(r"^080-\d{3,4}-\d{4}$"),             # 수신자부담
]


# ---------------------------------------------------------------- 추출
def extract_js_array(html: str, var_name: str):
    """index.html 의 `var NAME = [...];` 를 깊이 추적해 JSON 으로 파싱."""
    m = re.search(r"var\s+" + re.escape(var_name) + r"\s*=\s*\[", html)
    if not m:
        return None
    start = html.find("[", m.start())
    depth = 0
    in_str = False
    esc = False
    end = -1
    for i in range(start, len(html)):
        c = html[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end < 0:
        return None
    try:
        return json.loads(html[start : end + 1])
    except json.JSONDecodeError:
        return None


def norm_name(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", (s or "")).lower()


def norm_addr(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", (s or "")).lower()


def digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


# ---------------------------------------------------------------- 정비소 점검
def check_shops(shops: list[dict]) -> dict:
    out = {
        "tel_format_suspect": [],
        "missing_tel": [],
        "duplicate_tels": [],
        "duplicate_addresses": [],
        "duplicate_names": [],
        "region_mismatch": [],
        "personal_info": [],
        "empty_fields": [],
    }

    by_tel: dict[str, list[str]] = {}
    by_addr: dict[str, list[str]] = {}
    by_name: dict[str, list[str]] = {}

    for s in shops:
        name = (s.get("n") or "").strip()
        tel = (s.get("tel") or "").strip()
        addr = (s.get("addr") or "").strip()
        loc = (s.get("loc") or "").strip()
        region = (s.get("r") or "").strip()

        note = s.get("note") or ""
        if MOBILE_RE.search(tel) or MOBILE_RE.search(addr) or MOBILE_RE.search(note):
            out["personal_info"].append(
                {"n": name, "field": "tel/note", "value": tel or "(메모)", "action": "휴대폰 번호 삭제"}
            )

        if not tel:
            out["missing_tel"].append({"n": name, "loc": loc, "addr": addr, "src": s.get("src", "")})
        else:
            if not any(p.match(tel) for p in TEL_OK):
                out["tel_format_suspect"].append(
                    {
                        "n": name,
                        "tel": tel,
                        "digits": len(digits(tel)),
                        "reason": "자릿수/형식이 국내 번호 규칙과 다름",
                    }
                )
            key = digits(tel)
            by_tel.setdefault(key, []).append(name)

        if addr:
            by_addr.setdefault(norm_addr(addr), []).append(name)
        if name:
            by_name.setdefault(norm_name(name), []).append(name)

        if not name or not addr or not region:
            out["empty_fields"].append({"n": name, "missing": [
                k for k, v in (("n", name), ("addr", addr), ("r", region)) if not v
            ]})

        provinces = REGION_PROVINCES.get(region, [])
        loc_n = norm_region_text(loc)
        addr_n = norm_region_text(addr)
        if provinces and loc_n and not any(p in loc_n for p in provinces):
            out["region_mismatch"].append(
                {"n": name, "r": region, "loc": loc, "reason": "loc 의 지역명이 권역 코드와 불일치"}
            )
        elif provinces and addr_n and not any(p in addr_n for p in provinces):
            out["region_mismatch"].append(
                {"n": name, "r": region, "loc": loc, "addr": addr, "reason": "주소의 시·도가 권역 코드와 불일치"}
            )

    for tel_key, names in by_tel.items():
        if len(names) > 1:
            out["duplicate_tels"].append({"tel": tel_key, "shops": names, "action": "같은 번호 — 번호 변경·이전·오기 확인"})
    for addr_key, names in by_addr.items():
        if len(names) > 1:
            uniq = sorted(set(names))
            if len(uniq) > 1:
                out["duplicate_addresses"].append({"addr_key": addr_key[:60], "shops": uniq, "action": "한 단지 내 복수 업체인지 확인"})
    for name_key, names in by_name.items():
        if len(set(names)) > 1:
            out["duplicate_names"].append({"name_key": name_key, "shops": sorted(set(names))})

    return out


# ---------------------------------------------------------------- 품번 점검
def check_parts(parts: list[dict]) -> dict:
    """부품 품번 점검.

    품번 칸에는 한 개짜리 품번, `·`/`/` 로 묶은 복수 품번, `제조사별` 같은 설명이
    섞여 있다. 그래서 '형식 이상'은 한 개짜리 숫자 품번이 규칙(6~16자리)을 벗어날 때만
    올리고, 복수 품번과 설명형은 참고 목록으로만 남긴다.
    """
    out = {
        "missing_number": [],
        "format_suspect": [],
        "duplicate_numbers": [],
        "duplicate_names": [],
        "multi_variant": [],
        "descriptor": [],
    }
    by_num: dict[str, list[str]] = {}
    by_name: dict[str, list[str]] = {}

    for p in parts:
        name = (p.get("n") or "").strip()
        pn = (p.get("p") or "").strip()
        if not pn:
            out["missing_number"].append({"n": name, "g": p.get("g", ""), "mk": p.get("mk", "")})
            continue
        d = digits(pn)
        if not d:
            out["descriptor"].append({"n": name, "p": pn})
            by_name.setdefault(norm_name(name), []).append(name)
            continue
        if ("·" in pn) or ("/" in pn) or ("(" in pn):
            out["multi_variant"].append({"n": name, "p": pn})
            by_name.setdefault(norm_name(name), []).append(name)
            continue
        if re.search(r"[^0-9A-Za-z\s\-]", pn):
            out["format_suspect"].append({"n": name, "p": pn, "reason": "품번에 낯선 문자"})
            by_name.setdefault(norm_name(name), []).append(name)
            continue
        if len(d) < 6 or len(d) > 16:
            out["format_suspect"].append({"n": name, "p": pn, "reason": f"숫자 {len(d)}자리"})
        by_num.setdefault(d, []).append(name)
        by_name.setdefault(norm_name(name), []).append(name)

    for k, names in by_num.items():
        if len(set(names)) > 1:
            out["duplicate_numbers"].append({"number": k, "parts": sorted(set(names))})
    for k, names in by_name.items():
        if len(set(names)) > 1:
            out["duplicate_names"].append({"name_key": k, "parts": sorted(set(names))})
    return out


# ---------------------------------------------------------------- 공공데이터 대조
def find_col(header: list[str], *cands: str) -> int | None:
    for i, h in enumerate(header):
        hh = (h or "").strip()
        for c in cands:
            if c in hh:
                return i
    return None


def compare_standard_csv(path: str, shops: list[dict], regions: list[str]) -> dict:
    """전국자동차정비업체표준데이터 CSV 와 대조(선택 단계)."""
    res = {
        "status": "ok",
        "file": os.path.basename(path),
        "rows": 0,
        "not_in_standard": [],
        "new_candidates": [],
        "detail": "",
    }
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            sample = f.read(4096)
            f.seek(0)
            delim = ","
            if sample.count("\t") > sample.count(","):
                delim = "\t"
            reader = csv.reader(f, delimiter=delim)
            header = next(reader)
            i_name = find_col(header, "사업장명", "업체명", "상호", "정비업체명")
            i_addr = find_col(header, "도로명주소", "소재지", "주소")
            i_tel = find_col(header, "전화번호", "연락처")
            i_region = find_col(header, "시도", "시·도", "지역")
            if i_name is None:
                res["status"] = "failed"
                res["detail"] = f"업체명 열을 찾지 못함(헤더: {header[:6]})"
                return res
            std_names: dict[str, dict] = {}
            std_rows = []
            for row in reader:
                if not row or not row[i_name]:
                    continue
                name = row[i_name].strip()
                addr = row[i_addr].strip() if i_addr is not None and i_addr < len(row) else ""
                tel = row[i_tel].strip() if i_tel is not None and i_tel < len(row) else ""
                region = row[i_region].strip() if i_region is not None and i_region < len(row) else ""
                std_names.setdefault(norm_name(name), {"name": name, "addr": addr, "tel": tel, "region": region})
                std_rows.append({"name": name, "addr": addr, "tel": tel, "region": region})
            res["rows"] = len(std_rows)

            shop_keys = {norm_name(s.get("n", "")): s for s in shops}
            for key, s in shop_keys.items():
                if key and key not in std_names:
                    res["not_in_standard"].append(
                        {"n": s.get("n"), "loc": s.get("loc"), "src": s.get("src", ""),
                         "action": "공공데이터에 없음 — 폐업·개명·오기 확인"}
                    )
            prov = set()
            for r in regions:
                prov.update(REGION_PROVINCES.get(r, []))
            for row in std_rows:
                key = norm_name(row["name"])
                if key in shop_keys:
                    continue
                hay = norm_region_text(row["addr"] + " " + row["region"])
                if prov and not any(p in hay for p in prov):
                    continue
                res["new_candidates"].append({**row, "action": "앱에 없음 — 추가 후보"})
            # 너무 많으면 상위만 남긴다
            res["new_candidates"] = res["new_candidates"][:80]
            res["not_in_standard"] = res["not_in_standard"][:80]
            return res
    except Exception as e:  # noqa: BLE001
        res["status"] = "failed"
        res["detail"] = f"{type(e).__name__}: {e}"
        return res


# ---------------------------------------------------------------- 요약
def build_summary(res: dict) -> str:
    st = res["stats"]
    lines = [
        "# 정비소·품번 데이터 점검",
        "",
        f"- 실행 시각(KST): {res['generated_at']}",
        f"- 원본: `{res['source_file']}` (정비소 {st['정비소']}곳, 품번 {st['품번']}건)",
        f"- 확인 필요: **{st['확인 필요']}건**",
        "",
        "## 확인이 필요한 항목",
        "",
    ]
    groups = [
        ("전화번호 형식 이상", res["workshops"]["tel_format_suspect"]),
        ("전화번호 없음(보강 후보)", res["workshops"]["missing_tel"]),
        ("같은 번호 다른 정비소", res["workshops"]["duplicate_tels"]),
        ("같은 주소 다른 정비소", res["workshops"]["duplicate_addresses"]),
        ("권역 불일치", res["workshops"]["region_mismatch"]),
        ("이름 중복", res["workshops"]["duplicate_names"]),
        ("개인 휴대폰 번호 노출", res["workshops"]["personal_info"]),
    ]
    for title, rows in groups:
        if not rows:
            continue
        lines.append(f"### {title} ({len(rows)})")
        lines.append("")
        for r in rows[:15]:
            label = r.get("n") or r.get("name_key") or r.get("tel") or ""
            extra = r.get("tel") or r.get("loc") or r.get("addr") or ", ".join(r.get("shops", [])[:3])
            lines.append(f"- {label} — {extra}")
        if len(rows) > 15:
            lines.append(f"- … 외 {len(rows) - 15}건")
        lines.append("")

    if res["parts"]["duplicate_numbers"] or res["parts"]["format_suspect"]:
        lines.append("## 품번 확인")
        lines.append("")
        for r in res["parts"]["duplicate_numbers"][:10]:
            lines.append(f"- 품번 중복 {r['number']}: {', '.join(r['parts'])}")
        for r in res["parts"]["format_suspect"][:10]:
            lines.append(f"- 형식 이상 {r['n']} ({r['p']}): {r['reason']}")
        lines.append("")

    std = res.get("standard_compare") or {}
    if std.get("status") == "ok":
        lines.append("## 공공데이터 대조")
        lines.append("")
        lines.append(f"- 대조 행 {std['rows']}건 / 공공데이터에 없는 정비소 {len(std['not_in_standard'])}곳 / 신규 후보 {len(std['new_candidates'])}곳")
        lines.append("")
    else:
        lines.append("## 공공데이터 대조")
        lines.append("")
        lines.append("- 이번 실행에서는 건너뜀(표준데이터 CSV 미지정). `--standard-csv` 로 대조 가능.")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="샤시랩 정비소·품번 데이터 점검")
    ap.add_argument("--index", default=os.path.join(ROOT, "index.html"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "workshops_review.json"))
    ap.add_argument("--summary-out", default=os.path.join(ROOT, "data", "workshops_summary.md"))
    ap.add_argument("--standard-csv", default="", help="전국자동차정비업체표준데이터 CSV 경로(선택)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(args.index):
        print(f"[check_workshops] index.html 없음: {args.index}", file=sys.stderr)
        return 2
    html = open(args.index, "r", encoding="utf-8", errors="replace").read()
    shops = extract_js_array(html, "SHOPS")
    parts = extract_js_array(html, "PARTS")
    if shops is None:
        print("[check_workshops] index.html 에서 SHOPS 배열을 찾지 못했습니다.", file=sys.stderr)
        return 2
    parts = parts or []

    shops_check = check_shops(shops)
    parts_check = check_parts(parts)

    regions = sorted({s.get("r", "") for s in shops if s.get("r")})
    std = None
    if args.standard_csv:
        std = compare_standard_csv(args.standard_csv, shops, regions)

    need = sum(
        len(shops_check[k])
        for k in ("tel_format_suspect", "missing_tel", "duplicate_tels", "duplicate_addresses",
                  "region_mismatch", "personal_info")
    ) + len(parts_check["duplicate_numbers"]) + len(parts_check["format_suspect"])

    review = {
        "schema": "chassislab.workshops_review/1",
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "generated_by": "scripts/check_workshops.py",
        "source_file": os.path.basename(args.index),
        "stats": {
            "정비소": len(shops),
            "품번": len(parts),
            "전화번호 없음": len(shops_check["missing_tel"]),
            "확인 필요": need,
            "개인정보 노출": len(shops_check["personal_info"]),
        },
        "regions": regions,
        "workshops": shops_check,
        "parts": parts_check,
        "standard_compare": std or {"status": "skipped", "detail": "표준데이터 CSV 미지정"},
        "notes": [
            "이 리포트는 '확인 후보' 목록입니다. 전화 확인 없이 앱 데이터를 바꾸지 않습니다.",
            "전화번호·주소가 같은 정비소는 같은 단지(예: 양산 ICD, 벤츠/볼보 서비스센터)일 수 있습니다.",
        ],
    }

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(review, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(args.summary_out, "w", encoding="utf-8") as f:
        f.write(build_summary(review))

    if not args.quiet:
        print(
            "[check_workshops] 정비소 {n}곳 · 품번 {p}건 점검 — 확인 필요 {c}건 "
            "(번호형식 {t}, 번호없음 {m}, 번호중복 {dt}, 주소중복 {da}, 권역불일치 {rm})".format(
                n=len(shops), p=len(parts), c=need,
                t=len(shops_check["tel_format_suspect"]), m=len(shops_check["missing_tel"]),
                dt=len(shops_check["duplicate_tels"]), da=len(shops_check["duplicate_addresses"]),
                rm=len(shops_check["region_mismatch"]),
            )
        )
        for r in shops_check["tel_format_suspect"]:
            print(f"  · 번호 형식 의심 {r['n']}: {r['tel']} ({r['digits']}자리)")
        print(f"  → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

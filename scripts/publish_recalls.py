#!/usr/bin/env python3
"""검수한 리콜 후보를 사이트 데이터로 반영한다.

흐름
  1. data/recalls_pending.json (자동 수집 후보) 를 읽는다.
  2. 항목마다 자동차리콜센터 상세 공고를 받아 시정기간·조치방법·대상대수·결함내용을 보강한다.
  3. data/recalls.json 을 쓰고, index.html 의 RECALL_DATA 블록(sec.10 리콜·무상수리)을 교체한다.
  4. 검수 완료한 후보를 recalls_pending.json 에서 지운다(같은 공고가 다시 올라오지 않음).

사용
  python3 scripts/publish_recalls.py              # 반영 + 대기 파일 비우기
  python3 scripts/publish_recalls.py --dry-run    # 파일을 쓰지 않고 결과만 확인
  python3 scripts/publish_recalls.py --keep-pending   # 반영만 하고 대기 파일은 그대로

반영 뒤에는 sw.js 의 VERSION 을 올려 배포한다(브라우저 캐시 갱신).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PENDING = os.path.join(ROOT, "data", "recalls_pending.json")
OUT = os.path.join(ROOT, "data", "recalls.json")
HTML = os.path.join(ROOT, "index.html")

BOARDS = {
    "recall": {
        "detail": "https://www.car.go.kr/ri/stat/detail.do",
        "key": "recallId",
        "list": "https://www.car.go.kr/ri/stat/list.do",
        "period": "시정기간",
        "defect": "결함내용",
        "fix": "시정방법",
        "qty": "대상수량",
    },
    "free_repair": {
        "detail": "https://www.car.go.kr/ri/grts/detail.do",
        "key": "gratischeckId",
        "list": "https://www.car.go.kr/ri/grts/list.do",
        "period": "무상수리기간",
        "defect": "무상점검내용",
        "fix": "조치사항",
        "qty": "대수",
    },
}

FIELDS = {
    "제작(수입)사", "차명", "생산기간", "시정기간", "무상수리기간", "대상수량", "대수",
    "장치분류", "결함내용", "무상점검내용", "시정방법", "조치사항", "기타문의",
}

# 공고 제목의 짧은 제작사명을 우선 쓰되, 상세 공고의 법인명은 알아보기 쉬운 이름으로 맞춘다.
ALIAS = {
    "볼보트럭코리아": "볼보트럭",
    "스카니아코리아그룹": "스카니아",
    "스카니아코리아": "스카니아",
    "현대자동차": "현대",
    "기아자동차": "기아",
}


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def post_detail(url: str, data: dict) -> str:
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; ChassisLab/1.0)",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Referer": "https://www.car.go.kr/",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read().decode("utf-8", "replace")


def cell_text(raw: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", raw, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    return re.sub(r"\n{2,}", "\n", s).strip()


def parse_detail(page: str) -> dict:
    out = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        vals = [cell_text(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)]
        i = 0
        while i < len(vals) - 1:
            if vals[i] in FIELDS:
                out[vals[i]] = vals[i + 1]
                i += 2
            else:
                i += 1
    return out


def clean(s: str) -> str:
    """개인 휴대폰 번호는 싣지 않는다."""
    s = re.sub(r"\b01[016789][-\s]?\d{3,4}[-\s]?\d{4}\b", "[번호 비공개]", s or "")
    return re.sub(r"\s{2,}", " ", s).strip()


def split_note(s: str) -> tuple[str, str]:
    """공고문 각주(<...>)를 본문에서 떼어 note 로 남긴다(시행일 안내·이미 조치된 차량 등)."""
    notes = [n.strip() for n in re.findall(r"<([^<>]{4,})>", s or "")]
    rest = re.sub(r"\s*<[^<>]{4,}>\s*", " ", s or "")
    return rest, " / ".join(notes)


def build_item(it: dict) -> dict:
    cfg = BOARDS[it["board"]]
    try:
        detail = parse_detail(post_detail(cfg["detail"], {cfg["key"]: it["raw_gid"], "ctype": it.get("ctype") or "O"}))
    except Exception as exc:  # 상세가 막혀도 목록 정보로는 싣는다
        detail = {}
        log(f"  ! 상세 공고 실패 {it['id']}: {exc}")
    time.sleep(1.3)

    title = it.get("title", "")
    m = re.match(r"^\[([^\]]+)\]\s*(.*)$", title)
    title_maker, title_body = (m.group(1).strip(), m.group(2).strip()) if m else ("", title)

    maker = title_maker or re.sub(r"\s*(주식회사|\(주\)|㈜)\s*", "", detail.get("제작(수입)사", "")).strip()
    maker = ALIAS.get(maker, maker)

    product = detail.get("차명") or re.split(r"\s+-\s*", title_body)[0].strip()
    parts = re.split(r"\s+-\s*", title_body, maxsplit=1)
    summary = parts[1].strip() if len(parts) > 1 else (it.get("defect") or it.get("kind") or "")

    defect_raw = detail.get(cfg["defect"]) or summary
    fix_raw = detail.get(cfg["fix"], "")
    defect, note1 = split_note(defect_raw)
    fix, note2 = split_note(fix_raw)
    return {
        "id": it["id"],
        "kind": it["kind"],
        "board": it["board"],
        "maker": clean(maker),
        "product": clean(product),
        "summary": clean(summary),
        "defect": clean(defect),
        "fix": clean(fix),
        "note": clean(" / ".join(n for n in (note1, note2) if n)),
        "period": clean(detail.get(cfg["period"], "")),
        "qty": clean(detail.get(cfg["qty"], "")),
        "part": clean(detail.get("장치분류", "")),
        "built": clean(detail.get("생산기간", "")),
        "contact": clean(detail.get("기타문의", "")),
        "date": it.get("date", ""),
        "serious": "중대리콜" in (title + defect),
        "url": cfg["list"],
    }


def inject(html_text: str, payload: str) -> str:
    pattern = re.compile(r"(<!-- RECALL_DATA:BEGIN[^>]*-->)(.*?)(<!-- RECALL_DATA:END -->)", re.S)
    if not pattern.search(html_text):
        raise SystemExit("index.html 에 RECALL_DATA:BEGIN/END 블록이 없습니다")
    block = f'\n  <script type="application/json" id="rclData">{payload}</script>\n  '
    return pattern.sub(lambda m: m.group(1) + block + m.group(3), html_text, count=1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pending", default=PENDING)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--html", default=HTML)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep-pending", action="store_true")
    args = ap.parse_args()

    with open(args.pending, encoding="utf-8") as f:
        pending = json.load(f)
    candidates = [it for it in pending.get("items", []) if it.get("id") and it.get("raw_gid")]
    if not candidates:
        # 대기 목록이 비어 있으면 이미 실린 데이터를 그대로 다시 심는다(빈 화면으로 덮어쓰지 않는다).
        if os.path.exists(args.out):
            with open(args.out, encoding="utf-8") as f:
                doc = json.load(f)
            log(f"[publish_recalls] 대기 후보 없음 — 이미 실린 {len(doc.get('items', []))}건을 유지합니다.")
            if not args.dry_run:
                payload = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
                with open(args.html, encoding="utf-8") as f:
                    page = f.read()
                with open(args.html, "w", encoding="utf-8") as f:
                    f.write(inject(page, payload))
            return 0
        log("[publish_recalls] 대기 중인 후보가 없습니다. (수집만 돌린 상태)")
        return 0
    items = [build_item(it) for it in candidates]
    items.sort(key=lambda x: (x["date"], int(x["id"].split(":")[1])), reverse=True)

    doc = {
        "schema": "chassislab.recalls/1",
        "generated_at": pending.get("generated_at", ""),
        "source": "국토교통부 자동차리콜센터",
        "source_urls": ["https://www.car.go.kr/ri/stat/list.do", "https://www.car.go.kr/ri/grts/list.do"],
        "counts": {
            "total": len(items),
            "recall": sum(1 for i in items if i["board"] == "recall"),
            "free_repair": sum(1 for i in items if i["board"] == "free_repair"),
            "serious": sum(1 for i in items if i["serious"]),
        },
        "items": items,
    }
    if args.dry_run:
        log(json.dumps(doc["counts"], ensure_ascii=False))
        for i in items:
            log(f"  · {i['date']} [{i['kind']}] {i['maker']} {i['product']} — {i['summary']}")
        return 0

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")

    payload = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    with open(args.html, encoding="utf-8") as f:
        page = f.read()
    page = inject(page, payload)
    with open(args.html, "w", encoding="utf-8") as f:
        f.write(page)

    if not args.keep_pending:
        pending["items"] = []
        pending["item_count"] = 0
        with open(args.pending, "w", encoding="utf-8") as f:
            json.dump(pending, f, ensure_ascii=False, indent=2)
            f.write("\n")

    log(f"[publish_recalls] {doc['counts']} → {os.path.relpath(args.out, ROOT)}, index.html 갱신")
    log("다음: sw.js VERSION 올리고 git push (또는 Actions 에서 배포)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

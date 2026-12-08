#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""샤시랩 자동 수집 1 : 화물차·트레일러·특장차 리콜/무상수리 공고 수집

국토교통부 자동차리콜센터(car.go.kr)의 공개 게시판을 읽어
상용차(트레일러·화물·특장·샤시)와 관련된 최신 리콜/무상수리 공고를
`data/recalls_pending.json` 에 쌓는다. 두부(비서)가 이 파일을 검수해
`index.html` 의 리콜 탭에 반영한다.

수집 경로(우선순위)
  1) 자동차리콜센터 리콜현황 게시판      https://www.car.go.kr/ri/stat/list.do
  2) 자동차리콜센터 무상점검·수리 게시판  https://www.car.go.kr/ri/grts/list.do
     - 최근 페이지 훑기 + 차명(searchProductName) 키워드 검색
  3) (대체) 구글뉴스 RSS 검색 — 위 사이트가 차단·장애일 때만
     해외 러너에서 car.go.kr 이 막히는 경우를 대비한 경로.

원칙
  - 표준 라이브러리만 사용(설치 단계 없음).
  - 상대 서버에 부담을 주지 않도록 요청 사이 지연 + 페이지 수 제한.
  - 개인정보(휴대폰 번호 등)는 저장 전에 제거하고, 결과에 남아 있으면 실패 처리.
  - 사이트 구조가 바뀌면 0건으로 조용히 넘어가지 않고 경고를 남긴다.

사용 예
  python3 scripts/fetch_recalls.py                  # 기본(최근 8페이지 + 키워드 검색)
  python3 scripts/fetch_recalls.py --pages 4 --no-keyword-search
  python3 scripts/fetch_recalls.py --news-only      # 대체 경로만 시험
  python3 scripts/fetch_recalls.py --dry-run        # 파일을 쓰지 않고 결과만 출력

종료 코드
  0 : 한 개 이상 수집 경로가 정상 동작
  2 : 모든 수집 경로 실패(사이트 차단/구조 변경 등) — 워크플로가 실패로 표시
"""

from __future__ import annotations

import argparse
import html as html_mod
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
BOT_NOTE = "ChassisLab auto-collect (twice weekly); https://chassislab.kr"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BOARDS = [
    {
        "key": "recall",
        "label": "리콜현황",
        "kind": "리콜",
        "url": "https://www.car.go.kr/ri/stat/list.do",
    },
    {
        "key": "free_repair",
        "label": "무상점검·수리",
        "kind": "무상수리",
        "url": "https://www.car.go.kr/ri/grts/list.do",
    },
]

# 상용차·트레일러·샤시와 바로 연결되는 말. 제목/차명에 하나라도 있으면 후보로 올린다.
KEYWORDS_STRONG = [
    "트레일러", "세미트레일러", "화물", "특장", "덤프", "탱크로리", "탱크 트럭",
    "견인", "구난", "카고", "윙바디", "냉동탑차", "탑차", "버스", "샤시", "섀시",
    "리프팅축", "가변축", "에어서스펜션", "에어 스프링", "에어브레이크",
    "브레이크 챔버", "휠 허브", "차축", "액슬", "킹핀", "글래드핸드", "트랙터",
]
KEYWORDS_BRAND = [
    "볼보트럭", "스카니아", "타타대우", "대우트럭", "벤츠트럭", "메르세데스-벤츠 트럭",
    "만트럭", "MAN", "DAF", "이베코", "IVECO", "엑시언트", "XCIENT", "트라고",
    "메가트럭", "마이티", "파비스", "KGM커머셜", "유니버스", "일렉시티",
]
# 차명 검색에 쓰는 말(사이트 검색창이 차명 필드만 본다)
SEARCH_TERMS = [
    "트레일러", "화물", "특장", "덤프", "탱크", "버스", "견인", "윙바디",
    "카고", "샤시", "섀시", "리프팅축", "에어서스펜션", "탱크로리",
]
NEWS_QUERIES = [
    "자동차 리콜 상용차",
    "트레일러 리콜",
    "화물차 리콜",
    "자동차 무상수리",
]

MAX_TITLE = 160
SLEEP = 1.3  # 요청 사이 지연(초)


# ---------------------------------------------------------------- 유틸
def now_kst() -> datetime:
    return datetime.now(KST)


def log(msg: str) -> None:
    print(msg, flush=True)


def clean_text(raw: str) -> str:
    """HTML 조각 → 한 줄 텍스트."""
    if not raw:
        return ""
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = html_mod.unescape(t)
    t = t.replace("\u00a0", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def sanitize(text: str) -> str:
    """개인정보(휴대폰·주민번호류) 제거. 공고문에는 없어야 하지만 방어적으로 처리."""
    t = re.sub(r"\b01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}\b", "[번호 비공개]", text)
    t = re.sub(r"\b\d{6}[-\s]?[1-4]\d{6}\b", "[식별번호 비공개]", t)
    return t


def has_personal_info(text: str) -> bool:
    return bool(re.search(r"\b01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}\b", text))


def http_post(url: str, form: dict, referer: str | None = None, timeout: int = 25) -> str:
    data = urllib.parse.urlencode(form).encode("utf-8")
    headers = {
        "User-Agent": UA,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "ko-KR,ko;q=0.9",
        "X-ChassisLab-Bot": BOT_NOTE,
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        charset = "utf-8"
        ctype = r.headers.get("Content-Type", "")
        m = re.search(r"charset=([\w-]+)", ctype)
        if m:
            charset = m.group(1)
        return raw.decode(charset, errors="replace")


def http_get(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ko-KR,ko;q=0.9",
            "X-ChassisLab-Bot": BOT_NOTE,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def with_retry(fn, *args, tries: int = 3, **kwargs):
    last = None
    for n in range(tries):
        try:
            return fn(*args, **kwargs)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
            last = e
            if n + 1 < tries:
                time.sleep(2 + 2 * n)
    raise last  # type: ignore[misc]


# ---------------------------------------------------------------- 파싱
COUNT_RE = re.compile(
    r"전체\s*<span[^>]*>(\d+)</span>\s*건\s*\(페이지\s*<span[^>]*>([^<]+)</span>", re.S
)
ITEM_RE = re.compile(
    r'<li>\s*<a[^>]*onclick="[^"]*detailView\(\s*\'(\d+)\'\s*,\s*\'([A-Z])\'\s*\)[^"]*"[^>]*>'
    r"\s*<strong>(.*?)</strong>.*?<ol>(.*?)</ol>",
    re.S,
)
TEL_RE = re.compile(r"<li>\s*조회수")


def parse_board(page_html: str, board: dict) -> tuple[int, list[dict]]:
    """게시판 HTML → (전체 건수, 항목 목록)."""
    total = 0
    m = COUNT_RE.search(page_html)
    if m:
        try:
            total = int(m.group(1))
        except ValueError:
            total = 0

    items: list[dict] = []
    for gid, ctype, title_raw, ol_raw in ITEM_RE.findall(page_html):
        title = clean_text(title_raw)
        if not title:
            continue
        # <ol><li>출처</li><li>날짜</li><li>조회수 : n</li></ol>
        fields = [clean_text(x) for x in re.findall(r"<li>(.*?)</li>", ol_raw, re.S)]
        source = fields[0] if len(fields) > 0 else ""
        date = ""
        for f in fields[1:]:
            dm = re.search(r"\d{4}-\d{2}-\d{2}", f)
            if dm:
                date = dm.group(0)
                break
        items.append(
            {
                "id": f"{board['key']}:{gid}",
                "board": board["key"],
                "board_label": board["label"],
                "kind": board["kind"],
                "ctype": ctype,
                "title": sanitize(title)[:MAX_TITLE],
                "source": source,
                "date": date,
                "url": board["url"],
                "raw_gid": gid,
            }
        )
    return total, items


def split_title(title: str) -> tuple[str, str, str]:
    """'[볼보트럭] FH 트랙터 - 차축 관련 리콜' → (제작사, 차명, 결함)"""
    maker = ""
    rest = title
    m = re.match(r"^\[([^\]]{1,40})\]\s*(.*)$", title)
    if m:
        maker = m.group(1).strip()
        rest = m.group(2).strip()
    if " - " in rest:
        product, defect = rest.split(" - ", 1)
    else:
        product, defect = rest, ""
    return maker, product.strip(), defect.strip()


def match_keywords(item: dict) -> list[str]:
    """제목·제작사·차명에서 상용차 키워드를 찾는다.

    영문 약어(MAN·DAF 등)는 단어 경계로만 본다. 그냥 부분 문자열로 보면
    'iPerformance' 같은 말에 MAN 이 걸려 승용차 공고가 섞여 들어온다.
    """
    hay = " ".join([item.get("title", ""), item.get("maker", ""), item.get("product", "")])
    hits = []
    for kw in KEYWORDS_STRONG + KEYWORDS_BRAND:
        if re.fullmatch(r"[A-Za-z0-9 .\-]+", kw):
            if re.search(r"(?<![A-Za-z0-9])" + re.escape(kw) + r"(?![A-Za-z0-9])", hay, re.I):
                hits.append(kw)
        elif kw in hay:
            hits.append(kw)
    return sorted(set(hits))


# ---------------------------------------------------------------- 수집 경로
def collect_board(board: dict, pages: int, keyword_search: bool) -> dict:
    """한 게시판에서 최신 페이지 + 차명 키워드 검색 결과를 모은다."""
    result = {
        "key": board["key"],
        "label": board["label"],
        "url": board["url"],
        "status": "failed",
        "detail": "",
        "total": 0,
        "scanned": 0,
        "matched": 0,
        "items": [],
    }
    seen_ids: set[str] = set()
    scanned = 0

    def add(items: list[dict]) -> int:
        added = 0
        for it in items:
            if it["id"] in seen_ids:
                continue
            seen_ids.add(it["id"])
            result["raw_items"].append(it)  # type: ignore[union-attr]
            added += 1
        return added

    result["raw_items"] = []  # type: ignore[assignment]

    # 1) 최신 페이지 훑기
    first_error = None
    for page in range(1, max(1, pages) + 1):
        form = {"currentPageNo": str(page), "searchWord": "", "searchStr": "",
                "searchFromDate": "", "searchToDate": ""}
        if board["key"] == "recall":
            form["ctype"] = "O"
        try:
            page_html = with_retry(http_post, board["url"], form, referer=board["url"])
        except Exception as e:  # noqa: BLE001
            first_error = first_error or e
            break
        total, items = parse_board(page_html, board)
        result["total"] = total or result["total"]
        if not items:
            break
        scanned += len(items)
        if page == 1:
            result["status"] = "ok"
        # 다음 페이지에 더 오래된 글이 없으면 중단
        add(items)
        time.sleep(SLEEP)

    # 2) 차명 키워드 검색(놓친 과거 공고 보완)
    if keyword_search and result["status"] == "ok":
        for term in SEARCH_TERMS:
            form = {
                "currentPageNo": "1",
                "ctype": "O",
                "searchProductName": term,
                "searchWord": "",
                "searchStr": "",
                "searchFromDate": "",
                "searchToDate": "",
            }
            try:
                page_html = with_retry(http_post, board["url"], form, referer=board["url"], tries=2)
            except Exception:  # noqa: BLE001
                continue
            total, items = parse_board(page_html, board)
            if items:
                scanned += len(items)
                add(items)
            time.sleep(SLEEP)

    # 3) 상용차 관련만 남기기
    matched = []
    for it in result.pop("raw_items"):  # type: ignore[arg-type]
        maker, product, defect = split_title(it["title"])
        it["maker"], it["product"], it["defect"] = maker, product, defect
        hits = match_keywords(it)
        if not hits:
            continue
        it["matched"] = hits
        matched.append(it)

    # 최신 날짜 순, 같은 날은 id 큰 순(최근 등록)
    matched.sort(key=lambda x: (x.get("date") or "", int(x.get("raw_gid") or 0)), reverse=True)
    result["items"] = matched
    result["scanned"] = scanned
    result["matched"] = len(matched)
    if result["status"] == "failed" and first_error is not None:
        result["detail"] = f"{type(first_error).__name__}: {first_error}"
    return result


def collect_news(limit_per_query: int = 20) -> dict:
    """대체 경로: 구글뉴스 RSS. car.go.kr 이 막힐 때만 쓴다."""
    result = {
        "key": "google_news",
        "label": "구글뉴스 RSS(대체)",
        "url": "https://news.google.com/rss/search",
        "status": "failed",
        "detail": "",
        "scanned": 0,
        "matched": 0,
        "items": [],
    }
    items: list[dict] = []
    scanned = 0
    errors = []
    for q in NEWS_QUERIES:
        url = (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote(q)
            + "&hl=ko&gl=KR&ceid=KR:ko"
        )
        try:
            raw = with_retry(http_get, url, tries=2)
            root = ET.fromstring(raw)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{q}: {type(e).__name__}")
            continue
        result["status"] = "ok"
        for node in root.iter("item"):
            title = clean_text(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub = (node.findtext("pubDate") or "").strip()
            if not title:
                continue
            scanned += 1
            date = ""
            try:
                dt = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
                date = dt.astimezone(KST).strftime("%Y-%m-%d")
            except Exception:  # noqa: BLE001
                date = ""
            # '제목 - 언론사' 형태
            disp_title, press = title, ""
            if " - " in title:
                t2, p2 = title.rsplit(" - ", 1)
                if len(p2) <= 20:
                    disp_title, press = t2, p2
            item = {
                "id": "news:" + (link or disp_title)[:120],
                "board": "google_news",
                "board_label": "구글뉴스 RSS",
                "kind": "뉴스",
                "title": sanitize(disp_title)[:MAX_TITLE],
                "source": press,
                "date": date,
                "url": link,
            }
            maker, product, defect = split_title(item["title"])
            item["maker"], item["product"], item["defect"] = maker, product, defect
            hits = match_keywords(item)
            if hits:
                item["matched"] = hits
                items.append(item)
            time.sleep(0.4)
        time.sleep(SLEEP)
    # 중복 제거
    uniq = {}
    for it in items:
        key = re.sub(r"\W", "", it["title"])[:80]
        uniq.setdefault(key, it)
    result["items"] = list(uniq.values())[: limit_per_query * len(NEWS_QUERIES)]
    result["items"].sort(key=lambda x: x.get("date") or "", reverse=True)
    result["scanned"] = scanned
    result["matched"] = len(result["items"])
    if errors:
        result["detail"] = "; ".join(errors)[:300]
    return result


# ---------------------------------------------------------------- 저장
def load_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def build_summary_md(payload: dict, review: dict | None) -> str:
    lines = []
    lines.append("# 샤시랩 자동 수집 결과")
    lines.append("")
    lines.append(f"- 실행 시각(KST): {payload['generated_at']}")
    lines.append(f"- 수집 경로: {', '.join(s['label'] + '(' + s['status'] + ')' for s in payload['sources'])}")
    lines.append(f"- 새 후보: **{payload['new_count']}건** / 대기 파일 누적 {len(payload['items'])}건")
    lines.append("")
    if payload["items"]:
        lines.append("## 대기 중인 후보 (최신순)")
        lines.append("")
        lines.append("| 날짜 | 구분 | 제목 | 걸린 키워드 |")
        lines.append("| --- | --- | --- | --- |")
        for it in payload["items"][:25]:
            title = it["title"].replace("|", "/")
            lines.append(
                f"| {it.get('date','')} | {it.get('kind','')} | {title} | {', '.join(it.get('matched', []))} |"
            )
        lines.append("")
        lines.append("(표는 최대 25건. 전체는 `data/recalls_pending.json` 참고)")
    else:
        lines.append("상용차 관련 새 공고가 없습니다.")
    lines.append("")
    lines.append("## 반영 방법")
    lines.append("1. `data/recalls_pending.json` 의 항목을 검수한다(차명·결함·시행일 확인).")
    lines.append("2. `index.html` 의 리콜 데이터에 넣는다.")
    lines.append("3. 반영한 항목은 `data/recalls_pending.json` 에서 지운다(다음 실행부터 다시 올라오지 않음).")
    lines.append("")
    if review:
        lines.append("## 정비소·품번 점검 요약")
        lines.append("")
        for k, v in review.get("stats", {}).items():
            lines.append(f"- {k}: {v}")
        lines.append("")
        lines.append("자세한 내용은 `data/workshops_review.json` 참고.")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="샤시랩 리콜/무상수리 자동 수집")
    ap.add_argument("--pages", type=int, default=8, help="게시판별로 훑을 페이지 수(기본 8, 페이지당 5건)")
    ap.add_argument("--no-keyword-search", action="store_true", help="차명 키워드 검색 생략")
    ap.add_argument("--news-only", action="store_true", help="car.go.kr 없이 구글뉴스 RSS만 사용")
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "recalls_pending.json"))
    ap.add_argument("--seen", default=os.path.join(ROOT, "data", "recalls_seen.json"))
    ap.add_argument("--summary-out", default=os.path.join(ROOT, "data", "collect_summary.md"))
    ap.add_argument("--max-items", type=int, default=120, help="대기 파일 최대 보관 건수")
    ap.add_argument(
        "--max-age-days", type=int, default=400,
        help="이 기간보다 오래된 공고는 후보에서 제외(기본 400일, 0이면 제한 없음)",
    )
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않음")
    args = ap.parse_args()

    started = now_kst()
    log(f"[fetch_recalls] 시작 {started.isoformat(timespec='seconds')}")

    sources: list[dict] = []
    all_items: list[dict] = []

    if not args.news_only:
        for board in BOARDS:
            log(f"  - {board['label']} 수집 중… ({board['url']})")
            try:
                r = collect_board(board, args.pages, keyword_search=not args.no_keyword_search)
            except Exception as e:  # noqa: BLE001
                r = {
                    "key": board["key"], "label": board["label"], "url": board["url"],
                    "status": "failed", "detail": f"{type(e).__name__}: {e}",
                    "total": 0, "scanned": 0, "matched": 0, "items": [],
                }
            log(
                f"    → {r['status']} (전체 {r['total']}건 중 {r['scanned']}건 확인, 상용차 후보 {r['matched']}건)"
                + (f" · {r['detail']}" if r["detail"] else "")
            )
            sources.append({k: v for k, v in r.items() if k != "items"})
            all_items.extend(r["items"])

    ok_sources = [s for s in sources if s["status"] == "ok"]
    if args.news_only or not ok_sources:
        if not args.news_only:
            log("  ! car.go.kr 수집 실패 — 대체 경로(구글뉴스 RSS)로 전환")
        r = collect_news()
        log(f"  - {r['label']} → {r['status']} (확인 {r['scanned']}건, 후보 {r['matched']}건)"
            + (f" · {r['detail']}" if r["detail"] else ""))
        sources.append({k: v for k, v in r.items() if k != "items"})
        all_items.extend(r["items"])

    # 개인정보 최종 점검
    for it in all_items:
        blob = json.dumps(it, ensure_ascii=False)
        if has_personal_info(blob):
            log(f"  ! 개인정보 의심 항목 제외: {it.get('id')}")
    all_items = [it for it in all_items if not has_personal_info(json.dumps(it, ensure_ascii=False))]

    # 오래된 공고 정리(첫 실행에서 수년 전 공고가 쏟아지지 않도록)
    skipped_old = 0
    if args.max_age_days and args.max_age_days > 0:
        cutoff = (started - timedelta(days=args.max_age_days)).strftime("%Y-%m-%d")
        kept = []
        for it in all_items:
            d = it.get("date") or ""
            if d and d < cutoff:
                skipped_old += 1
                continue
            kept.append(it)
        all_items = kept
        if skipped_old:
            log(f"  - {args.max_age_days}일 이전 공고 {skipped_old}건 제외")

    # 기존 대기 파일과 병합 (두부가 아직 검수하지 않은 항목 유지)
    prev = load_json(args.out, {"items": []})
    prev_items = [it for it in prev.get("items", []) if isinstance(it, dict) and it.get("id")]
    prev_by_id = {it["id"]: it for it in prev_items}

    seen = load_json(args.seen, {"ids": {}})
    seen_ids: dict = seen.get("ids", {}) if isinstance(seen, dict) else {}
    stamp = started.isoformat(timespec="seconds")

    new_count = 0
    merged: dict[str, dict] = {it["id"]: it for it in prev_items}
    for it in all_items:
        if it["id"] in merged:
            # 이미 대기 중 — 최신 정보로만 갱신
            merged[it["id"]].update({k: v for k, v in it.items() if k not in ("first_seen",)})
            continue
        if it["id"] in seen_ids:
            continue  # 예전에 이미 보고한 항목
        it["first_seen"] = stamp
        merged[it["id"]] = it
        seen_ids[it["id"]] = stamp
        new_count += 1

    items = list(merged.values())
    items.sort(key=lambda x: (x.get("date") or "", int(x.get("raw_gid") or 0)), reverse=True)
    items = items[: args.max_items]
    keep_ids = {it["id"] for it in items}
    # 너무 오래된 seen 은 2000건까지만 유지
    seen_items = sorted(seen_ids.items(), key=lambda kv: kv[1], reverse=True)[:2000]
    seen_ids = dict(seen_items)

    payload = {
        "schema": "chassislab.recalls_pending/1",
        "generated_at": stamp,
        "generated_by": "scripts/fetch_recalls.py",
        "sources": sources,
        "item_count": len(items),
        "new_count": new_count,
        "items": items,
        "note": (
            "두부(비서) 검수용 파일입니다. index.html 반영 후 해당 항목을 이 파일에서 지우면 "
            "다음 실행부터 다시 올라오지 않습니다(recalls_seen.json 기준)."
        ),
    }

    review = load_json(os.path.join(ROOT, "data", "workshops_review.json"), None)
    summary_md = build_summary_md(payload, review)

    if args.dry_run:
        log(json.dumps({k: payload[k] for k in ("generated_at", "new_count", "item_count")}, ensure_ascii=False))
        for it in items[:15]:
            log(f"    · {it.get('date','')} [{it.get('kind','')}] {it.get('title','')}")
        return 0

    save_json(args.out, payload)
    save_json(
        os.path.join(ROOT, "data", "last_run.json"),
        {
            "generated_at": stamp,
            "new_count": new_count,
            "item_count": len(items),
            "sources": sources,
            "exit": "ok" if ok_sources or any(s["key"] == "google_news" and s["status"] == "ok" for s in sources) else "no_source",
        },
    )
    save_json(args.seen, {"schema": "chassislab.recalls_seen/1", "updated_at": stamp, "ids": seen_ids})
    with open(args.summary_out, "w", encoding="utf-8") as f:
        f.write(summary_md)

    log(f"[fetch_recalls] 완료 — 새 후보 {new_count}건, 대기 {len(items)}건")
    if not ok_sources and not any(s["key"] == "google_news" and s["status"] == "ok" for s in sources):
        log("[fetch_recalls] 모든 수집 경로 실패")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

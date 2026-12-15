# -*- coding: utf-8 -*-
"""샤시랩 고장코드 상세 페이지(/code/*.html)에 '이 증상에 바로 쓰는 공구·소모품' 카드를 붙입니다.

- 상품은 index.html 의 CP_ITEMS 와 같은 쿠팡 파트너스 단축 주소 8종만 씁니다(새 URL을 만들지 않음).
- 모든 링크는 ?subId=site 와 rel="sponsored" 를 유지하고, 카드마다 공정위 대가성 문구를 넣습니다.
- GA4 coupang_click 은 각 페이지의 clGaOutbound(위임 클릭 리스너)가 그대로 집계합니다.
- 이미 카드가 있는 페이지는 건너뜁니다(재실행 안전).

사용:  python3 scripts/add_parts_cards.py            # code/*.html 전체
      python3 scripts/add_parts_cards.py --dry-run
"""
import os
import re
import sys
import glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE_DIR = os.path.join(ROOT, "code")

PRODUCTS = {
    "cln": ("전기 · 세척", "벡스 전기 접점부활제 (BW-100급)", "7핀 소켓·EBS 커넥터 부식·접촉불량 세척",
            "약 13,840원", "https://link.coupang.com/a/jkCfVKIM1c?subId=site"),
    "har": ("전기 · 배선", "ABS/EBS 7P 24V 돼지꼬리 배선 (ISO 1185)", "트랙터-트레일러 7핀·ABS 케이블 단선 교체",
            "약 68,550원", "https://link.coupang.com/a/jkChkMLlHE?subId=site"),
    "air": ("에어 · 호스", "추레라 에어호스 (1개)", "트랙터-트레일러 에어라인·코일호스 교체",
            "약 44,500원", "https://link.coupang.com/a/jkCiyh11wq?subId=site"),
    "chk": ("안전 · 고임목", "신도산업 대형 차량버팀목(고임목) 3kg", "경사로 주차·정비 시 차량 밀림 방지",
            "약 12,350원", "https://link.coupang.com/a/jkCk5ELO68?subId=site"),
    "tail": ("등화 · 후미등", "지노기업 12V/24V LED 원형 데루등 (2개)", "미등·후미등·브레이크등 등기구 교체",
             "약 14,830원", "https://link.coupang.com/a/jkDaR5PXSS?subId=site"),
    "horn": ("등화 · 뿔등", "소리 화물차 토끼등(뿔등) 24V SL10 검사통과", "국산 LED 차폭등·코너등, 검사 규격 통과",
             "약 14,800원", "https://link.coupang.com/a/jkDdugKOse?subId=site"),
    "work": ("등화 · 작업등", "제이엠 CREE 사각 확산형 차량용 서치라이트 (1개)", "12V/24V 방수 작업등·야간 정비 조명",
             "약 15,400원", "https://link.coupang.com/a/jkDfvRolRk?subId=site"),
    "buz": ("등화 · 후진부저", "송학 신형 24V 전용 후진부저", "대형차·트레일러 후진 경보음(백부저) 교체",
            "약 21,600원", "https://link.coupang.com/a/jsWTgfj4NM?subId=site"),
}

# 계통(파일 접두어)별 기본 2종
GROUP_DEFAULT = {
    "lamp": ("cln", "har"),   # 경고등 계통 — 등기구 교체 건은 제목 낱말로 tail이 잡힌다
    "sensor": ("har", "cln"),
    "valve": ("air", "cln"),
    "power": ("har", "cln"),
    "ecu": ("cln", "har"),
    "can": ("har", "cln"),
    "height": ("air", "cln"),
    "lift": ("air", "chk"),
    "prs": ("air", "chk"),
    "fmi": ("cln", "har"),
    "blink": ("cln", "har"),
    "knorr": ("cln", "har"),
    "haldex": ("cln", "har"),
    "abs": ("har", "cln"),
    "susp": ("air", "chk"),
    "brake": ("air", "chk"),
    "align": ("chk", "work"),
    "frame": ("chk", "work"),
}

# 제목 낱말로 더 정확한 부품을 고른다(앞에서부터 먼저 걸리는 규칙)
TITLE_RULES = [
    (re.compile(r"후진"), ("buz", "cln")),
    (re.compile(r"뿔등|토끼등|차폭|코너등|마커|폭등"), ("horn", "cln")),
    (re.compile(r"작업등|서치|야간 조명"), ("work", "cln")),
    (re.compile(r"미등|후미등|브레이크등|데루|꼬리등|테일|번호판등|등기구|등화"), ("tail", "cln")),
    (re.compile(r"고임목|버팀목|밀림"), ("chk", "air")),
]

DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다. 가격·재고는 쿠팡 상품 페이지 기준입니다."

CSS = """/* ---------- 이 증상에 바로 쓰는 공구·소모품 (cp2) ---------- */
.cp2{margin:18px 0 20px;border:1px solid var(--bd);border-radius:12px;background:var(--card);overflow:hidden}
.cp2-h{display:flex;align-items:center;gap:6px;margin:0;padding:9px 14px;background:var(--steelbg);border-bottom:1px solid var(--line);font-size:12.4px;font-weight:800;color:var(--steel);letter-spacing:.01em}
.cp2-grid{display:grid;grid-template-columns:1fr 1fr}
.cp2-card{display:flex;flex-direction:column;gap:3px;padding:12px 14px;text-decoration:none;color:inherit;border-right:1px solid var(--line)}
.cp2-card:last-child{border-right:0}
.cp2-card:hover,.cp2-card:focus-visible{background:var(--amberbg);outline:0}
.cp2-k{font-size:11.4px;font-weight:800;color:var(--amber)}
.cp2-n{font-size:13.6px;font-weight:800;line-height:1.45}
.cp2-u{font-size:12.2px;color:var(--mut);line-height:1.5}
.cp2-f{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:5px;font-size:12px}
.cp2-p{font-weight:800;color:var(--fg)}
.cp2-go{color:var(--steel);font-weight:700;white-space:nowrap}
.cp2-d{margin:0;padding:9px 14px;border-top:1px solid var(--line);font-size:11.4px;line-height:1.55;color:var(--mut);background:rgba(15,23,42,.02)}
@media (max-width:520px){.cp2-grid{grid-template-columns:1fr}.cp2-card{border-right:0}.cp2-card+.cp2-card{border-top:1px solid var(--line)}}
"""


def pick(title, group):
    for rx, ids in TITLE_RULES:
        if rx.search(title):
            return ids
    return GROUP_DEFAULT.get(group, ("cln", "har"))


def card_html(pid):
    cat, name, use, price, url = PRODUCTS[pid]
    return (
        '        <a class="cp2-card" href="' + url + '" target="_blank" rel="noopener noreferrer sponsored">\n'
        '          <span class="cp2-k">' + cat + '</span>\n'
        '          <b class="cp2-n">' + name + '</b>\n'
        '          <span class="cp2-u">' + use + '</span>\n'
        '          <span class="cp2-f"><span class="cp2-p">' + price + '</span>'
        '<span class="cp2-go">쿠팡에서 보기 ↗</span></span>\n'
        '        </a>\n'
    )


def block_html(ids):
    return (
        '    <aside class="cp2" aria-label="이 증상에 바로 쓰는 공구·소모품">\n'
        '      <p class="cp2-h"><span aria-hidden="true">🔧</span> 이 증상에 바로 쓰는 공구·소모품'
        '<span style="margin-left:auto;font-weight:600;color:var(--mut);font-size:11.4px">이 점검과 함께 쓰는 '
        + str(len(ids)) + '종 · 쿠팡</span></p>\n'
        '      <div class="cp2-grid">\n'
        + "".join(card_html(i) for i in ids)
        + '      </div>\n'
        '      <p class="cp2-d">' + DISCLOSURE + '</p>\n'
        '    </aside>\n\n'
    )


def main(dry=False):
    files = sorted(glob.glob(os.path.join(CODE_DIR, "*.html")))
    files = [f for f in files if not f.endswith("index.html")]
    changed, skipped, mapping = 0, 0, {}
    for path in files:
        src = open(path, encoding="utf-8").read()
        base = os.path.basename(path)
        if 'class="cp2"' in src:
            skipped += 1
            continue
        group = base.split("-")[0]
        m = re.search(r"<h1>(.*?)</h1>", src, re.S)
        title = re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else ""
        ids = pick(title, group)
        mapping[base] = (group, title, list(ids))

        anchor = '    <h2>비용·시간 참고</h2>'
        if anchor not in src:
            print("!! anchor 없음:", base)
            continue
        src = src.replace(anchor, block_html(ids) + anchor, 1)
        if ".cp2{" not in src:
            src = src.replace("</style>", CSS + "</style>", 1)
        if not dry:
            open(path, "w", encoding="utf-8").write(src)
        changed += 1

    print("changed", changed, "skipped(이미 있음)", skipped, "total", len(files))
    if dry:
        for base, (g, t, ids) in list(mapping.items())[:40]:
            print(base, g, ids, t[:40])


if __name__ == "__main__":
    main(dry="--dry-run" in sys.argv)

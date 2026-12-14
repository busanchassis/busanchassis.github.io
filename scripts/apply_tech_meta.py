#!/usr/bin/env python3
"""샤시랩 — 기술자료 검수 정보(.tech-meta) + 가이드 책 안내 + GA4 구매 전환 이벤트 적용.

2026-12-15 2차 개선. 이미 적용된 파일은 건드리지 않는다(멱등).
  python3 scripts/apply_tech_meta.py
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY_LABEL = '2026.12'

BOOKK_URL = 'https://bookk.co.kr/bookStore/6b11351570f831da4b166dd2'
KMONG_URL = 'https://kmong.com/gig/889312'

SAFETY = ('적용 차량·트레일러와 시스템 제조사에 따라 핀 배열, 퓨즈 용량, 자기진단 기준, '
          '운행 가능 여부가 달라질 수 있습니다. 실제 작업 전 해당 차량·부품사의 '
          '공식 기술문서와 안전 절차를 우선 확인하세요.')

# /code/ 그룹(파일 접두어)별 적용 범위·규격
SCOPE_BY_GROUP = {
    'lamp': '24V 등화·경고등 표시 회로 (ISO 1185 24N/24S · ISO 12098 15핀)',
    'sensor': 'ABS/EBS 휠스피드 센서·톤휠 (ISO 7638 전원 계통)',
    'valve': 'ABS/EBS 모듈레이터·릴레이밸브 등 공압 제어부 (ISO 7638 전원)',
    'power': 'ISO 7638 7핀 · ISO 1185 24N/24S · ISO 12098 15핀 전원·핀맵',
    'ecu': 'WABCO TEBS-E ECU 진단 코드 (ISO 7638 전원 · ISO 11992 CAN)',
    'can': 'ISO 11992-2 CAN 125 kbit/s (ISO 7638 6·7번 핀)',
    'height': 'LSV·높이센서·축하중 공압 현가 계통',
    'lift': '리프팅축 제어·축하중 배분 (WABCO TEBS-E · 공압 현가)',
    'prs': '공압 제동 계통 압력·에어라인 (10분 누기 시험 기준)',
    'fmi': 'SPN·FMI 고장코드 해석 (ISO 11992 · 제조사 진단기 표기)',
    'blink': '블링크(점멸) 코드 자기진단 표시 (ABS/EBS 계통)',
    'knorr': 'Knorr-Bremse TEBS 계통 (ISO 7638 전원)',
    'haldex': 'Haldex EB+ 계통 (ISO 7638 전원)',
    'abs': 'ABS 계통 — 휠스피드·모듈레이터 (ISO 7638 전원)',
    'susp': '에어서스(ECAS) 높이·압력 제어 계통',
    'brake': '공압 제동 계통 (챔버·슬랙 어저스터·라이닝)',
    'align': '액슬 얼라이먼트·킹핀·축간 기준 (제조사 허용오차)',
    'frame': '프레임·랜딩기어·트위스트락 구조·체결',
}

# /guide/ 문서별 적용 범위·규격
SCOPE_BY_GUIDE = {
    'wabco-tebs-e-codes': 'WABCO TEBS-E 진단 코드 (ISO 7638 전원 · ISO 11992 CAN)',
    'abs-sensor-assignment': 'ABS/EBS 휠스피드 센서 할당 · ISO 7638 전원 계통',
    '7pin-15pin-lighting': 'ISO 1185 24N/24S · ISO 12098 15핀 등화 배선',
    'air-leak-check': '공압 제동 계통 에어 누기 (제동·공급 라인)',
    'winter-air-dryer': '공압 계통 에어드라이어·에어탱크 (동절기)',
    'lifting-axle-malfunction': '리프팅축(가변축) 제어·축하중 (WABCO TEBS-E · 공압 현가)',
    'hub-bearing-torque': '수입축 BPW·SAF·ROR 허브 베어링·액슬 너트 토크',
    'brake-lining-chamber': '공압 제동 계통 (라이닝·슬랙 어저스터·스프링 챔버)',
    'periodic-inspection-prep': '피견인자동차(트레일러) 정기검사 제동·등화·타이어 기준',
    'knorr-haldex-tebs': 'Knorr TEBS · Haldex EB+ · WABCO TEBS-E 비교 (ISO 7638)',
    'twistlock-kingpin-check': '트위스트락·킹핀·랜딩기어 구조·체결',
    'iso7638-can-troubleshooting': 'ISO 7638 7핀 전원 · ISO 11992-2 CAN 125 kbit/s',
}

TECH_META_CSS = """/* ---------- 기술자료 검수 정보 (tech-meta) ---------- */
.tech-meta{margin:16px 0 20px;border:1px solid var(--bd);border-radius:10px;background:var(--card);overflow:hidden;box-shadow:none}
.tech-meta .tm-h{display:flex;align-items:center;gap:7px;margin:0;padding:8px 13px;background:var(--code);border-bottom:1px solid var(--line);font-size:12px;font-weight:800;letter-spacing:.02em;color:var(--mut)}
.tech-meta .tm-h .tm-dot{width:6px;height:6px;border-radius:50%;background:var(--steel);flex:0 0 6px}
.tech-meta dl{display:grid;grid-template-columns:124px 1fr;margin:0}
.tech-meta dt{margin:0;padding:8px 12px;border-bottom:1px solid var(--line);font-size:12.5px;font-weight:700;color:var(--mut);background:rgba(15,23,42,.02);white-space:nowrap}
.tech-meta dd{margin:0;padding:8px 13px;border-bottom:1px solid var(--line);font-size:13.5px;line-height:1.6;color:var(--fg)}
.tech-meta .tm-safe{margin:0;padding:10px 13px;background:var(--amberbg);font-size:12.6px;line-height:1.62;color:var(--mut)}
.tech-meta .tm-safe b{display:block;margin-bottom:2px;font-size:12px;font-weight:800;color:var(--amber)}
@media (max-width:520px){
  .tech-meta dl{grid-template-columns:1fr}
  .tech-meta dt{padding-bottom:0;border-bottom:0;background:none}
}
"""

BOOK_NUDGE_CSS = """/* ---------- 책 안내 (guide 하단) ---------- */
.booknudge{margin:18px 0 0;padding:13px 15px;border:1px solid var(--bd);border-left:3px solid var(--amber);border-radius:9px;background:var(--card)}
.booknudge .bn-k{margin:0 0 3px;font-size:12px;font-weight:800;color:var(--amber)}
.booknudge .bn-d{margin:0 0 9px;font-size:12.5px;line-height:1.6;color:var(--mut)}
.booknudge .bn-l{display:flex;flex-wrap:wrap;gap:7px;margin:0}
.booknudge .bn-l a{display:inline-block;padding:7px 11px;border:1px solid var(--bd);border-radius:7px;background:var(--code);color:var(--fg);font-size:12.5px;font-weight:700;text-decoration:none}
.booknudge .bn-l a:hover{border-color:var(--amber);color:var(--amber)}
"""

GA_CLICK_JS = """<script id="clGaOutbound">
/* GA4 구매 전환 — 책·제휴 링크 클릭만 집계합니다. 링크 이동은 그대로입니다. */
(function(){
  var MAP = [["bookk.co.kr","bookk_click"],["kmong.com","kmong_click"],["link.coupang.com","coupang_click"]];
  document.addEventListener("click", function(ev){
    var a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if(!a) return;
    var href = a.getAttribute("href") || "";
    for(var i=0;i<MAP.length;i++){
      if(href.indexOf(MAP[i][0]) === -1) continue;
      try{
        if (typeof gtag !== "function") return;
        gtag("event", MAP[i][1], {
          link_domain: MAP[i][0],
          link_url: href,
          link_text: (a.textContent || "").replace(/\s+/g, " ").trim().slice(0, 80),
          page_path: location.pathname,
          transport_type: "beacon"
        });
      }catch(e){}
      return;
    }
  }, true);
})();
</script>
"""


def tech_meta_html(scope):
    return (
        '<aside class="tech-meta" aria-label="기술자료 검수 정보">\n'
        '      <p class="tm-h"><span class="tm-dot" aria-hidden="true"></span>기술자료 검수 정보</p>\n'
        '      <dl>\n'
        f'        <dt>최종 검수일</dt><dd>{TODAY_LABEL}</dd>\n'
        f'        <dt>적용 범위·규격</dt><dd>{scope}</dd>\n'
        '      </dl>\n'
        f'      <p class="tm-safe"><b>안전 주의</b>{SAFETY}</p>\n'
        '    </aside>'
    )


def book_nudge_html():
    return (
        '<aside class="booknudge" aria-label="샤시랩 책 안내">\n'
        '      <p class="bn-k">이 내용을 책 한 권으로 정리했습니다</p>\n'
        '      <p class="bn-d">현장에서 펴놓고 보는 종이책(15,000원)과 결제 후 바로 내려받는 PDF 전자책(67쪽, 19,000원)이 있습니다.</p>\n'
        '      <p class="bn-l">'
        f'<a href="{BOOKK_URL}" target="_blank" rel="noopener noreferrer">📘 종이책 · 부크크</a>'
        f'<a href="{KMONG_URL}" target="_blank" rel="noopener noreferrer">📗 전자책 · 크몽</a>'
        '</p>\n'
        '    </aside>'
    )


def add_css(text, css):
    """head의 <style> 블록 끝에 CSS를 붙인다."""
    i = text.find('</style>')
    assert i != -1, 'style block not found'
    return text[:i] + css + text[i:]


def add_js(text, js):
    i = text.rfind('</body>')
    assert i != -1, 'body end not found'
    return text[:i] + js + text[i:]


def first_para_after(text, marker):
    """marker(예: '<p class="lead">')로 시작하는 첫 문단 뒤에 삽입."""
    m = re.search(re.escape(marker) + r'.*?</p>\n', text, re.S)
    assert m, f'marker not found: {marker}'
    return m


def process(path, scope, kind):
    with open(path, encoding='utf-8') as f:
        text = f.read()
    changed = False

    if '.tech-meta{' not in text:
        text = add_css(text, TECH_META_CSS + (BOOK_NUDGE_CSS if kind == 'guide' else ''))
        changed = True

    if 'class="tech-meta"' not in text:
        marker = '<p class="lead">' if kind == 'code' else '<p class="meta">'
        m = first_para_after(text, marker)
        block = '    ' + tech_meta_html(scope) + '\n'
        text = text[:m.end()] + block + text[m.end():]
        changed = True

    if kind == 'guide' and 'class="booknudge"' not in text:
        m = re.search(r'<p class="disclaimer">.*?</p>\n', text, re.S)
        assert m, f'disclaimer not found: {path}'
        text = text[:m.end()] + '    ' + book_nudge_html() + '\n' + text[m.end():]
        changed = True

    if 'id="clGaOutbound"' not in text:
        text = add_js(text, GA_CLICK_JS)
        changed = True

    if changed:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
    return changed


def main():
    n_code = n_guide = 0
    for path in sorted(glob.glob(os.path.join(ROOT, 'code', '*.html'))):
        name = os.path.basename(path)
        if name == 'index.html':
            continue
        group = name.split('-')[0]
        scope = SCOPE_BY_GROUP[group]
        if process(path, scope, 'code'):
            n_code += 1

    for path in sorted(glob.glob(os.path.join(ROOT, 'guide', '*.html'))):
        name = os.path.splitext(os.path.basename(path))[0]
        if name == 'index':
            continue
        scope = SCOPE_BY_GUIDE[name]
        if process(path, scope, 'guide'):
            n_guide += 1

    print(f'code pages updated: {n_code}')
    print(f'guide pages updated: {n_guide}')


if __name__ == '__main__':
    main()

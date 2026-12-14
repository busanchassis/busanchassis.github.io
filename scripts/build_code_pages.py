import json
import os
import re
import html as html_lib
import zipfile
from xml.etree import ElementTree as ET
from bs4 import BeautifulSoup

BASE_DIR = 'artifacts/file_generation/ttl=63d/intermediate/work/repo-bs'
STAGE_DIR = 'artifacts/file_generation/ttl=63d/intermediate/pkg'
OUT_ZIP = 'artifacts/file_generation/ttl=63d/output/chassislab-code-pages.zip'
TODAY = '2026-12-15'

GROUP_NAMES = {
    'lamp': '경고등',
    'sensor': '휠스피드',
    'valve': '밸브',
    'power': '전원·핀맵',
    'ecu': 'TEBS-E',
    'can': 'CAN',
    'height': 'LSV·높이',
    'lift': '리프팅축',
    'prs': '압력·에어',
    'fmi': 'FMI',
    'blink': '블링크',
    'knorr': 'Knorr',
    'haldex': 'Haldex',
    'abs': 'ABS',
    'susp': '에어서스',
    'brake': '브레이크',
    'align': '얼라이먼트·액슬',
    'frame': '프레임·랜딩기어',
}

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

SAFETY_NOTICE = (
    '적용 차량·트레일러와 시스템 제조사에 따라 핀 배열, 퓨즈 용량, 자기진단 기준, '
    '운행 가능 여부가 달라질 수 있습니다. 실제 작업 전 해당 차량·부품사의 '
    '공식 기술문서와 안전 절차를 우선 확인하세요.'
)


def tech_meta_html(g):
    scope = SCOPE_BY_GROUP.get(g, '해당 계통 현장 참고치')
    return f"""<aside class="tech-meta" aria-label="기술자료 검수 정보">
      <p class="tm-h"><span class="tm-dot" aria-hidden="true"></span>기술자료 검수 정보</p>
      <dl>
        <dt>최종 검수일</dt><dd>2026.12</dd>
        <dt>적용 범위·규격</dt><dd>{e(scope)}</dd>
      </dl>
      <p class="tm-safe"><b>안전 주의</b>{e(SAFETY_NOTICE)}</p>
    </aside>"""


COMMON_CSS = """
:root{
  --bg:#F6F8FB; --fg:#0F172A; --mut:#52627A; --bd:#D6DEE9; --card:#FFFFFF;
  --navy:#0F172A; --steel:#2E6CA4; --steelbg:#EAF2FA; --amber:#A96A11; --amberbg:#FFF6E5;
  --red:#B91C1C; --redbg:#FEF2F2; --code:#EEF3F9; --line:#E4EAF2;
  --shadow:0 1px 2px rgba(15,23,42,.05),0 8px 24px rgba(15,23,42,.05);
}
@media (prefers-color-scheme: dark){
  :root{
    --bg:#0A111D; --fg:#E4EAF3; --mut:#9AA9BF; --bd:#26324A; --card:#111A2B;
    --navy:#070D18; --steel:#7FB2E5; --steelbg:#132133; --amber:#F2B24A; --amberbg:#241C0D;
    --red:#F87171; --redbg:#2A1215; --code:#0E1727; --line:#1D2942;
    --shadow:0 1px 2px rgba(0,0,0,.4);
  }
}
html[data-theme="light"]{
  --bg:#F6F8FB; --fg:#0F172A; --mut:#52627A; --bd:#D6DEE9; --card:#FFFFFF;
  --navy:#0F172A; --steel:#2E6CA4; --steelbg:#EAF2FA; --amber:#A96A11; --amberbg:#FFF6E5;
  --red:#B91C1C; --redbg:#FEF2F2; --code:#EEF3F9; --line:#E4EAF2;
}
html[data-theme="dark"]{
  --bg:#0A111D; --fg:#E4EAF3; --mut:#9AA9BF; --bd:#26324A; --card:#111A2B;
  --navy:#070D18; --steel:#7FB2E5; --steelbg:#132133; --amber:#F2B24A; --amberbg:#241C0D;
  --red:#F87171; --redbg:#2A1215; --code:#0E1727; --line:#1D2942;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{
  margin:0;background:var(--bg);color:var(--fg);
  font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif;
  line-height:1.72;font-size:16px;word-break:keep-all;overflow-wrap:break-word;
}
a{color:var(--steel)}
.top{position:sticky;top:0;z-index:20;background:var(--navy);border-bottom:1px solid rgba(255,255,255,.08)}
.top-in{max-width:880px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:12px}
.brand{display:flex;align-items:center;gap:8px;text-decoration:none;color:#fff;font-weight:800;letter-spacing:-.2px;white-space:nowrap}
.brand .mark{display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:7px;background:#F2B24A;color:#0F172A;font-size:13px;font-weight:900}
.top-nav{margin-left:auto;display:flex;align-items:center;gap:12px;font-size:13.5px}
.top-nav a{color:#CBD5E1;text-decoration:none;white-space:nowrap}
.top-nav a:hover,.top-nav a.on{color:#fff;font-weight:700}
.tbtn{background:none;border:1px solid rgba(255,255,255,.22);color:#E2E8F0;border-radius:7px;padding:4px 9px;font-size:12.5px;cursor:pointer;white-space:nowrap}
.wrap{max-width:880px;margin:0 auto;padding:20px 16px 56px}
.crumb{font-size:13px;color:var(--mut);margin-bottom:14px;display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.crumb a{color:var(--mut);text-decoration:none}
.crumb a:hover{text-decoration:underline}
.card{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:22px 20px;box-shadow:var(--shadow)}
.badges{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.badge{display:inline-block;padding:3px 9px;border-radius:6px;font-size:12px;font-weight:700;background:var(--steelbg);color:var(--steel)}
.badge.code{background:var(--amberbg);color:var(--amber);font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.badge.src{background:var(--code);color:var(--mut);font-weight:600}
h1{margin:0 0 12px;font-size:24px;line-height:1.35;letter-spacing:-.4px}
.lead{margin:0 0 18px;font-size:16px;color:var(--fg);background:var(--code);padding:14px 16px;border-radius:10px;border-left:3px solid var(--steel)}
h2{margin:24px 0 10px;font-size:17px;line-height:1.4;border-bottom:1px solid var(--line);padding-bottom:6px}
p{margin:0 0 12px}
ol.steps{margin:0 0 14px;padding-left:20px}
ol.steps li{margin-bottom:8px}
.box{padding:14px 16px;border-radius:10px;margin:14px 0;font-size:15px}
.box.judge{background:var(--steelbg);border-left:3px solid var(--steel)}
.box.safe{background:var(--amberbg);border-left:3px solid var(--amber)}
.box strong{display:block;font-size:13px;margin-bottom:4px;letter-spacing:.2px}
.meta-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:14px 0}
.meta-item{background:var(--code);padding:12px 14px;border-radius:10px;font-size:14.5px}
.meta-item span{display:block;font-size:12px;font-weight:700;color:var(--mut);margin-bottom:3px}
table.ref{width:100%;border-collapse:collapse;margin:12px 0;font-size:14px}
table.ref th,table.ref td{border:1px solid var(--bd);padding:8px 10px;text-align:left;vertical-align:top}
table.ref th{background:var(--code);font-weight:700}
ul.parts{margin:8px 0 14px;padding-left:18px;font-size:14.5px}
ul.parts li{margin-bottom:5px}
ul.parts code{background:var(--code);padding:2px 6px;border-radius:5px;font-size:13px}
.rel{margin-top:26px;padding-top:18px;border-top:1px solid var(--line)}
.rel h2{margin-top:0;border-bottom:0;padding-bottom:0;font-size:16px}
.rel-list{list-style:none;margin:10px 0 0;padding:0;display:grid;gap:8px}
.rel-list a{display:flex;justify-content:space-between;gap:10px;align-items:center;padding:10px 12px;border:1px solid var(--bd);border-radius:10px;text-decoration:none;color:var(--fg);background:var(--bg);font-size:14.5px;font-weight:600}
.rel-list a:hover{border-color:var(--steel);color:var(--steel)}
.rel-list a span{font-size:12px;color:var(--mut);font-weight:500;white-space:nowrap}
.disclaimer{margin:22px 0 0;padding:12px 14px;border-radius:10px;background:var(--code);font-size:13px;color:var(--mut);line-height:1.6}
.cta{margin-top:18px;text-align:center}
.cta a{display:inline-flex;align-items:center;gap:8px;padding:13px 22px;border-radius:11px;background:var(--navy);color:#fff;text-decoration:none;font-weight:700;font-size:15px}
.foot{border-top:1px solid var(--bd);background:var(--card);padding:26px 16px 40px;font-size:13px;color:var(--mut)}
.foot-in{max-width:880px;margin:0 auto}
.fnav{list-style:none;margin:0 0 12px;padding:0;display:flex;flex-wrap:wrap;gap:14px}
.fnav a{color:var(--fg);text-decoration:none;font-weight:600}
.chips{display:flex;flex-wrap:wrap;gap:7px;margin:14px 0 18px}
.chip{display:inline-block;padding:5px 11px;border:1px solid var(--bd);border-radius:999px;font-size:13px;font-weight:600;text-decoration:none;color:var(--fg);background:var(--card)}
.chip:hover{border-color:var(--steel);color:var(--steel)}
.search-box{width:100%;padding:11px 14px;border:1px solid var(--bd);border-radius:10px;background:var(--card);color:var(--fg);font-size:15px;margin-bottom:10px}
.grp-sec{margin-top:26px}
.grp-sec h2{display:flex;justify-content:space-between;align-items:center}
.grp-sec h2 span{font-size:13px;color:var(--mut);font-weight:600}
@media (max-width:600px){
  .card{padding:18px 14px}
  h1{font-size:21px}
  .meta-grid{grid-template-columns:1fr}
  .top-nav{gap:8px;font-size:12.5px}
  .tech-meta dl{grid-template-columns:1fr}
  .tech-meta dt{padding-bottom:0;border-bottom:0;background:none}
}
/* ---------- 기술자료 검수 정보 (tech-meta) ---------- */
.tech-meta{margin:16px 0 20px;border:1px solid var(--bd);border-radius:10px;background:var(--card);overflow:hidden}
.tech-meta .tm-h{display:flex;align-items:center;gap:7px;margin:0;padding:8px 13px;background:var(--code);border-bottom:1px solid var(--line);font-size:12px;font-weight:800;letter-spacing:.02em;color:var(--mut)}
.tech-meta .tm-h .tm-dot{width:6px;height:6px;border-radius:50%;background:var(--steel);flex:0 0 6px}
.tech-meta dl{display:grid;grid-template-columns:124px 1fr;margin:0}
.tech-meta dt{margin:0;padding:8px 12px;border-bottom:1px solid var(--line);font-size:12.5px;font-weight:700;color:var(--mut);background:rgba(15,23,42,.02);white-space:nowrap}
.tech-meta dd{margin:0;padding:8px 13px;border-bottom:1px solid var(--line);font-size:13.5px;line-height:1.6;color:var(--fg)}
.tech-meta .tm-safe{margin:0;padding:10px 13px;background:var(--amberbg);font-size:12.6px;line-height:1.62;color:var(--mut)}
.tech-meta .tm-safe b{display:block;margin-bottom:2px;font-size:12px;font-weight:800;color:var(--amber)}
"""

HEAD_COMMON = """<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0F172A">
<meta property="og:type" content="article">
<meta property="og:site_name" content="샤시랩">
<meta property="og:image" content="https://chassislab.kr/assets/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="robots" content="index, follow">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-9231361252632491" crossorigin="anonymous"></script>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-BP99NBV4GL"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
  gtag('config', 'G-BP99NBV4GL');
</script>"""

HEADER_HTML = """<header class="top">
  <div class="top-in">
    <a class="brand" href="/"><span class="mark">샤시</span><span>샤시랩</span></a>
    <nav class="top-nav" aria-label="주 메뉴">
      <a href="/">진단 앱</a>
      <a href="/code/" class="on">고장코드</a>
      <a href="/guide/">기술 가이드</a>
      <button class="tbtn" id="themeBtn" type="button" aria-label="화면 테마 전환">테마</button>
    </nav>
  </div>
</header>"""

FOOTER_HTML = """<footer class="foot">
  <div class="foot-in">
    <ul class="fnav">
      <li><a href="/">홈</a></li>
      <li><a href="/code/">고장코드 목록</a></li>
      <li><a href="/guide/">기술 가이드</a></li>
      <li><a href="/about.html">소개</a></li>
      <li><a href="/contact.html">문의</a></li>
      <li><a href="/privacy.html">개인정보처리방침</a></li>
    </ul>
    <p>샤시랩(Chassis Lab) — 트레일러·컨테이너 샤시 정비 필드 노트. 게시한 수치와 주기는 현장 참고치이며, 차량 제조사·부품사 매뉴얼이 우선합니다.</p>
    <p>© 2026 샤시랩 (Chassis Lab). All rights reserved.</p>
  </div>
</footer>
<script>
(function(){
  try{
    var s=localStorage.getItem('cl.theme');
    if(s==='light'||s==='dark') document.documentElement.setAttribute('data-theme',s);
  }catch(e){}
  var b=document.getElementById('themeBtn');
  if(!b) return;
  b.addEventListener('click',function(){
    var cur=document.documentElement.getAttribute('data-theme');
    if(!cur) cur = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    var next = cur==='dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme',next);
    try{ localStorage.setItem('cl.theme',next); }catch(e){}
  });
})();
</script>"""


def e(val):
    return html_lib.escape(str(val or ''), quote=True)


def render_code_page(item, same_group_items):
    slug = item['slug']
    g = item['g']
    gname = GROUP_NAMES.get(g, g)
    code_label = item['c']
    alt_code = item.get('a', '')
    title_text = item['t']
    src = item.get('src', '현장 기준')
    desc = item['m']
    if len(desc) > 155:
        meta_desc = desc[:152].rstrip() + '...'
    else:
        meta_desc = desc

    page_title = f"{title_text} ({code_label}) — 샤시랩 고장코드"
    url = f"https://chassislab.kr/code/{slug}.html"

    ld_json = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "headline": title_text,
                "description": meta_desc,
                "inLanguage": "ko",
                "mainEntityOfPage": url,
                "author": {"@type": "Organization", "name": "샤시랩 (Chassis Lab)", "url": "https://chassislab.kr/"},
                "publisher": {"@type": "Organization", "name": "샤시랩 (Chassis Lab)", "url": "https://chassislab.kr/"},
                "dateModified": TODAY,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": "https://chassislab.kr/"},
                    {"@type": "ListItem", "position": 2, "name": "고장코드 목록", "item": "https://chassislab.kr/code/"},
                    {"@type": "ListItem", "position": 3, "name": gname, "item": f"https://chassislab.kr/code/#{g}"},
                    {"@type": "ListItem", "position": 4, "name": title_text, "item": url},
                ],
            },
        ],
    }

    steps_html = "\n".join(f"      <li>{e(step)}</li>" for step in item.get('s', []))

    tbl_html = ""
    if item.get('tbl'):
        th = "".join(f"<th>{e(h)}</th>" for h in item['tbl'].get('h', []))
        rows = "\n".join(
            "        <tr>" + "".join(f"<td>{e(cell)}</td>" for cell in row) + "</tr>"
            for row in item['tbl'].get('r', [])
        )
        tbl_html = f"""
    <h2>참고 기준표</h2>
    <table class="ref">
      <thead><tr>{th}</tr></thead>
      <tbody>
{rows}
      </tbody>
    </table>"""

    parts_html = ""
    if item.get('pt'):
        pli = "\n".join(
            f"      <li><b>{e(pt.get('n'))}</b> · <code>{e(pt.get('p'))}</code>"
            + (f" — {e(pt.get('note'))}" if pt.get('note') else "")
            + "</li>"
            for pt in item['pt']
        )
        parts_html = f"""
    <h2>관련 부품</h2>
    <ul class="parts">
{pli}
    </ul>"""

    p_val = item.get('p') or '현장 상태 및 부품에 따라 상이'
    h_val = item.get('h') or '현장 확인 필요'

    rel_items = [x for x in same_group_items if x['slug'] != slug]
    rel_html = ""
    if rel_items:
        rli = "\n".join(
            f'        <li><a href="/code/{e(x["slug"])}.html">{e(x["t"])}<span>{e(x["c"])}</span></a></li>'
            for x in rel_items
        )
        rel_html = f"""
    <div class="rel">
      <h2>같은 계통({e(gname)}) 항목</h2>
      <ul class="rel-list">
{rli}
      </ul>
    </div>"""

    alt_badge = f'<span class="badge src">{e(alt_code)}</span>' if alt_code else ''
    tech_meta = tech_meta_html(g)

    return f"""<!doctype html>
<html lang="ko">
<head>
{HEAD_COMMON}
<title>{e(page_title)}</title>
<meta name="description" content="{e(meta_desc)}">
<link rel="canonical" href="{e(url)}">
<meta property="og:title" content="{e(page_title)}">
<meta property="og:description" content="{e(meta_desc)}">
<meta property="og:url" content="{e(url)}">
<style>{COMMON_CSS}</style>
<script type="application/ld+json">{json.dumps(ld_json, ensure_ascii=False)}</script>
</head>
<body>
{HEADER_HTML}
<main class="wrap">
  <nav class="crumb" aria-label="경로">
    <a href="/">홈</a><span>›</span>
    <a href="/code/">고장코드 목록</a><span>›</span>
    <a href="/code/#{e(g)}">{e(gname)}</a>
  </nav>
  <article class="card">
    <div class="badges">
      <span class="badge">{e(gname)}</span>
      <span class="badge code">{e(code_label)}</span>
      {alt_badge}
      <span class="badge src">{e(src)}</span>
    </div>
    <h1>{e(title_text)}</h1>
    <p class="lead">{e(item['m'])}</p>
    {tech_meta}

    <h2>원인 순서</h2>
    <p>{e(item['w'])}</p>

    <h2>점검 순서</h2>
    <ol class="steps">
{steps_html}
    </ol>
{tbl_html}
{parts_html}
    <div class="box judge">
      <strong>운행 판단</strong>
      {e(item['e'])}
    </div>

    <div class="box safe">
      <strong>작업 전 안전</strong>
      {e(item['sf'])}
    </div>

    <h2>비용·시간 참고</h2>
    <div class="meta-grid">
      <div class="meta-item"><span>예상 비용 참고</span>{e(p_val)}</div>
      <div class="meta-item"><span>예상 작업 시간</span>{e(h_val)}</div>
    </div>
{rel_html}
    <p class="disclaimer">이 페이지의 수치와 판정 기준은 현장 참고치입니다. 차종·축 형번·부품 세대에 따라 값이 다르므로 작업 전 차량 명판과 제조사·부품사 매뉴얼을 확인하십시오. 제동·에어 계통의 분해와 교체는 장비와 안전 규정이 갖춰진 곳에서 진행해야 합니다.</p>
  </article>
  <div class="cta"><a href="/">샤시랩 자가진단 앱 열기 <b>→</b></a></div>
</main>
{FOOTER_HTML}
</body>
</html>
"""


def render_index_page(codes, grouped):
    title_text = "트레일러·컨테이너 샤시 고장코드 전체 목록 — 샤시랩"
    meta_desc = f"WABCO TEBS-E, Knorr, Haldex, ISO 7638 전원·핀맵, 에어서스, 리프팅축, 브레이크, 얼라이먼트 등 고장코드·증상 {len(codes)}건 전체 목록."
    url = "https://chassislab.kr/code/"

    chips_html = "\n".join(
        f'    <a class="chip" href="#{e(g)}">{e(GROUP_NAMES.get(g, g))} ({len(items)})</a>'
        for g, items in grouped.items()
    )

    sections = []
    for g, items in grouped.items():
        gname = GROUP_NAMES.get(g, g)
        lis = "\n".join(
            f'      <li data-q="{e((it["c"] + " " + it["t"] + " " + it.get("k","")).lower())}"><a href="/code/{e(it["slug"])}.html">{e(it["t"])}<span>{e(it["c"])}</span></a></li>'
            for it in items
        )
        sections.append(f"""  <section class="grp-sec" id="{e(g)}">
    <h2>{e(gname)} <span>{len(items)}건</span></h2>
    <ul class="rel-list">
{lis}
    </ul>
  </section>""")

    sections_html = "\n".join(sections)

    ld_json = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title_text,
        "description": meta_desc,
        "url": url,
        "inLanguage": "ko",
        "numberOfItems": len(codes),
    }

    return f"""<!doctype html>
<html lang="ko">
<head>
{HEAD_COMMON}
<title>{e(title_text)}</title>
<meta name="description" content="{e(meta_desc)}">
<link rel="canonical" href="{e(url)}">
<meta property="og:title" content="{e(title_text)}">
<meta property="og:description" content="{e(meta_desc)}">
<meta property="og:url" content="{e(url)}">
<style>{COMMON_CSS}</style>
<script type="application/ld+json">{json.dumps(ld_json, ensure_ascii=False)}</script>
</head>
<body>
{HEADER_HTML}
<main class="wrap">
  <nav class="crumb" aria-label="경로">
    <a href="/">홈</a><span>›</span>
    <span>고장코드 목록</span>
  </nav>
  <article class="card">
    <h1>트레일러·샤시 고장코드 전체 목록 ({len(codes)}건)</h1>
    <p class="lead">현장에서 자주 만나는 경고등·SPN/FMI·블링크 코드와 에어서스·리프팅축·브레이크·얼라이먼트 증상을 항목별 페이지로 정리했습니다.</p>
    <input class="search-box" id="codeFilter" type="search" placeholder="코드 번호, 증상, 키워드로 걸러보기 (예: 251, 황색등, 에어갭, 7핀)">
    <div class="chips">
{chips_html}
    </div>
{sections_html}
  </article>
  <div class="cta"><a href="/">샤시랩 자가진단 앱 열기 <b>→</b></a></div>
</main>
{FOOTER_HTML}
<script>
(function(){{
  var inp=document.getElementById('codeFilter');
  if(!inp) return;
  inp.addEventListener('input',function(){{
    var q=(inp.value||'').trim().toLowerCase();
    var secs=document.querySelectorAll('.grp-sec');
    for(var i=0;i<secs.length;i++){{
      var lis=secs[i].querySelectorAll('li');
      var vis=0;
      for(var j=0;j<lis.length;j++){{
        var hay=lis[j].getAttribute('data-q')||'';
        var ok=!q||hay.indexOf(q)!==-1;
        lis[j].style.display=ok?'':'none';
        if(ok) vis++;
      }}
      secs[i].style.display=vis>0?'':'none';
    }}
  }});
}})();
</script>
</body>
</html>
"""


def main():
    with open(f'{BASE_DIR}/index.html', 'r', encoding='utf-8') as f:
        index_html = f.read()

    m = re.search(r'var CODES = (\[.*?\n\]);', index_html, re.S)
    assert m, 'CODES array not found in index.html'
    codes = json.loads(m.group(1))

    counts = {}
    grouped = {}
    slug_records = []
    for item in codes:
        g = item['g']
        counts[g] = counts.get(g, 0) + 1
        slug = f"{g}-{counts[g]:02d}"
        item['slug'] = slug
        grouped.setdefault(g, []).append(item)
        slug_records.append({
            'slug': slug,
            'g': g,
            'group_name': GROUP_NAMES.get(g, g),
            'c': item['c'],
            't': item['t'],
            'url': f'/code/{slug}.html',
        })

    # Prepare staging dir
    if os.path.exists(STAGE_DIR):
        import shutil
        shutil.rmtree(STAGE_DIR)
    os.makedirs(f'{STAGE_DIR}/code', exist_ok=True)
    os.makedirs(f'{STAGE_DIR}/data', exist_ok=True)
    os.makedirs(f'{STAGE_DIR}/scripts', exist_ok=True)
    os.makedirs(os.path.dirname(OUT_ZIP), exist_ok=True)

    # Write individual pages
    for item in codes:
        html_out = render_code_page(item, grouped[item['g']])
        with open(f'{STAGE_DIR}/code/{item["slug"]}.html', 'w', encoding='utf-8') as f:
            f.write(html_out)

    # Write code/index.html
    with open(f'{STAGE_DIR}/code/index.html', 'w', encoding='utf-8') as f:
        f.write(render_index_page(codes, grouped))

    # Write data/code_slugs.json
    with open(f'{STAGE_DIR}/data/code_slugs.json', 'w', encoding='utf-8') as f:
        json.dump(slug_records, f, ensure_ascii=False, indent=2)

    # Update sitemap.xml
    with open(f'{BASE_DIR}/sitemap.xml', 'r', encoding='utf-8') as f:
        sm_text = f.read()
    root = ET.fromstring(sm_text)
    ns = {'sm': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
    ET.register_namespace('', 'http://www.sitemaps.org/schemas/sitemap/0.9')
    existing_locs = {el.text for el in root.findall('sm:url/sm:loc', ns)}

    def add_url(loc, priority, changefreq='monthly'):
        if loc in existing_locs:
            return
        u = ET.SubElement(root, '{http://www.sitemaps.org/schemas/sitemap/0.9}url')
        ET.SubElement(u, '{http://www.sitemaps.org/schemas/sitemap/0.9}loc').text = loc
        ET.SubElement(u, '{http://www.sitemaps.org/schemas/sitemap/0.9}lastmod').text = TODAY
        ET.SubElement(u, '{http://www.sitemaps.org/schemas/sitemap/0.9}changefreq').text = changefreq
        ET.SubElement(u, '{http://www.sitemaps.org/schemas/sitemap/0.9}priority').text = priority

    add_url('https://chassislab.kr/code/', '0.9', 'weekly')
    for rec in slug_records:
        add_url(f'https://chassislab.kr{rec["url"]}', '0.8', 'monthly')

    ET.indent(root, space='  ')
    with open(f'{STAGE_DIR}/sitemap.xml', 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        f.write(ET.tostring(root, encoding='unicode'))
        f.write('\n')

    # Update index.html footer link
    target_anchor = '<a href="/guide/">기술 가이드</a>'
    if '<a href="/code/">고장코드 목록</a>' not in index_html:
        assert target_anchor in index_html, 'Footer anchor not found in index.html'
        updated_index = index_html.replace(
            target_anchor,
            '<a href="/code/">고장코드 목록</a> · ' + target_anchor,
            1,
        )
    else:
        updated_index = index_html

    with open(f'{STAGE_DIR}/index.html', 'w', encoding='utf-8') as f:
        f.write(updated_index)

    # Copy build script itself into scripts/build_code_pages.py for reproducibility
    with open(__file__, 'r', encoding='utf-8') as sf:
        script_src = sf.read()
    with open(f'{STAGE_DIR}/scripts/build_code_pages.py', 'w', encoding='utf-8') as df:
        df.write(script_src)

    # Package zip
    with zipfile.ZipFile(OUT_ZIP, 'w', zipfile.ZIP_DEFLATED) as zf:
        for dirpath, _, filenames in os.walk(STAGE_DIR):
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, STAGE_DIR)
                zf.write(full, rel)

    # Validation
    titles = set()
    html_files = [f'{STAGE_DIR}/code/index.html'] + [f'{STAGE_DIR}/code/{r["slug"]}.html' for r in slug_records]
    for hf in html_files:
        with open(hf, 'r', encoding='utf-8') as f:
            soup = BeautifulSoup(f.read(), 'lxml')
        t_el = soup.find('title')
        h1_el = soup.find('h1')
        desc_el = soup.find('meta', attrs={'name': 'description'})
        can_el = soup.find('link', attrs={'rel': 'canonical'})
        ld_el = soup.find('script', attrs={'type': 'application/ld+json'})
        assert t_el and t_el.text.strip(), f'Missing title in {hf}'
        assert t_el.text.strip() not in titles, f'Duplicate title in {hf}'
        titles.add(t_el.text.strip())
        assert h1_el and h1_el.text.strip(), f'Missing h1 in {hf}'
        assert desc_el and desc_el.get('content', '').strip(), f'Missing meta desc in {hf}'
        assert can_el and can_el.get('href', '').startswith('https://chassislab.kr/code/'), f'Invalid canonical in {hf}'
        assert ld_el, f'Missing JSON-LD in {hf}'
        json.loads(ld_el.string)

    # Validate sitemap.xml
    sm_parsed = ET.parse(f'{STAGE_DIR}/sitemap.xml')
    locs = sm_parsed.findall('{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc')
    print(f"Generated {len(slug_records)} code pages + 1 index page = {len(html_files)} HTML files.")
    print(f"Unique titles verified: {len(titles)}")
    print(f"Total sitemap.xml URLs: {len(locs)}")
    print(f"Zip created: {OUT_ZIP} ({os.path.getsize(OUT_ZIP)} bytes)")


if __name__ == '__main__':
    main()

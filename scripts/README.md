# 샤시랩 자동 데이터 수집

샤시랩(`chassislab.kr`)에 사람이 매번 자료를 주지 않아도 새 데이터를 모아 두는 파이프라인입니다.
GitHub Actions 가 **매주 월·목 08:00(KST)** 에 아래 두 스크립트를 돌리고, 결과를 `data/` 에 커밋합니다.

| 파일 | 역할 |
| --- | --- |
| `scripts/fetch_recalls.py` | 국토교통부 자동차리콜센터에서 화물차·트레일러·특장차 리콜/무상수리 공고를 모아 `data/recalls_pending.json` 에 쌓음 |
| `scripts/check_workshops.py` | `index.html` 의 정비소 210곳·부품 품번 108건을 점검해 `data/workshops_review.json` 으로 리포트 |
| `.github/workflows/auto-collect.yml` | 주간 스케줄 + 수동 실행, 커밋, 검수 Issue |
| `data/recalls_pending.json` | **검수 대기 중인 리콜 후보** (두부가 index.html 반영 후 항목 삭제) |
| `data/recalls_seen.json` | 이미 보고한 공고 ID (같은 공고가 다시 올라오지 않게) |
| `data/workshops_review.json` | 정비소·품번 확인 후보 리포트 |
| `data/last_run.json` | 마지막 실행 요약(워크플로가 Issue 생성 여부 판단에 사용) |
| `data/*_summary.md` | 실행 요약(워크플로 Step Summary·Issue 본문) |

## 수집 경로

1. **자동차리콜센터 리콜현황** `https://www.car.go.kr/ri/stat/list.do`
2. **자동차리콜센터 무상점검·수리** `https://www.car.go.kr/ri/grts/list.do`
   - 최신 페이지를 훑고, 차명 검색(`searchProductName`)으로 과거 공고까지 보완
3. **대체 경로 — 구글뉴스 RSS** (위 사이트가 차단·장애일 때 자동 전환)

두 게시판 모두 로그인 없이 열리는 공개 목록입니다. 요청 사이 1.3초 지연, 페이지 수 제한으로
상대 서버에 부담을 주지 않게 했습니다.

## 걸러내는 기준

제목·제작사·차명에 아래 말이 있을 때만 후보로 올립니다.

- 상용차·샤시: 트레일러, 화물, 특장, 덤프, 탱크로리, 견인, 카고, 윙바디, 탑차, 버스, 샤시/섀시,
  리프팅축, 가변축, 에어서스펜션, 에어브레이크, 브레이크 챔버, 휠 허브, 차축, 액슬, 킹핀, 글래드핸드
- 브랜드: 볼보트럭, 스카니아, 타타대우, 벤츠트럭, 만트럭, DAF, 이베코, 엑시언트, 트라고, 메가트럭 …

`MAN`·`DAF` 같은 영문 약어는 단어 경계로만 검사해서 `iPerformance` 같은 승용차 단어에 걸리지 않습니다.
기본 400일이 지난 공고는 새 후보에서 빼고, 개인 휴대폰 번호가 섞이면 그 항목은 저장하지 않습니다.

## 워크플로

- 스케줄: `0 23 * * 0`(월 08:00 KST), `0 23 * * 3`(목 08:00 KST)
- 수동 실행: Actions → **샤시랩 자동 수집** → Run workflow
  - `pages`: 게시판별 페이지 수(기본 8 = 40건)
  - `news_only`: car.go.kr 이 막힐 때 대체 경로만 시험
  - `dry_run`: 커밋·Issue 없이 수집만 확인
- 새 후보가 있으면 `auto-collect` 라벨의 Issue 하나에 모아 코멘트합니다.

## 반영 절차 (두부)

1. Issue 또는 `data/recalls_pending.json` 을 연다.
2. 차명·결함·시행일을 확인하고 `index.html` 리콜 데이터에 넣는다.
3. 반영한 항목을 `data/recalls_pending.json` 에서 지운다. (`recalls_seen.json` 에 ID 가 남아 다시 올라오지 않음)
4. `data/workshops_review.json` 의 확인 후보는 전화 확인 후 정비소 데이터에 반영한다.

## 직접 실행

```bash
python3 scripts/fetch_recalls.py                 # 수집 (기본 8페이지 + 차명 검색)
python3 scripts/fetch_recalls.py --dry-run       # 파일 없이 결과만
python3 scripts/fetch_recalls.py --news-only     # 대체 경로만
python3 scripts/check_workshops.py               # 정비소·품번 점검
python3 scripts/check_workshops.py --standard-csv 전국자동차정비업체표준데이터.csv
```

`--standard-csv` 는 공공데이터포털의 **전국자동차정비업체표준데이터** CSV 를 주면
공공데이터에 없는 정비소(폐업·개명 의심)와 앱에 없는 정비소(신규 후보)를 뽑습니다.
CSV 가 없으면 이 단계만 건너뜁니다.

## 알아둘 것

- `index.html`·`sw.js` 는 이 파이프라인이 **건드리지 않습니다.** 반영은 사람(두부)이 검수 후 합니다.
- 자동차리콜센터 게시판 구조가 바뀌면 수집이 0건이 되므로, 스크립트는 "전체 N건 중 0건 확인"을
  로그에 남기고, 모든 경로가 실패하면 워크플로가 실패로 표시됩니다.
- 표준 라이브러리만 씁니다(설치 단계 없음).

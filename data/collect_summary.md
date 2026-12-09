# 샤시랩 자동 수집 결과

- 실행 시각(KST): 2026-12-09T06:48:25+09:00
- 수집 경로: 리콜현황(ok), 무상점검·수리(ok)
- 새 후보: **0건** / 대기 파일 누적 12건 — **12건 모두 2026-12-09 리콜 탭(sec.10)에 반영 완료** (`data/recalls.json`)

## 대기 중인 후보 (최신순)

대기 없음. 2026-12-09 수집분 12건은 상세 공고(시정기간·조치방법·대상대수)까지 확인해
`data/recalls.json` 으로 반영했고, `index.html` sec.10 리콜·무상수리 탭에 실었다.

## 반영 방법
1. `data/recalls_pending.json` 의 항목을 검수한다(차명·결함·시행기간 확인).
2. `python3 scripts/publish_recalls.py` — 상세 공고를 받아 `data/recalls.json` 을 쓰고 `index.html` sec.10 블록을 교체한다(반영한 항목은 대기 파일에서 빠짐).
3. `sw.js` 의 `VERSION` 을 올리고 push 한다.

## 정비소·품번 점검 요약

- 정비소: 210
- 품번: 108
- 전화번호 없음: 19
- 확인 필요: 25
- 개인정보 노출: 0

자세한 내용은 `data/workshops_review.json` 참고.

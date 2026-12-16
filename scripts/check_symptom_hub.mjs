import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const app = fs.readFileSync("index.html", "utf8");
const hub = fs.readFileSync("guide/symptom-index.html", "utf8");

/* 사례·매칭·허브 문구를 고치면 아래 expected 목록도 함께 고친다. */
const expected = [
  { card: "리프팅축이 안 내려와요", query: "리프팅축이 안 내려와요", first: "리프팅축이 안 내려온다 — 솔레노이드 배기와 압력 조건" },
  { card: "에어가 새고 압력이 잘 안 차요", query: "트랙터 연결하고 에어 채우면 릴레이 밸브 밑으로 바람이 계속 새요", first: "릴레이밸브 배기구에서 계속 쉬~ 소리" },
  { card: "겨울철 에어가 막히거나 밸브가 얼어요", query: "겨울철 밸브 결빙·에어 막힘", first: "에어드라이어 카트리지 수명 초과 — 겨울 결빙의 뿌리" },
  { card: "ABS·EBS 경고등이 켜져요", query: "WABCO TEBS-E 경고등이 켜져요", first: "2017 엑시언트 + 구형 샤시(비CAN) — 적색 EBS BRAKE·트레일러 ABS 경고등 동시 점등" },
  { card: "7핀·15핀 등화가 깜빡이거나 안 들어와요", query: "7핀 소켓 꽂으면 미등과 차폭등이 깜빡거려요", first: "미등이 안 들어와요. 방향지시등도 한쪽만 안 들어오거나 깜빡임이 빨라요." },
  { card: "주차 브레이크 챔버에서 바람이 새요", query: "챔버에서 에어가 새요", first: "에어 챔버 다이어프램 파열 — 제동이 한쪽만 듣는다" },
  { card: "에어서스 한쪽이 주저앉아요", query: "에어서스 한쪽이 주저앉아요", first: "한쪽만 주저앉는다 — 에어벨로우 파열" },
  { card: "후진등과 후진부저가 작동하지 않아요", query: "후진등과 후진부저가 작동하지 않아요", first: "후진등과 후진부저가 동시에 안 들어온다 — 24S 3번 단선·트랙터 퓨즈·부저 접지" },
  { card: "허브에서 열·소음이 나거나 그리스가 보여요", query: "허브에서 열과 소음이 나고 그리스가 샙니다", first: "주행 중 우웅~ 소리와 허브 발열, 실에서 그리스가 샌다" },
  { card: "트위스트락이 안 잠기거나 랜딩기어가 뻑뻑해요", query: "트위스트락이 안 잠기거나 랜딩기어가 뻑뻑해요", first: "랜딩기어가 안 올라가거나 크랭크가 헛돈다 — 고착·기어 파손" }
];

function extractArray(name) {
  const marker = "var " + name + " = [";
  const markerAt = app.indexOf(marker);
  assert.notEqual(markerAt, -1, "Could not find app data array " + name);
  const start = markerAt + marker.length - 1;
  let depth = 0;
  let quote = "";
  let escaped = false;
  for (let i = start; i < app.length; i++) {
    const ch = app[i];
    if (quote) {
      if (escaped) { escaped = false; continue; }
      if (ch === "\\") { escaped = true; continue; }
      if (ch === quote) quote = "";
      continue;
    }
    if (ch === "\"" || ch === "'" || ch === "\`") { quote = ch; continue; }
    if (ch === "[") depth++;
    else if (ch === "]" && --depth === 0) return app.slice(start, i + 1);
  }
  throw new Error("Unclosed app data array " + name);
}

const engineStart = app.indexOf("var SF_SUF =");
const engineEnd = app.indexOf("\nfunction sfTreeFor", engineStart);
assert.ok(engineStart >= 0 && engineEnd > engineStart, "Could not locate live symptom matching engine");
const runtime = [
  "var CODES = " + extractArray("CODES") + ";",
  "var BASICS = " + extractArray("BASICS") + ";",
  "var PARTS = " + extractArray("PARTS") + ";",
  "var SF_SYN = " + extractArray("SF_SYN") + ";",
  app.slice(engineStart, engineEnd),
  "globalThis.__sfMatch = sfMatch;",
  "globalThis.__caseCount = CODES.length;"
].join("\n");

const context = vm.createContext({});
vm.runInContext(runtime, context, { timeout: 10000 });
assert.ok(context.__caseCount >= 151, "Expected at least 151 published symptom cases");

const cards = [...hub.matchAll(/<li class="symptom-card">([\s\S]*?)<\/li>/g)].map(match => match[1]);
assert.equal(cards.length, expected.length, "Update the expectation list when hub cards change");

/* 화면 <h2>와 JSON-LD ItemList 이름이 1~10번 모두 정확히 같아야 한다. */
const ldMatch = hub.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/);
assert.ok(ldMatch, "JSON-LD script not found in symptom hub");
const itemList = JSON.parse(ldMatch[1]).mainEntity?.itemListElement;
assert.ok(Array.isArray(itemList) && itemList.length === cards.length, "JSON-LD ItemList must list every symptom card");
for (let i = 0; i < cards.length; i++) {
  const h2 = cards[i].match(/<h2>([^<]*)<\/h2>/)?.[1] ?? "";
  assert.equal(itemList[i].position, i + 1, "JSON-LD position mismatch at item " + (i + 1));
  assert.equal(itemList[i].name, h2, "JSON-LD name must match the on-screen <h2> at item " + (i + 1));
}
assert.ok(!hub.includes("/?q="), "Long symptom phrases must use ?sf=, not ?q=");
assert.ok(hub.includes('href="/?tab=0"'), "Diagnosis-tab CTA must use ?tab=0");

for (let i = 0; i < expected.length; i++) {
  const spec = expected[i];
  const title = cards[i].match(/<h2>([^<]*)<\/h2>/)?.[1] ?? "";
  const href = cards[i].match(/<a class="sym-primary" href="([^"]+)"/)?.[1] ?? "";
  assert.equal(title, spec.card, "Symptom card order/title changed at item " + (i + 1));
  assert.ok(href.startsWith("/?sf="), "Card " + (i + 1) + " must deep-link through ?sf=");
  const query = new URL(href, "https://chassislab.kr").searchParams.get("sf");
  assert.equal(query, spec.query, "Deep-link sentence changed at item " + (i + 1));

  const result = context.__sfMatch(query, 3);
  assert.ok(result.items.length > 0, "No diagnosis matched: " + query);
  assert.equal(result.items[0].it.kind, "case", "First result is not one of the 150 symptom cases: " + query);
  assert.equal(result.items[0].it.title, spec.first, "Unexpected first-ranked diagnosis for: " + query);
  console.log("OK " + (i + 1) + ". " + title + " -> " + result.items[0].it.title);
}
console.log("JSON-LD ItemList names match all " + cards.length + " on-screen <h2> titles.");
console.log("Verified " + cards.length + " symptom links against " + context.__caseCount + " diagnosis cases.");

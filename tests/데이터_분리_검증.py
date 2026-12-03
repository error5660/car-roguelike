"""데이터 검증: python tests/데이터_분리_검증.py
1) data/game.json 자체 검사: 차 12대(일반 4·희귀 4·영웅 3·전설 1), 확률 합 100, 스킬 종류, 코인 균형 계산
2) 게임이 수치를 JSON에서 읽는지: 바꾼 초안(?draft=1)으로 열어 능력치·시작 코인·뽑기 비용·보상이 그대로 바뀌는지
3) 천장: 일반 확률 100%로 바꾼 초안에서 30번째 뽑기만 영웅 이상인지"""
import copy, json, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8123
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
D = json.load(open(os.path.join(ROOT, "data", "game.json"), encoding="utf-8"))
E, GR = D["economy"], D["growth"]
fails = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        fails.append(what)


def serve():
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            return None
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    return p


def open_draft(page, draft):
    page.goto(f"http://localhost:{PORT}/index.html?draft=1")
    page.evaluate("d => { localStorage.clear(); localStorage.setItem('car-editor-draft', JSON.stringify(d)); }", draft)
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")


def static_checks():
    print("[game.json 자체 검사]")
    cars = D["cars"]
    check([sum(c["rar"] == r for c in cars) for r in range(4)] == [4, 4, 3, 1], "차 12대: 일반 4 · 희귀 4 · 영웅 3 · 전설 1")
    check(len({c["id"] for c in cars}) == len(cars), "차 id가 겹치지 않음")
    check(all(c["skill"]["type"] in ("shield", "boost", "magnet") for c in cars) and {c["skill"]["type"] for c in cars} == {"shield", "boost", "magnet"}, "스킬은 3종류 중 하나, 3종류 모두 쓰임")
    check(all(c["body"] in D["bodies"] for c in cars), "차체는 sports/truck/buggy 중 하나")
    check(abs(sum(E["rates"]) - 100) < 1e-9, f"뽑기 확률 합 100 ({E['rates']})")
    check(next(c for c in cars if c["id"] == E["startCar"])["rar"] == 0 and E["startCoins"] >= 0, f"시작: 일반 차 1대 + 코인 {E['startCoins']}")
    check(E["gachaTen"] < E["gachaOne"] * 10, "10번 뽑기가 할인")
    check(len(GR["starMult"]) == 5 and len(GR["shardsToStar"]) == 4 and GR["maxLevel"] == 20, "레벨 1~20, ★1~5")
    # coin balance: first clears of the opening stages vs one 10-pull
    def first_clears(n, stars, picked):
        return sum(E["firstClear"] + E["firstPerStage"] * i + stars * E["perStar"] + picked * E["pickup"] for i in range(n))
    for n in (5, 6, 8):
        lo, mid = E["startCoins"] + E["dailyBase"] + first_clears(n, 1, 5), E["startCoins"] + E["dailyBase"] + first_clears(n, 2, 10)
        print(f"       {n}구간 처음 클리어: 별1·코인5개씩이면 {lo}, 별2·코인10개씩이면 {mid} (10번 뽑기 {E['gachaTen']})")
    check(E["startCoins"] + E["dailyBase"] + first_clears(5, 2, 10) >= E["gachaTen"] > E["startCoins"] + E["dailyBase"] + first_clears(3, 1, 0), "초반 5~8구간 클리어로 10번 뽑기 한 번 가능 (3구간으론 부족)")


def draft_checks(pw):
    print("[게임이 JSON 수치를 쓰는지 (?draft=1)]")
    b = pw.chromium.launch(channel="chrome", args=ARGS)
    page = b.new_context(viewport={"width": 1366, "height": 768}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    g = lambda js: page.evaluate("window.__game." + js)

    d = copy.deepcopy(D)
    d["cars"][0]["st"]["spd"] = 200; d["cars"][0]["st"]["hp"] = 150
    d["economy"].update(startCoins=777, dailyBase=0, gachaOne=55, firstClear=1000, perStar=0, pickup=0)
    d["growth"]["perLevel"]["spd"] = 0.5; d["growth"]["starMult"][2] = 2
    d["regions"][0]["map"] = {"mode": "custom", "seed": 1, "stages": [{"type": "race", "len": 400, "time": 0, "w": {}, "sky": "#000000", "ground": "#333333"}, {"type": "boss", "len": 400, "time": 0, "w": {}, "sky": "#000000", "ground": "#333333"}]}
    open_draft(page, d)
    check(g("key()") == "pokju-garage-draft", "미리보기는 진짜 저장을 건드리지 않음")
    check(abs(g("stats()")["top"] - 50) < 1e-9 and g("stats()")["maxHp"] == 150, "차 능력치가 JSON에서 옴 (속도 200km/h → 50, HP 150)")
    check(abs(g("carStats('c01', 3, 3)")["spd"] - 200 * 2 * 2) < 1e-9, "레벨·별 배율이 JSON에서 옴 (Lv3 +100%, ★3 ×2)")
    check(g("info()")["save"]["coins"] == 777, "시작 코인이 JSON에서 옴")
    check([s["type"] for s in g("all()")][:2] == ["race", "boss"] and len(g("all()")) == 12, "직접 지정한 맵 구성이 구간 목록에 반영")
    page.click("text=시작하기"); page.click("[data-act=gacha]")
    check("55" in page.inner_text('[data-act=pull][data-v="1"]'), "뽑기 비용이 JSON에서 옴")
    g("intro(0)"); page.click("[data-act=go]"); page.wait_for_timeout(3300)
    g("finish()"); page.wait_for_function("window.__game.state === 'result'")
    check(g("info()")["save"]["coins"] == 1777, "처음 깬 보상이 JSON에서 옴 (+1000)")

    # pity with common 100%: only every 30th draw is hero+
    d = copy.deepcopy(D); d["economy"]["rates"] = [100, 0, 0, 0]; d["economy"]["startCoins"] = 5000
    open_draft(page, d)
    page.click("text=시작하기"); page.click("[data-act=gacha]")
    heroes = []
    for k in range(3):
        page.click('[data-act=pull][data-v="10"]'); page.click("[data-act=gskip]"); page.wait_for_timeout(200)
        heroes.append(page.locator(".pcard.r2, .pcard.r3").count())
        page.click("text=◀ 뽑기")
    s = g("info()")["save"]
    check(heroes == [0, 0, 1] and s["gacha"] == {"total": 30, "pity": 0}, f"천장: 일반 100%여도 30번째에 영웅 이상 1번 ({heroes})")
    check(not errors, "오류 없음" + ("" if not errors else f": {errors[:2]}"))
    b.close()


if __name__ == "__main__":
    static_checks()
    srv = serve()
    try:
        with sync_playwright() as pw:
            draft_checks(pw)
    finally:
        if srv: srv.terminate()
    print("\nFAILED: " + "; ".join(fails) if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)

"""딸키폭주 헤드리스 테스트: python tests/게임_테스트.py
1) 폰·태블릿·노트북 화면에서 타이틀 → 메뉴 → 지도 → 플레이(스킬) → 결과 → 차고 → 뽑기 → 도감을 찍고 레이아웃 확인
2) 노트북에서 새 게임 → 첫 구간 클리어 → 별·코인 저장 → 레벨업 → 뽑기 1번·10번·천장 → 도감 → 매일 보상 → 스킬 3종 → 새로고침 → 깨진 저장 복구"""
import json, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = r"C:\Users\error\AppData\Local\Temp\playwright-mcp\car-roguelike"
PORT = 8123
URL = f"http://localhost:{PORT}/index.html"
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
KEY = "pokju-garage-v2"
VIEWPORTS = {
    "phone": dict(viewport={"width": 844, "height": 390}, is_mobile=True, has_touch=True, device_scale_factor=2),
    "tablet": dict(viewport={"width": 1180, "height": 820}, is_mobile=True, has_touch=True),
    "tablet2": dict(viewport={"width": 1280, "height": 800}, is_mobile=True, has_touch=True),
    "laptop": dict(viewport={"width": 1366, "height": 768}),
}
DATA = json.load(open(os.path.join(ROOT, "data", "game.json"), encoding="utf-8"))
ECO, GROW = DATA["economy"], DATA["growth"]
fails = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        fails.append(what)


def server():
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            return None
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    return p


def layout_problems(page):
    return page.evaluate("""() => {
      const bad = [], vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden' && !el.closest('[hidden]'); };
      for (const el of document.querySelectorAll('#screen button, #screen input, #skill, #touch button, #pauseBtn')) if (vis(el) && el.getBoundingClientRect().height < 43.5) bad.push('작은 터치: ' + el.textContent.trim().slice(0, 16));
      for (const el of document.querySelectorAll('#screen *, #hud *, #skill *, #touch *')) if (vis(el) && [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 12) bad.push('작은 글자: ' + el.textContent.trim().slice(0, 16));
      if (document.documentElement.scrollWidth > innerWidth + 1) bad.push('가로로 넘침');
      const s = document.querySelector('#screen'); if (s.scrollWidth > s.clientWidth + 1) bad.push('화면 가로로 넘침 ' + s.scrollWidth);
      return bad;
    }""")


def set_save(page, save):
    page.evaluate("([k, s]) => localStorage.setItem(k, typeof s === 'string' ? s : JSON.stringify(s))", [KEY, save])
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")


def to_menu(page):
    page.click("text=시작하기"); page.wait_for_function("window.__game.state === 'menu'")


def drive(page, touch, secs):
    """Hold accelerate and weave left/right for a few seconds (touch: press the on-screen buttons)."""
    steer = ["left", "right", "right", "left"]
    if touch:
        for i in range(int(secs * 2)):
            box = page.locator(f'#touch [data-k="{steer[i % 4]}"]').bounding_box()
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.mouse.down(); page.wait_for_timeout(500); page.mouse.up()
    else:
        page.keyboard.down("ArrowUp")
        for i in range(int(secs * 2)):
            k = {"left": "ArrowLeft", "right": "ArrowRight"}[steer[i % 4]]
            page.keyboard.down(k); page.wait_for_timeout(500); page.keyboard.up(k)
        page.keyboard.up("ArrowUp")


def new_page(pw, opts):
    b = pw.chromium.launch(channel="chrome", args=ARGS)
    page = b.new_context(**opts).new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL); page.evaluate("localStorage.clear()"); page.reload()
    page.wait_for_function("window.__game && window.__game.state === 'title'")
    return b, page, errors


def screens(pw, name, opts):
    print(f"[화면 {name}]")
    d = os.path.join(OUT, name); os.makedirs(d, exist_ok=True)
    b, page, errors = new_page(pw, opts)
    g = lambda js: page.evaluate("window.__game." + js)
    touch = opts.get("has_touch", False)

    def shot(n, what):
        page.wait_for_timeout(350)
        page.screenshot(path=os.path.join(d, n + ".png"))
        probs = layout_problems(page)
        check(not probs, f"{what}: 글자 12px 이상·터치 44px 이상·가로 넘침 없음" + ("" if not probs else f" {probs[:4]}"))

    page.wait_for_timeout(600)
    check(g("colors()") > 8, "타이틀 3D 그림이 그려짐")
    shot("01_title", "타이틀")
    to_menu(page)
    check(page.is_visible(".gift"), "첫 접속 매일 보상 표시")
    shot("02_menu", "메인 메뉴")
    page.click("[data-act=map]"); check(g("state") == "map", "메뉴 → 지도")
    shot("03_map", "지도")
    page.click('[data-act=intro][data-v="0"]'); check(g("state") == "intro", "지도 → 구간 소개")
    shot("04_intro", "구간 소개")
    page.click("[data-act=go]"); page.wait_for_timeout(3300)
    s0 = g("info()")["s"]
    drive(page, touch, 3)
    info = g("info()")
    check(info["state"] == "play" and info["s"] > s0 + 30, f"직접 운전해서 차가 움직임 ({info['s'] - s0:.0f})")
    if touch:
        box = page.locator("#skill").bounding_box(); page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    else:
        page.keyboard.press("q")
    page.wait_for_timeout(200)
    check(g("info()")["sk"]["t"] > 0, "스킬 버튼으로 스킬 발동")
    check(g("colors()") > 8, "플레이 3D 그림이 그려짐")
    shot("05_play_skill", "플레이 중 (스킬 버튼)")
    g("finish()"); page.wait_for_function("window.__game.state === 'result'")
    shot("06_result", "결과")
    g("menu()"); page.click("[data-act=garage]")
    shot("07_garage", "차고")
    set_save(page, {**g("info()")["save"], "coins": 5000})
    to_menu(page); page.click("[data-act=gacha]")
    shot("08_gacha", "뽑기")
    page.click('[data-act=pull][data-v="10"]'); page.click("[data-act=gskip]"); page.wait_for_timeout(1300)
    check(g("state") == "pull" and page.locator(".pcard").count() == 10, "10번 뽑기 결과 10장")
    shot("09_gacha_result", "뽑기 결과")
    g("menu()"); page.click("[data-act=dex]")
    shot("10_dex", "도감")
    if name == "phone":  # held upright: rotate prompt covers the game and pauses it
        g("intro(0)"); page.click("[data-act=go]"); page.wait_for_timeout(500)
        page.set_viewport_size({"width": 390, "height": 844}); page.wait_for_timeout(400)
        check(page.is_visible("#rotate") and g("info()")["paused"], "세로 폰: 돌려 달라는 안내 + 일시정지")
        page.set_viewport_size({"width": 844, "height": 390}); page.wait_for_timeout(300)
        check(not page.is_visible("#rotate"), "가로로 돌리면 안내가 사라짐")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()


def play_until_ready(page):
    page.click("[data-act=go]"); page.wait_for_timeout(3300)


def flow(pw):
    print("[게임 흐름 (노트북)]")
    b, page, errors = new_page(pw, VIEWPORTS["laptop"])
    g = lambda js: page.evaluate("window.__game." + js)
    sv = lambda: g("info()")["save"]

    check(g("key()") == KEY, "새 저장 키 pokju-garage-v2")
    s = sv()
    check(s["coins"] == ECO["startCoins"] and [c["id"] for c in s["cars"]] == [ECO["startCar"]], "새 게임: 시작 차 1대 + 시작 코인")
    to_menu(page)
    s = sv()
    check(s["coins"] == ECO["startCoins"] + ECO["dailyBase"] and s["daily"]["streak"] == 1, f"첫날 매일 보상 +{ECO['dailyBase']}")

    # first stage: clear -> stars + coins saved, next node unlocked
    page.click("[data-act=map]")
    check(page.is_enabled('[data-act=intro][data-v="0"]') and page.is_disabled('[data-act=intro][data-v="1"]'), "처음엔 1-1만 열림")
    page.click('[data-act=intro][data-v="0"]'); play_until_ready(page)
    page.keyboard.down("ArrowUp"); page.wait_for_timeout(1500); page.keyboard.up("ArrowUp")
    before = sv()["coins"]; g("finish()"); page.wait_for_function("window.__game.state === 'result'")
    got = g("info()")["got"] * ECO["pickup"]; s = sv()
    stars = s["stars"].get("0-0", 0)
    check(stars == 3, f"1-1 클리어 별 저장 ({stars})")
    check(s["coins"] - before == got + ECO["firstClear"] + 3 * ECO["perStar"], f"처음 깬 보상 + 별 보너스 + 주운 코인 ({s['coins'] - before})")
    page.click("text=지도로")
    check(page.is_enabled('[data-act=intro][data-v="1"]'), "1-1을 깨면 1-2가 열림")

    # replay: small reward, no star bonus
    page.click('[data-act=intro][data-v="0"]'); play_until_ready(page)
    before = sv()["coins"]; g("finish()"); page.wait_for_function("window.__game.state === 'result'")
    got = g("info()")["got"] * ECO["pickup"]
    check(sv()["coins"] - before == got + ECO["replay"], "다시 깨면 적은 보상만")

    # fail: no stars for a locked-in fail, coins picked kept
    g("intro(1)"); play_until_ready(page); page.keyboard.press("Escape"); page.click("text=포기하기")
    check(g("state") == "result" and "0-1" not in sv()["stars"], "포기하면 별 없음")

    # level up
    g("menu()"); page.click("[data-act=garage]")
    before, top1 = sv()["coins"], g("stats()")["top"]
    page.click("[data-act=up]")
    s = sv()
    check(s["cars"][0]["lv"] == 2 and before - s["coins"] == GROW["costBase"], f"레벨업: Lv2, 코인 -{GROW['costBase']}")
    check(abs(g("stats()")["top"] / top1 - (1 + GROW["perLevel"]["spd"])) < 1e-9, "레벨업하면 속도가 data의 비율만큼 오름")

    # gacha 1x and 10x take coins and count pulls
    set_save(page, {**sv(), "coins": 2000}); to_menu(page); page.click("[data-act=gacha]")
    page.click('[data-act=pull][data-v="1"]'); page.wait_for_timeout(300)
    s = sv()
    check(s["coins"] == 2000 - ECO["gachaOne"] and s["gacha"]["total"] == 1, f"1번 뽑기: 코인 -{ECO['gachaOne']}, 횟수 1")
    page.click("[data-act=gskip]"); page.click("text=◀ 뽑기"); page.click('[data-act=pull][data-v="10"]'); page.wait_for_timeout(300)
    s = sv()
    check(s["coins"] == 2000 - ECO["gachaOne"] - ECO["gachaTen"] and s["gacha"]["total"] == 11, f"10번 뽑기: 코인 -{ECO['gachaTen']}, 횟수 11")
    owned_shards = sum(c["shards"] for c in s["cars"]) + sum(sum(GROW["shardsToStar"][:c["star"] - 1]) for c in s["cars"])
    check(len(s["cars"]) - 1 + owned_shards // GROW["shardsPerDup"] == 11, "11번 뽑기 = 새 차 + 중복 조각 (빠짐없이)")
    # pity: 29 misses in a row -> the 30th is hero or better
    set_save(page, {**sv(), "coins": 500, "gacha": {"total": 40, "pity": ECO["pity"] - 1}}); to_menu(page); page.click("[data-act=gacha]")
    check(f"확정까지 1번" in page.inner_text(".pity"), "천장까지 남은 횟수 표시")
    page.click('[data-act=pull][data-v="1"]'); page.wait_for_timeout(300); page.click("[data-act=gskip]")
    check(page.locator(".pcard.r2, .pcard.r3").count() == 1 and sv()["gacha"]["pity"] == 0, "천장: 30번째는 영웅 이상, 카운터 0으로")
    page.click("text=◀ 뽑기")
    check(page.is_disabled('[data-act=pull][data-v="10"]') and page.is_enabled('[data-act=pull][data-v="1"]'), "코인이 모자란 뽑기 버튼은 잠김")

    # dex
    g("menu()"); page.click("[data-act=dex]")
    own = len(sv()["cars"]); total = page.evaluate("__game.models().cars.length")  # the editor can add cars
    check(page.locator("#dex .tile").count() == total and page.locator("#dex .tile.no").count() == total - own, f"도감: {total}대 중 보유 {own}대, 나머지 실루엣")
    check(f"({own}/{total})" in page.inner_text(".chip"), "수집률 표시")

    # daily: yesterday -> streak 2, again same day -> nothing, gap -> streak 1
    import datetime
    y = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    set_save(page, {**sv(), "daily": {"date": y, "streak": 1}}); c0 = sv()["coins"]; to_menu(page)
    check(sv()["coins"] - c0 == ECO["dailyBase"] + ECO["dailyStep"] and sv()["daily"]["streak"] == 2, "연속 2일째 매일 보상이 조금 늘어남")
    page.reload(); page.wait_for_function("window.__game.state === 'title'"); c0 = sv()["coins"]; to_menu(page)
    check(sv()["coins"] == c0, "같은 날 두 번은 안 줌")
    old = (datetime.date.today() - datetime.timedelta(days=5)).isoformat()
    set_save(page, {**sv(), "daily": {"date": old, "streak": 9}}); c0 = sv()["coins"]; to_menu(page)
    check(sv()["coins"] - c0 == ECO["dailyBase"] and sv()["daily"]["streak"] == 1, "하루라도 빠지면 연속이 1로")
    set_save(page, {**sv(), "daily": {"date": y, "streak": 50}}); c0 = sv()["coins"]; to_menu(page)
    check(sv()["coins"] - c0 == ECO["dailyMax"], f"연속이 길어도 최대 {ECO['dailyMax']}")

    # three skill types: effect + cooldown
    cars = {c["skill"]["type"]: c for c in reversed(DATA["cars"])}
    base = {**sv(), "cars": [{"id": c["id"], "lv": 1, "star": 1, "shards": 0} for c in cars.values()]}
    obs = next(n for n, s in enumerate(g("all()")) if s["type"] == "obs")  # no rivals bumping the car while the shield is tested
    for t, c in cars.items():
        set_save(page, {**base, "sel": c["id"]})
        g(f"intro({obs})"); play_until_ready(page)
        if t == "magnet": g("hit(30)"); page.wait_for_timeout(1000)
        hp0, top0 = g("info()")["hp"], g("stats()")["top"]
        page.keyboard.press("q"); page.wait_for_timeout(250)
        i = g("info()")
        check(i["sk"]["type"] == t and i["sk"]["t"] > 0 and abs(i["sk"]["cd"] - c["skill"]["cd"]) < 1, f"{t}: Q로 발동, 쿨다운 {c['skill']['cd']}초 시작")
        if t == "shield":
            g("hit(25)"); i = g("info()")
            check(i["hp"] == hp0 and i["sk"]["shield"] == 0, "방어막: 충돌 1번 피해 없음")
            page.wait_for_timeout(1000); g("hit(25)")
            check(g("info()")["hp"] == hp0 - 25, "방어막은 1번만 막음")
        if t == "boost":
            check(abs(i["top"] / top0 - (1 + c["skill"]["pow"])) < 1e-6, f"슈퍼부스트: 최고 속도 +{int(c['skill']['pow'] * 100)}%")
        if t == "magnet":
            check(abs(i["hp"] - min(i["maxHp"], hp0 + c["skill"]["heal"])) < 1e-6, f"자석+수리: HP {c['skill']['heal']} 회복")
        cd = i["sk"]["cd"]; page.keyboard.press("q"); page.wait_for_timeout(300)
        check(g("info()")["sk"]["cd"] < cd, f"{t}: 쿨다운 중엔 다시 안 써짐")
    page.screenshot(path=os.path.join(OUT, "laptop", "11_skill_magnet.png"))

    # reload keeps everything; broken saves recover
    s = sv(); page.reload(); page.wait_for_function("window.__game.state === 'title'")
    check(sv() == s, "새로고침해도 저장 그대로")
    set_save(page, "{broken")
    check(sv()["coins"] == ECO["startCoins"] and len(sv()["cars"]) == 1, "깨진 저장 → 처음 상태로")
    set_save(page, {"coins": -5, "cars": [{"id": "nope", "lv": 3}, {"id": "r01", "lv": 999, "star": 9, "shards": "x"}], "sel": "nope", "stars": {"0-0": 7, "0-1": 2, "x": 3}, "gacha": "bad"})
    s = sv()
    check(s["coins"] == 0 and s["cars"] == [{"id": "r01", "lv": GROW["maxLevel"], "star": 5, "shards": 0}] and s["sel"] == "r01" and s["stars"] == {"0-1": 2} and s["gacha"] == {"total": 0, "pity": 0},
          "망가진 칸만 기본값으로, 멀쩡한 칸은 살림")
    page.evaluate("localStorage.clear(); localStorage.setItem('pokju-garage-v1', JSON.stringify({parts: 999}))"); page.reload()
    page.wait_for_function("window.__game.state === 'title'")
    check(sv()["coins"] == ECO["startCoins"], "예전 저장(v1)은 무시")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()


if __name__ == "__main__":
    srv = server()
    try:
        with sync_playwright() as pw:
            for n, o in VIEWPORTS.items():
                screens(pw, n, o)
            flow(pw)
    finally:
        if srv: srv.terminate()
    print("\nFAILED: " + "; ".join(fails) if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)

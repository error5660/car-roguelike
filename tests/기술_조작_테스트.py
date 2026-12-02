"""B단계 실력 조작 테스트: python tests/기술_조작_테스트.py
실제 키 입력/터치로 주행: 드리프트 단계(파랑→주황→보라)와 부스트, 출발 부스트(성공/너무 일찍), 점프대 착지(성공/실패),
아슬아슬 피하기, 슬립스트림, 사막 모래 감속, 등급 S/A/B와 보너스 코인, 수치가 game.json에서 오는지, 예전 game.json(새 칸 없음)도 동작하는지,
폰(844x390)·태블릿(1280x800) 화면 스크린샷과 버튼 겹침·크기 검사"""
import copy, json, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = r"C:\Users\error\AppData\Local\Temp\playwright-mcp\car-roguelike\B단계"
PORT = 8123
URL = f"http://localhost:{PORT}/index.html"
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
KEY = "pokju-garage-v2"
DATA = json.load(open(os.path.join(ROOT, "data", "game.json"), encoding="utf-8"))
T, ECO = DATA["rules"], DATA["economy"]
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


def open_page(pw, opts, draft=None):
    b = pw.chromium.launch(channel="chrome", args=ARGS)
    ctx = b.new_context(**opts)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL + ("?draft=1" if draft else ""))
    page.evaluate("d => { localStorage.clear(); if (d) localStorage.setItem('car-editor-draft', JSON.stringify(d)); }", draft)
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    return b, ctx, page, errors


def unlock_all(page, key=KEY):
    ids = [s["id"] for s in page.evaluate("__game.all()")]
    page.evaluate("([k, ids]) => { const s = JSON.parse(localStorage.getItem(k) || 'null') || {}; s.stars = Object.fromEntries(ids.map(i => [i, 1])); localStorage.setItem(k, JSON.stringify(s)); }", [key, ids])
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")


def start(page, i):
    """intro -> 출발, wait until the countdown is over (no keys pressed)."""
    page.evaluate(f"__game.intro({i})"); page.click("[data-act=go]")
    page.wait_for_function("__game.drive().count <= 0")


d_ = lambda page: page.evaluate("__game.drive()")


def keyboard(pw):
    print("[키보드로 직접 운전 (노트북 1366x768)]")
    b, ctx, page, errors = open_page(pw, dict(viewport={"width": 1366, "height": 768}))
    tech = page.evaluate("__game.tech()")
    check(tech["drift"] == T["drift"] and tech["grade"] == T["grade"] and tech["jump"] == T["jump"], "운전 기술 수치가 game.json rules에서 옴")
    check(page.evaluate("__game.terrain()") == [r["terrain"] for r in DATA["regions"]], "지역 지형(모래·접지)이 game.json에서 옴")
    unlock_all(page)
    al = page.evaluate("__game.all()")
    race = next(s for s in range(len(al)) if al[s]["type"] == "race" and al[s]["region"] == 0)
    obs = next(s for s in range(len(al)) if al[s]["type"] == "obs" and al[s]["region"] == 0)
    sand = next(s for s in range(len(al)) if al[s]["region"] == 1 and al[s]["type"] != "boss")

    # 1) start boost: press ↑ in the last moment of the countdown
    page.evaluate(f"__game.intro({race})"); page.click("[data-act=go]")
    page.wait_for_function(f"__game.drive().count < {T['start']['win'] * 0.6}")
    page.keyboard.down("ArrowUp"); page.wait_for_function("__game.drive().count <= 0"); page.wait_for_timeout(100)
    x = d_(page)
    check(x["tech"]["start"] == 1 and x["mt"] > 0 and x["stall"] == 0 and x["v"] > page.evaluate("__game.stats().top") * 0.3, f"출발 직전에 ↑ → 출발 부스트 (속도 {x['v']:.1f}, 부스트 {x['mt']:.2f}초)")

    # 2) drift: hold Shift, turn left, then weave (counter-steer) to stay on the road; watch the spark colours
    page.wait_for_function("__game.drive().v > 22")
    seen, lv = [], []
    page.keyboard.down("Shift"); page.keyboard.down("ArrowLeft")
    held, extra = "ArrowLeft", 0
    for _ in range(120):  # until level 3 has shown for a moment (game time can run slower than the clock headless)
        page.wait_for_timeout(100)
        x = d_(page); lv.append(x["drL"])
        if x["drL"] == 3: extra += 1
        if extra >= 3: break
        if x["spark"] and x["spark"] not in seen: seen.append(x["spark"])
        nxt = "ArrowRight" if x["x"] < -3 else "ArrowLeft" if x["x"] > 2 else held
        if nxt != held: page.keyboard.up(held); page.keyboard.down(nxt); held = nxt
    page.screenshot(path=os.path.join(OUT, "laptop_드리프트_보라.png"))
    top_before = d_(page)["top"]
    page.keyboard.up(held); page.keyboard.up("Shift"); page.wait_for_timeout(60)
    x = d_(page)
    check(lv == sorted(lv) and set(lv) >= {1, 2, 3}, f"드리프트 유지 시간에 따라 1→2→3단계 ({sorted(set(lv))})")
    check(seen == ["#2f9bff", "#ff8a3d", "#b04bff"], f"불꽃 색 파랑 → 주황 → 보라 ({seen})")
    check(x["drift"] == 0 and x["tech"]["drift"] == 1 and abs(x["mt"] - T["drift"]["b3"]) < 0.3, f"손을 떼면 3단계 부스트 {T['drift']['b3']}초 ({x['mt']:.2f})")
    check(x["top"] > top_before * 1.2, f"부스트 중 최고 속도가 올라감 ({top_before:.1f} → {x['top']:.1f})")
    check(x["pts"] == 2 + 3 + x["tech"]["slip"], f"기술 점수: 출발 2 + 드리프트 3단계 3 (+슬립스트림 {x['tech']['slip']}) = {x['pts']}")
    # a short drift (below level 1) gives nothing
    page.wait_for_timeout(1500)
    page.keyboard.down("Shift"); page.keyboard.down("ArrowRight"); page.wait_for_timeout(250); page.keyboard.up("ArrowRight"); page.keyboard.up("Shift")
    page.wait_for_timeout(60)
    check(d_(page)["tech"]["drift"] == 1, "아주 짧은 드리프트는 부스트 없음")

    page.keyboard.up("ArrowUp")

    # 3) jumps: drive straight over a ramp -> clean landing; steering hard while landing -> bad landing
    ramps = d_(page)["ramps"]
    check(len(ramps) == T["jump"]["n"], f"점프대 {T['jump']['n']}개 배치 ({ramps})")
    page.evaluate(f"__game.place({ramps[0] - 40}, 0, 30)")
    page.keyboard.down("ArrowUp")
    air = False
    for _ in range(100):
        page.wait_for_timeout(60); x = d_(page); air = air or x["air"]
        if air and not x["air"]: break
    check(air and x["tech"]["jump"] == 1 and x["mt"] > 0, f"점프대를 똑바로 넘으면 공중 → 착지 성공 부스트 (착지 {x['tech']['jump']})")
    page.evaluate(f"__game.place({ramps[1] - 40}, 0, 30)")
    page.wait_for_function(f"__game.drive().s > {ramps[1] - 8}"); page.keyboard.down("ArrowRight")
    air = False
    for _ in range(100):
        page.wait_for_timeout(60); x = d_(page); air = air or x["air"]
        if air and not x["air"]: break
    page.keyboard.up("ArrowRight")
    check(air and x["tech"]["jump"] == 1, f"방향키를 꺾은 채 착지하면 착지 보너스 없음 (공중 {air}, 착지 {x['tech']['jump']}, x {x['x']:.1f}, lat {x['lat']:.1f})")
    page.keyboard.up("ArrowUp")

    # 5) grade + coins on the result screen (stage finished by the test hook)
    c0 = page.evaluate("__game.info().save.coins"); pts = d_(page)["pts"]; got_c = page.evaluate("__game.info().got")
    page.evaluate("__game.finish()"); page.wait_for_function("__game.state === 'result'")
    L = page.evaluate("__game.last()")
    want = "S" if pts >= T["grade"]["S"] else "A" if pts >= T["grade"]["A"] else "B"
    gb = T["grade"]["coin" + want]
    check(L["grade"] == want and L["gradeB"] == gb, f"기술 점수 {pts}점 → {want} 등급, 보너스 {gb}")
    check(page.locator(".grade").inner_text() == want, "결과 화면에 등급 글자")
    gain = page.evaluate("__game.info().save.coins") - c0
    check(gain == got_c * ECO["pickup"] + ECO["replay"] + (L["stars"] - 1) * ECO["perStar"] + gb, f"코인 = 주운 코인 + 다시 깬 보상 + 새 별 + 등급 보너스 ({gain})")
    page.screenshot(path=os.path.join(OUT, "laptop_결과_등급.png"))

    # 6) near miss in an obstacle stage: line up just beside an obstacle and drive straight past it
    start(page, obs)
    allo = page.evaluate("__game.obs()")
    lone = lambda o: not any(p is not o and p["type"] != "sand" and o["s"] - 35 < p["s"] < o["s"] + 10 for p in allo)
    cand = [o for o in allo if o["type"] in ("barrel", "rock", "pothole") and o["s"] > 150]
    o = next((o for o in cand if lone(o)), cand[0])
    gap = o["w"] + 0.9 + T["near"]["gap"] * 0.5
    side = -1 if o["x"] > 0 else 1
    page.evaluate(f"__game.place({o['s'] - 30}, {o['x'] + side * gap}, 25)")
    page.keyboard.down("ArrowUp"); page.wait_for_function(f"__game.drive().s > {o['s'] + o['len'] + 3}"); page.wait_for_timeout(100); page.keyboard.up("ArrowUp")
    x = d_(page)
    check(x["tech"]["near"] >= 1, f"장애물을 스치듯 지나가면 아슬아슬 +니트로 (횟수 {x['tech']['near']}, {o['type']})")

    # 7) desert sand slows the car
    start(page, sand)
    sp = next(o for o in page.evaluate("__game.obs()") if o["type"] == "sand")
    page.evaluate(f"__game.place({sp['s'] - 3}, {sp['x']}, 20)")
    page.keyboard.down("ArrowUp"); page.wait_for_timeout(120)
    x = d_(page); page.keyboard.up("ArrowUp")
    base = page.evaluate("__game.stats().top")
    check(x["sand"] and x["top"] < base * (1 - DATA["regions"][1]["terrain"]["sand"]) + 0.01, f"사막 모래 구간에서 최고 속도 {int(DATA['regions'][1]['terrain']['sand'] * 100)}% 감소 ({x['top']:.1f} / {base:.1f})")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()


def slip_and_stall(pw):
    print("[슬립스트림 · 너무 이른 출발]")
    b, ctx, page, errors = open_page(pw, dict(viewport={"width": 1366, "height": 768}))
    unlock_all(page)
    al = page.evaluate("__game.all()")
    race = next(s for s in range(len(al)) if al[s]["type"] == "race")
    page.evaluate(f"__game.intro({race})"); page.click("[data-act=go]")
    page.keyboard.down("ArrowUp")  # far too early
    page.wait_for_function("__game.drive().count <= 0"); page.wait_for_timeout(300)
    x = d_(page)
    check(x["stall"] > 0 and x["v"] < 1 and x["tech"]["start"] == 0, f"카운트다운 초반에 누르면 엔진 헛돎 (속도 {x['v']:.1f})")
    page.wait_for_timeout(int(T["start"]["stall"] * 1000) + 400)
    check(d_(page)["v"] > 3, "헛돎이 끝나면 다시 달림")
    # slipstream: sit just behind the leading rival at its speed, keep ↑ held, follow its lane
    ok = False
    for _ in range(5):
        r = page.evaluate("__game.rival()")
        page.evaluate(f"__game.place({r['s'] - 7}, {r['x']}, {r['v']})")
        for _ in range(20):
            page.wait_for_timeout(50); r = page.evaluate("__game.rival()"); x = d_(page)
            page.keyboard.up("ArrowLeft"); page.keyboard.up("ArrowRight")
            if r["x"] - x["x"] > 0.5: page.keyboard.down("ArrowRight")
            elif r["x"] - x["x"] < -0.5: page.keyboard.down("ArrowLeft")
            if x["tech"]["slip"] >= 1: ok = True; break
        if ok: break
    page.keyboard.up("ArrowLeft"); page.keyboard.up("ArrowRight")
    x = d_(page)
    check(ok and x["n"] > 0, f"앞차 바로 뒤에 붙으면 슬립스트림 (횟수 {x['tech']['slip']})")
    page.keyboard.up("ArrowUp")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()


def data_from_json(pw):
    print("[수치가 JSON에서 오는지 · 예전 JSON 호환 (?draft=1)]")
    d = copy.deepcopy(DATA)
    d["rules"]["grade"].update(S=2, A=1, coinS=77)
    d["rules"]["start"]["win"] = 1.5
    d["rules"]["jump"]["n"] = 3
    d["cars"][0]["drift"] = 2.5
    b, ctx, page, errors = open_page(pw, dict(viewport={"width": 1366, "height": 768}), d)
    check(page.evaluate("__game.stats().drift") == 2.5, "차 드리프트 값이 JSON에서 옴")
    page.evaluate("__game.intro(0)"); page.click("[data-act=go]")
    page.wait_for_function("__game.drive().count < 1.2"); page.keyboard.down("ArrowUp")  # inside the wider 1.5s window
    page.wait_for_function("__game.drive().count <= 0"); page.wait_for_timeout(100)
    x = d_(page)
    check(x["tech"]["start"] == 1 and len(x["ramps"]) == 3, "바꾼 출발 판정 시간·점프대 수가 적용")
    page.keyboard.up("ArrowUp")
    c0 = page.evaluate("__game.info().save.coins"); got = page.evaluate("__game.info().got")
    page.evaluate("__game.finish()"); page.wait_for_function("__game.state === 'result'")
    L = page.evaluate("__game.last()")
    gain = page.evaluate("__game.info().save.coins") - c0
    check(L["grade"] == "S" and gain == got * ECO["pickup"] + ECO["firstClear"] + L["stars"] * ECO["perStar"] + 77, f"S 등급 보너스 77코인이 JSON에서 옴 (+{gain})")
    b.close()

    old = copy.deepcopy(DATA)
    for k in ("drift", "start", "slip", "near", "jump", "grade"): old["rules"].pop(k)
    for r in old["regions"]: r.pop("terrain")
    for c in old["cars"]: c.pop("drift")
    b, ctx, page, errors2 = open_page(pw, dict(viewport={"width": 1366, "height": 768}), old)
    check(page.evaluate("__game.tech()") == {k: DATA["rules"][k] for k in ("drift", "start", "slip", "near", "jump", "grade")}, "새 칸이 없는 예전 game.json → 기본값으로 동작")
    check(page.evaluate("__game.stats().drift") == 1 and page.evaluate("__game.terrain()")[0] == {"sand": 0, "grip": 1}, "차 드리프트·지형 기본값")
    start(page, 0); page.keyboard.down("ArrowUp"); page.wait_for_timeout(2500); page.keyboard.up("ArrowUp")
    check(d_(page)["s"] > 20, f"예전 JSON으로도 주행됨 ({d_(page)['s']:.0f})")
    check(not errors and not errors2, "콘솔 오류 없음" + ("" if not errors + errors2 else f": {(errors + errors2)[:3]}"))
    b.close()


def layout_problems(page):
    return page.evaluate("""() => {
      const bad = [], vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden' && !el.closest('[hidden]'); };
      const btns = [...document.querySelectorAll('#screen button, #skill, #touch button, #pauseBtn')].filter(vis);
      for (const el of btns) if (el.getBoundingClientRect().height < 43.5) bad.push('작은 터치: ' + el.textContent.trim().slice(0, 16));
      for (const el of document.querySelectorAll('#screen *, #hud *, #skill *, #touch *, #tip')) if (vis(el) && [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 12) bad.push('작은 글자: ' + el.textContent.trim().slice(0, 16));
      for (const el of document.querySelectorAll('#touch button, #skill, #tip, .grade')) if (vis(el) && (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)) bad.push('글자 잘림: ' + el.textContent.trim().slice(0, 16));
      const ctl = [...document.querySelectorAll('#touch button, #skill, #pauseBtn, #tip, #hud .hl, #hud .hc, #goal')].filter(vis);
      for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) { if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i])) continue; const a = ctl[i].getBoundingClientRect(), b = ctl[j].getBoundingClientRect(); if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) bad.push('겹침: ' + (ctl[i].id || ctl[i].className || ctl[i].textContent.trim().slice(0, 8)) + ' / ' + (ctl[j].id || ctl[j].className || ctl[j].textContent.trim().slice(0, 8))); }
      if (document.documentElement.scrollWidth > innerWidth + 1) bad.push('가로로 넘침');
      return bad;
    }""")


def touch_screens(pw, name, vp):
    print(f"[터치 화면 {name} {vp['width']}x{vp['height']}]")
    b, ctx, page, errors = open_page(pw, dict(viewport=vp, is_mobile=True, has_touch=True, device_scale_factor=2 if vp["width"] < 900 else 1))

    def shot(n, what):
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(OUT, f"{name}_{n}.png"))
        probs = layout_problems(page)
        check(not probs, f"{what}: 버튼 44px 이상·글자 12px 이상·잘림/겹침 없음" + ("" if not probs else f" {probs[:4]}"))

    n_btn = page.evaluate("document.querySelectorAll('#touch button').length + 1")
    check(n_btn - 2 <= 4, f"조향(◀▶) 말고 버튼 {n_btn - 2}개 (브레이크·드리프트 / 니트로 / 스킬)")
    page.evaluate("__game.intro(0)")
    shot("01_구간소개", "첫 구간 소개 (새 조작 설명)")
    check("드리프트" in page.inner_text("#screen"), "구간 소개에 드리프트 설명")
    page.click("[data-act=go]")
    # start boost with the nitro button (touch has auto gas)
    page.wait_for_function(f"__game.drive().count < {T['start']['win'] * 0.6}")
    nb = page.locator('#touch [data-k="nitro"]').bounding_box()
    page.mouse.move(nb["x"] + nb["width"] / 2, nb["y"] + nb["height"] / 2); page.mouse.down()
    page.wait_for_function("__game.drive().count <= 0"); page.wait_for_timeout(80); page.mouse.up()
    check(d_(page)["tech"]["start"] == 1, "터치: 출발 직전에 니트로 버튼 → 출발 부스트")
    check(page.is_visible("#tip") and "드리프트" in page.inner_text("#tip"), "첫 구간 플레이 중 짧은 안내 문구")
    shot("02_플레이_안내", "플레이 중 (안내 문구·버튼)")
    # drift with two fingers: brake + left at the same time (real multi-touch through CDP)
    page.wait_for_function("__game.drive().v > 22")
    cdp = ctx.new_cdp_session(page)
    c = lambda sel: (lambda bb: {"x": bb["x"] + bb["width"] / 2, "y": bb["y"] + bb["height"] / 2})(page.locator(sel).bounding_box())
    br, lf = c('#touch [data-k="down"]'), c('#touch [data-k="left"]')
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{**br, "id": 1}, {**lf, "id": 2}]})
    page.wait_for_function("__game.drive().drL >= 1", timeout=6000)
    x = d_(page)
    shot("03_드리프트", "드리프트 중 (불꽃)")
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(80)
    y = d_(page)
    check(x["drift"] != 0 and x["drL"] >= 1 and x["spark"] == "#2f9bff", f"터치: 브레이크+◀ 두 손가락 → 드리프트 1단계 파란 불꽃 ({x['drL']}, {x['spark']})")
    check(y["drift"] == 0 and y["tech"]["drift"] == 1 and y["mt"] > 0, "터치: 손을 떼면 부스트")
    page.evaluate("__game.finish()"); page.wait_for_function("__game.state === 'result'")
    shot("04_결과_등급", "결과 (등급)")
    page.evaluate("__game.menu()"); page.click("[data-act=garage]")
    shot("05_차고", "차고 (드리프트 능력치 칸)")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    srv = server()
    try:
        with sync_playwright() as pw:
            keyboard(pw)
            slip_and_stall(pw)
            data_from_json(pw)
            touch_screens(pw, "phone", {"width": 844, "height": 390})
            touch_screens(pw, "tablet", {"width": 1280, "height": 800})
    finally:
        if srv: srv.terminate()
    print("\nFAILED: " + "; ".join(fails) if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)

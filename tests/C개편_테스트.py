"""C 개편 테스트: python tests/C개편_테스트.py
1) 결승 연출: 결승선을 넘어도 바로 결과로 안 가고 연출(차가 계속 달림) 뒤 결과, 보상은 1번만 (경주·장애물·보스, 연출 시간 0/없음)
2) 조작 버튼: 폰(844x390)·태블릿(1280x800)에서 크기·위치·겹침, 조작 설정(크기·좌우 바꾸기·투명도·위치 편집 저장/초기화/화면 밖 clamp·새로고침 복원)
3) 아이콘 링크와 파일 200, 4) 3D 뽑기 연출: 결과 먼저 저장·건너뛰기·10연차 끝까지·결과 동일, 5) 예전 이름이 어디에도 없음
스크린샷: C:\\Users\\error\\AppData\\Local\\Temp\\playwright-mcp\\car-roguelike\\C개편"""
import copy, json, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = r"C:\Users\error\AppData\Local\Temp\playwright-mcp\car-roguelike\C개편"
PORT = 8124
BASE = f"http://localhost:{PORT}"
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
KEY, CKEY = "pokju-garage-v2", "pokju-controls-v1"
DATA = json.load(open(os.path.join(ROOT, "data", "game.json"), encoding="utf-8"))
ECO = DATA["economy"]
PHONE, TABLET = {"width": 844, "height": 390}, {"width": 1280, "height": 800}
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


def open_page(pw, vp, touch=False, draft=None, save=None):
    b = pw.chromium.launch(channel="chrome", args=ARGS)
    opts = dict(viewport=vp)
    if touch: opts.update(is_mobile=True, has_touch=True, device_scale_factor=2 if vp["width"] < 900 else 1)
    ctx = b.new_context(**opts)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE + "/index.html" + ("?draft=1" if draft else ""))
    page.evaluate("([d, k, s]) => { localStorage.clear(); if (d) localStorage.setItem('car-editor-draft', JSON.stringify(d)); if (s) localStorage.setItem(k, JSON.stringify(s)); }", [draft, "pokju-garage-draft" if draft else KEY, save])
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    return b, ctx, page, errors


def unlocked_save():
    stars = {}
    for r, R in enumerate(DATA["regions"]):
        for k in range(5): stars[f"{r}-{k}"] = 1
    return {"coins": 5000, "cars": [{"id": ECO["startCar"], "lv": 1, "star": 1, "shards": 0}], "sel": ECO["startCar"], "stars": stars}


def start(page, i):
    page.evaluate(f"__game.intro({i})"); page.click("[data-act=go]")
    page.wait_for_function("__game.drive().count <= 0")


coins = lambda page: page.evaluate("__game.info().save.coins")


def finish_show(pw):
    print("[결승 연출]")
    b, ctx, page, errors = open_page(pw, {"width": 1366, "height": 768}, save=unlocked_save())
    fin = page.evaluate("__game.finShow()")
    check(abs(fin - DATA["rules"]["finishShow"]) < 1e-9, f"연출 시간이 game.json에서 옴 ({fin}초)")
    al = page.evaluate("__game.all()")
    for typ in ("race", "obs", "boss"):
        i = next(n for n, s in enumerate(al) if s["type"] == typ)
        start(page, i)
        page.keyboard.down("ArrowUp"); page.wait_for_timeout(800); page.keyboard.up("ArrowUp")
        c0 = coins(page); page.evaluate("__game.finish()")
        t0 = time.time()
        page.wait_for_function("__game.state === 'finish'", timeout=2000)
        c1 = coins(page); f1 = page.evaluate("__game.fin()")
        check(c1 > c0, f"{typ}: 결승선을 넘는 순간 보상이 저장됨 (+{c1 - c0})")
        page.keyboard.press("Escape"); page.keyboard.down("ArrowLeft"); page.wait_for_timeout(900); page.keyboard.up("ArrowLeft")
        f2 = page.evaluate("__game.fin()"); info = page.evaluate("__game.info()")
        check(page.evaluate("__game.state") == "finish" and not info["paused"], f"{typ}: 결승 직후 바로 결과로 안 감 + 일시정지 안 걸림")
        check(f2["s"] > f1["s"] + 3 and f2["s"] > f2["L"] and f2["v"] < f1["v"], f"{typ}: 연출 중 차가 관성으로 결승선을 지나며 느려짐 (s {f1['s']:.0f}→{f2['s']:.0f}, v {f1['v']:.1f}→{f2['v']:.1f})")
        check(abs(info["s"] - f2["s"]) < 30 and page.is_visible("#fin") and page.is_hidden("#hud"), f"{typ}: FINISH 배너 보이고 HUD·조작 숨김")
        if typ == "race":
            check(page.locator("#fin .cf").count() >= 20 and "등" in page.inner_text("#finSub"), "경주: 색종이 + 순위/등급 팝업")
            page.screenshot(path=os.path.join(OUT, "laptop_결승연출.png"))
        page.wait_for_function("__game.state === 'result'", timeout=int(fin * 1000) + 4000)
        dt = time.time() - t0
        check(fin - 0.5 < dt < fin + 2.5, f"{typ}: 약 {fin}초 뒤 결과 화면 ({dt:.1f}초)")
        page.wait_for_timeout(500)
        check(coins(page) == c1, f"{typ}: 결과 화면에서 보상이 또 들어오지 않음 (1번만)")
        check(page.is_hidden("#fin"), f"{typ}: 결과 화면에선 배너 사라짐")
    if True:  # boss win message
        check(page.evaluate("__game.last()")["ok"] and "보스 격파" in page.inner_text("#screen"), "보스: 승리 연출 뒤 '보스 격파!' 결과")
    # give up from the pause menu: straight to result, no show
    start(page, 0); page.keyboard.press("Escape"); page.click("text=포기하기")
    check(page.evaluate("__game.state") == "result", "포기하기는 연출 없이 바로 결과")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()
    # data: 0 = straight to result; missing = default 2.8
    d = copy.deepcopy(DATA); d["rules"]["finishShow"] = 0
    b, ctx, page, errors = open_page(pw, {"width": 1366, "height": 768}, draft=d)
    start(page, 0); page.evaluate("__game.finish()")
    page.wait_for_function("__game.state === 'result'", timeout=1500)
    check(True, "연출 시간 0이면 바로 결과")
    b.close()
    d = copy.deepcopy(DATA); d["rules"].pop("finishShow"); d["title"].pop("name")
    b, ctx, page, errors = open_page(pw, {"width": 1366, "height": 768}, draft=d)
    check(page.evaluate("__game.finShow()") == 2.8 and page.title() == "딸키폭주", "연출 시간·이름이 없는 예전 game.json → 기본값(2.8초, 딸키폭주)")
    b.close()


def overlaps(page):
    return page.evaluate("""() => {
      const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && !el.closest('[hidden]'); };
      const els = [...document.querySelectorAll('#touch button, #skill, #pauseBtn, #hud .hl, #hud .hc, #goal, #tip')].filter(vis), bad = [];
      for (let i = 0; i < els.length; i++) {
        const a = els[i].getBoundingClientRect();
        if (a.left < -1 || a.top < -1 || a.right > innerWidth + 1 || a.bottom > innerHeight + 1) bad.push('화면 밖: ' + (els[i].id || els[i].dataset.k || els[i].className));
        for (let j = i + 1; j < els.length; j++) { if (els[i].contains(els[j]) || els[j].contains(els[i])) continue; const b = els[j].getBoundingClientRect();
          if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) bad.push('겹침: ' + (els[i].id || els[i].dataset.k || els[i].className) + '/' + (els[j].id || els[j].dataset.k || els[j].className)); }
      }
      for (const el of document.querySelectorAll('#touch button, #skill')) if (vis(el) && (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)) bad.push('글자 잘림: ' + el.textContent.trim());
      return bad;
    }""")


def controls(pw, name, vp):
    print(f"[조작 버튼 {name} {vp['width']}x{vp['height']}]")
    b, ctx, page, errors = open_page(pw, vp, touch=True)
    W, H = vp["width"], vp["height"]
    start(page, 0); page.wait_for_timeout(400)
    R = page.evaluate("__game.ctl()")["rect"]
    cxy = lambda r: (r["x"] + r["w"] / 2, r["y"] + r["h"] / 2)
    check(min(R["left"]["w"], R["right"]["w"], R["left"]["h"]) >= 96, f"◀▶ 버튼 96px 이상 ({R['left']['w']:.0f}px)")
    check(all(R[k]["w"] >= 80 for k in R), "모든 조작 버튼 80px 이상")
    check(cxy(R["left"])[0] < W / 2 and cxy(R["right"])[0] < W / 2 and cxy(R["left"])[1] > H * 0.6, "◀▶는 왼쪽 아래")
    check(all(cxy(R[k])[0] > W / 2 for k in ("down", "nitro", "skill")), "브레이크·니트로·스킬은 오른쪽")
    probs = overlaps(page)
    check(not probs, "버튼끼리·HUD와 겹침/화면 밖/글자 잘림 없음" + ("" if not probs else f" {probs[:4]}"))
    nb = page.locator('#touch [data-k="nitro"]').bounding_box()
    page.mouse.move(nb["x"] + nb["width"] / 2, nb["y"] + nb["height"] / 2); page.mouse.down(); page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(OUT, f"{name}_조작버튼_니트로누름.png"))
    check("on" in page.get_attribute('#touch [data-k="nitro"]', "class"), "누르면 눌림/빛 효과 (on)")
    page.mouse.up()
    p1 = float(page.evaluate("getComputedStyle(document.querySelector('#touch [data-k=nitro]')).getPropertyValue('--p')"))
    check(0 <= p1 <= 1, f"니트로 게이지 링 연동 (--p {p1:.2f})")
    page.click("#skill"); page.wait_for_timeout(1200)
    sp = float(page.evaluate("getComputedStyle(document.querySelector('#skill')).getPropertyValue('--p')"))
    check(sp < 0.3, f"스킬 쓰면 쿨다운 링이 비었다가 차오름 (--p {sp:.2f})")
    page.screenshot(path=os.path.join(OUT, f"{name}_조작버튼_스킬쿨다운.png"))

    # pause -> 조작 설정 is reachable
    page.click("#pauseBtn")
    check(page.is_visible("[data-act=ctl]"), "일시정지 화면에 조작 설정 버튼")
    page.click("[data-act=ctl]"); check(page.is_visible(".cpanel"), "일시정지 → 조작 설정 열림")
    page.click("[data-act=ctlback]"); check(page.is_visible("text=계속 달리기"), "조작 설정 → 일시정지로 돌아감")
    page.click("[data-act=quit]")

    # menu -> 조작 설정
    page.evaluate("__game.menu()"); page.click("[data-act=ctl]")
    page.screenshot(path=os.path.join(OUT, f"{name}_조작설정.png"))
    page.click('[data-act=csize][data-v="l"]')
    page.click("[data-act=cswap]")
    page.evaluate("() => { const r = document.querySelector('.calpha'); r.value = '0.5'; r.dispatchEvent(new Event('input', { bubbles: true })); }")
    saved = page.evaluate(f"JSON.parse(localStorage.getItem('{CKEY}'))")
    check(saved["size"] == "l" and saved["swap"] is True and abs(saved["alpha"] - 0.5) < 1e-9, "크기·좌우 바꾸기·투명도가 pokju-controls-v1에 저장")
    game_save = page.evaluate(f"localStorage.getItem('{KEY}')")
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    page.evaluate("__game.intro(0)"); page.click("[data-act=go]"); page.wait_for_timeout(300)
    C = page.evaluate("__game.ctl()"); R = C["rect"]
    check(C["size"] == "l" and abs(R["left"]["w"] - 120) < 1, f"새로고침 뒤 크게(120px) 유지 ({R['left']['w']:.0f})")
    check(cxy(R["left"])[0] > W / 2 and cxy(R["nitro"])[0] < W / 2, "왼손잡이용: ◀▶ 오른쪽, 니트로 왼쪽")
    check(cxy(R["left"])[0] < cxy(R["right"])[0], "좌우를 바꿔도 ◀가 ▶보다 왼쪽")
    check(abs(float(page.evaluate("getComputedStyle(document.querySelector('#touch [data-k=left]')).opacity")) - 0.5) < 0.01, "투명도 50% 적용")
    probs = overlaps(page)
    check(not probs, "크게+좌우 바꿈에서도 겹침 없음" + ("" if not probs else f" {probs[:4]}"))
    page.screenshot(path=os.path.join(OUT, f"{name}_조작버튼_크게_왼손.png"))
    page.click("#pauseBtn")
    page.click("[data-act=quit]")
    check(page.evaluate(f"localStorage.getItem('{KEY}')") != None and page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}')).coins") >= 0, "게임 저장(pokju-garage-v2)은 그대로 따로 있음")

    # position edit: back to normal size, unswapped
    page.evaluate("__game.menu()"); page.click("[data-act=ctl]")
    page.click('[data-act=csize][data-v="m"]'); page.click("[data-act=cswap]")
    page.click("[data-act=cedit]")
    check(page.is_visible("#touch [data-k=left]") and page.is_visible("#skill"), "위치 편집: 버튼이 화면에 나옴")
    lb = page.locator('#touch [data-k="left"]').bounding_box()
    page.mouse.move(lb["x"] + lb["width"] / 2, lb["y"] + lb["height"] / 2); page.mouse.down()
    page.mouse.move(W * 0.4, H * 0.45, steps=6); page.mouse.up()
    nb = page.locator('#touch [data-k="nitro"]').bounding_box()
    page.mouse.move(nb["x"] + nb["width"] / 2, nb["y"] + nb["height"] / 2); page.mouse.down()
    page.mouse.move(W + 300, H + 300, steps=6); page.mouse.up()  # dragged off screen: must stay inside
    page.screenshot(path=os.path.join(OUT, f"{name}_위치편집.png"))
    page.click("[data-act=csave]")
    pos = page.evaluate(f"JSON.parse(localStorage.getItem('{CKEY}')).pos")
    check(abs(pos["left"]["x"] - 0.4) < 0.02 and abs(pos["left"]["y"] - 0.45) < 0.02, f"끌어 놓은 위치가 화면 비율로 저장 ({pos['left']['x']:.2f}, {pos['left']['y']:.2f})")
    check(pos["nitro"]["x"] < 1 and pos["nitro"]["y"] < 1, "화면 밖으로 끌어도 안쪽에 멈춤 (clamp)")
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    page.evaluate("__game.intro(0)"); page.click("[data-act=go]"); page.wait_for_timeout(300)
    R = page.evaluate("__game.ctl()")["rect"]
    check(abs(cxy(R["left"])[0] - W * 0.4) < 3 and R["nitro"]["x"] + R["nitro"]["w"] <= W and R["nitro"]["y"] + R["nitro"]["h"] <= H, "새로고침 뒤 옮긴 위치 복원, 화면 안")
    page.click("#pauseBtn"); page.click("[data-act=ctl]"); page.click("[data-act=cedit]"); page.click("[data-act=creset]"); page.click("[data-act=ccancel]")
    check(page.evaluate(f"JSON.parse(localStorage.getItem('{CKEY}')).pos") == {}, "초기화하면 저장된 위치가 지워짐")
    page.click("[data-act=ctlback]"); page.click("text=계속 달리기"); page.wait_for_timeout(200)
    R = page.evaluate("__game.ctl()")["rect"]
    check(cxy(R["left"])[0] < W / 4, "초기화 뒤 기본 위치(왼쪽 아래)로")
    # broken settings -> defaults
    page.evaluate(f"localStorage.setItem('{CKEY}', JSON.stringify({{size: 'huge', swap: 'yes', alpha: 9, pos: {{left: {{x: 'a', y: 2}}, nitro: {{x: 5, y: -3}}}}}}))")
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    C = page.evaluate("__game.ctl()")
    check(C["size"] == "m" and C["swap"] is False and C["alpha"] == 1 and "left" not in C["pos"] and C["pos"]["nitro"] == {"x": 1, "y": 0}, "망가진 조작 설정 → 칸마다 검사해 기본값/범위 안으로")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()


def icons(pw):
    print("[아이콘]")
    b, ctx, page, errors = open_page(pw, {"width": 1366, "height": 768})
    links = page.evaluate("[...document.querySelectorAll('link[rel~=icon], link[rel=apple-touch-icon]')].map(l => l.getAttribute('href'))")
    check("icon.svg" in links and "apple-touch-icon.png" in links, f"게임: 아이콘 링크 {links}")
    for f in ("icon.svg", "icon-192.png", "icon-512.png", "apple-touch-icon.png", "editor/icon.svg"):
        st = page.evaluate(f"fetch('{BASE}/{f}').then(r => r.status)")
        check(st == 200, f"{f} → {st}")
    page.goto(BASE + "/editor/index.html")
    el = page.evaluate("[...document.querySelectorAll('link[rel~=icon]')].map(l => l.href)")
    check(any(h.endswith("/editor/icon.svg") for h in el) and "딸키폭주" in page.title(), "편집기: 전용 아이콘 링크 + 새 이름")
    b.close()


def gacha(pw, name, vp):
    print(f"[3D 뽑기 {name}]")
    b, ctx, page, errors = open_page(pw, vp, touch=True, save={**unlocked_save(), "coins": 3000})
    g = lambda js: page.evaluate("__game." + js)
    page.click("text=시작하기"); page.click("[data-act=gacha]")
    page.click('[data-act=pull][data-v="1"]')
    check(g("state") == "reveal", "1번 뽑기 → 3D 연출 시작")
    s = g("info()")["save"]
    check(s["coins"] == 3000 + ECO["dailyBase"] - ECO["gachaOne"] and s["gacha"]["total"] == 1, "연출 전에 코인 차감·결과가 저장됨")
    res = g("pulls()")["res"]
    page.wait_for_function("__game.reveal().t > __game.reveal().tA * 0.6")
    page.screenshot(path=os.path.join(OUT, f"{name}_뽑기1_캡슐흔들림.png"))
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    s2 = g("info()")["save"]
    check(s2["gacha"]["total"] == 1 and len(s2["cars"]) == len(s["cars"]) and s2["coins"] == s["coins"], "연출 도중 새로고침해도 뽑은 결과 그대로")
    page.click("text=시작하기"); page.click("[data-act=gacha]")
    page.click('[data-act=pull][data-v="1"]'); res = g("pulls()")["res"]
    page.wait_for_function("__game.reveal().burst && __game.reveal().t > __game.reveal().tA + 0.25")
    page.screenshot(path=os.path.join(OUT, f"{name}_뽑기2_터짐_빛기둥.png"))
    page.wait_for_timeout(500); page.screenshot(path=os.path.join(OUT, f"{name}_뽑기3_차등장.png"))
    page.wait_for_function("__game.state === 'pull'", timeout=15000)
    cards = page.locator(".pcard").count()
    check(cards == 1 and f"r{res[0]['rar']}" in page.get_attribute(".pcard", "class"), "1번 뽑기 연출이 끝나면 같은 결과 카드")
    # 10x: let it play to the end (tap = next card)
    page.click("text=◀ 뽑기"); page.click('[data-act=pull][data-v="10"]'); res = g("pulls()")["res"]
    seen, shot = set(), False
    for _ in range(400):
        if g("state") != "reveal": break
        rv = g("reveal()"); seen.add(rv["k"])
        if rv["k"] == 3 and rv["burst"] and not shot: page.screenshot(path=os.path.join(OUT, f"{name}_뽑기4_10연차_4번째.png")); shot = True
        page.wait_for_timeout(100)
    check(g("state") == "pull" and len(seen) == 10, f"10연차: 10장이 차례로 나오고 요약으로 ({len(seen)}장)")
    got = [page.get_attribute(f".pcard:nth-child({i + 1})", "class") for i in range(page.locator(".pcard").count())]
    check(len(got) == 10 and all(f"r{r['rar']}" in c for r, c in zip(res, got)), "요약 그리드가 정해진 결과와 같음")
    page.screenshot(path=os.path.join(OUT, f"{name}_뽑기5_10연차_요약.png"))
    # skip
    c0 = g("info()")["save"]["coins"]
    page.click('[data-act=pull][data-v="10"]'); res = g("pulls()")["res"]; page.wait_for_timeout(300)
    page.click("[data-act=gskip]")
    check(g("state") == "pull" and page.locator(".pcard").count() == 10 and g("pulls()")["res"] == res and g("info()")["save"]["coins"] == c0 - ECO["gachaTen"], "건너뛰기: 바로 같은 결과 10장, 코인은 1번만")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()
    # legend show (draft data with 100% legend) for the screenshot + timing
    d = copy.deepcopy(DATA); d["economy"]["rates"] = [0, 0, 0, 100]
    b, ctx, page, errors = open_page(pw, vp, touch=True, draft=d, save={**unlocked_save(), "coins": 3000})
    page.click("text=시작하기"); page.click("[data-act=gacha]"); page.click('[data-act=pull][data-v="1"]')
    rv = page.evaluate("__game.reveal()")
    check(rv["r"] == 3 and rv["tA"] > 2, f"전설은 연출이 더 김 (모으기 {rv['tA']:.1f}초)")
    page.wait_for_function("__game.reveal().burst && __game.reveal().t > __game.reveal().tA + 0.5")
    page.screenshot(path=os.path.join(OUT, f"{name}_뽑기6_전설_무지개.png"))
    check(not errors, "콘솔 오류 없음 (전설)" + ("" if not errors else f": {errors[:3]}"))
    b.close()


def old_name():
    print("[예전 이름]")
    old = "폭주" + " 차고"
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.split("\n")
    hit = []
    for f in files:
        p = os.path.join(ROOT, f.strip().strip('"'))
        if not f.strip() or not os.path.isfile(p) or f.startswith(".impeccable") or p.endswith(".png"): continue
        try: txt = open(p, encoding="utf-8").read()
        except Exception: continue
        if old in txt: hit.append(f)
    check(not hit, f"'{old}' 문구가 저장소 어디에도 없음" + ("" if not hit else f": {hit}"))
    check(DATA["title"]["name"] == "딸키폭주", "game.json 이름 = 딸키폭주")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    srv = server()
    try:
        old_name()
        with sync_playwright() as pw:
            icons(pw)
            finish_show(pw)
            controls(pw, "phone", PHONE)
            controls(pw, "tablet", TABLET)
            gacha(pw, "phone", PHONE)
            gacha(pw, "tablet", TABLET)
    finally:
        if srv: srv.terminate()
    print("\nFAILED: " + "; ".join(fails) if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)

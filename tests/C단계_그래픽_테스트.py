"""딸키폭주 C단계 그래픽 시험: python tests/C단계_그래픽_테스트.py
1) 3D 차 모델: 12대 모두 로드, 모델 파일이 없거나 로더가 없으면 상자 차로 대신 (멈추지 않음)
2) 그래픽 품질: 자동/높음/낮음 저장·복원, 망가진 값 → 기본값, 자동 판단(FPS 모의) → 낮음 + 알림
3) 사막 맵에서 실제 키 입력으로 한 판 끝까지, 충돌 파편, 콘솔 에러 없음
4) 폰(844x390)·태블릿(1280x800) 화면, 높음/낮음 성능(프레임 시간·드로우콜) 측정, 스크린샷"""
import json, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = r"C:\Users\error\AppData\Local\Temp\playwright-mcp\car-roguelike\C단계그래픽"
PORT = 8123
BASE = f"http://localhost:{PORT}"
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
KEY, GKEY = "pokju-garage-v2", "pokju-gfx-v1"
DATA = json.load(open(os.path.join(ROOT, "data", "game.json"), encoding="utf-8"))
DESERT = next(r for r, R in enumerate(DATA["regions"]) if R["scenery"] == "desert")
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


def save_all():
    stars = {f"{r}-{k}": 1 for r in range(len(DATA["regions"])) for k in range(5)}
    cars = [{"id": c["id"], "lv": 1, "star": 1, "shards": 0} for c in DATA["cars"]]
    return {"coins": 5000, "cars": cars, "sel": "l01", "stars": stars}


def open_page(pw, vp, touch=False, gfx=None, save=None, block=None):
    b = pw.chromium.launch(args=ARGS)
    opts = dict(viewport=vp)
    if touch: opts.update(is_mobile=True, has_touch=True, device_scale_factor=2 if vp["width"] < 900 else 1)
    ctx = b.new_context(**opts)
    page = ctx.new_page()
    if block: page.route(block, lambda r: r.fulfill(status=404, body="no"))
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE + "/index.html")
    page.evaluate("([k, s, g, gs]) => { localStorage.clear(); localStorage.setItem(k, JSON.stringify(s)); if (gs !== null) localStorage.setItem(g, typeof gs === 'string' ? gs : JSON.stringify(gs)); }", [KEY, save or save_all(), GKEY, gfx])
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    return b, page, errors


def stage_of(kind):
    return next(i for i, s in enumerate(json_all) if s["region"] == DESERT and s["type"] == kind)


def start(page, i):
    page.evaluate(f"__game.intro({i})"); page.click("[data-act=go]")
    page.wait_for_function("__game.drive() && __game.drive().count <= 0", timeout=20000)


def frame_ms(page, secs=3):
    return page.evaluate(f"""() => new Promise(ok => {{ let n = 0; const t0 = performance.now(); const f = () => {{ n++; if (performance.now() - t0 < {secs * 1000}) requestAnimationFrame(f); else ok((performance.now() - t0) / n); }}; requestAnimationFrame(f); }})""")


def models(pw):
    print("[3D 차 모델]")
    b, page, errors = open_page(pw, {"width": 1280, "height": 800}, gfx={"mode": "high"})
    n = page.evaluate("__game.loadAll()")
    m = page.evaluate("__game.models()")
    check(n == 25, f"모델·소품 파일 25개 로드 ({n})")
    check(len(m["cars"]) == 12 and all(c["model"] and c["ready"] for c in m["cars"]), "차 12대 모두 모델 이름이 있고 로드됨")
    check(all(page.evaluate(f"__game.carKind('{c['id']}')") == "model" for c in DATA["cars"]), "12대 모두 3D 모델 차로 만들어짐")
    check(page.evaluate("__game.previewKind()") == "model", "타이틀 차가 3D 모델")
    p = page.evaluate("__game.paint('sedan')")
    check(p[0] >= 0, f"세단의 칠한 부분(팔레트 칸)을 찾음 {p}")
    page.evaluate("__game.menu()"); page.click("[data-act=garage]"); page.wait_for_timeout(600)
    page.screenshot(path=os.path.join(OUT, "차고_전설.png"))
    for cid, nm in [("c01", "일반"), ("r01", "희귀"), ("h03", "영웅")]:
        page.click(f"[data-act=sel][data-v={cid}]"); page.wait_for_timeout(500); page.screenshot(path=os.path.join(OUT, f"차고_{nm}.png"))
    check(page.evaluate("__game.previewKind()") == "model", "차고에서 바꾼 차도 3D 모델")
    # gacha reveal shows the model
    page.evaluate("__game.menu()"); page.click("[data-act=gacha]"); page.click("[data-act=pull][data-v='1']")
    page.wait_for_function("__game.reveal() && __game.reveal().burst", timeout=20000); page.wait_for_timeout(700)
    page.screenshot(path=os.path.join(OUT, "뽑기_등장.png"))
    check(page.evaluate("__game.state") == "reveal", "뽑기 연출 진행")
    check(not errors, f"콘솔 에러 없음 {errors[:3]}")
    b.close()
    # one model file missing: that car is the box car, everything else keeps working
    b, page, errors = open_page(pw, {"width": 1280, "height": 800}, gfx={"mode": "high"}, block="**/race-future.glb")
    page.evaluate("__game.loadAll()")
    check(page.evaluate("__game.carKind('l01')") == "box" and page.evaluate("__game.carKind('c01')") == "model", "race-future 파일 없음 → 그 차만 상자 차, 다른 차는 모델")
    check(page.evaluate("__game.state") == "title" and not [e for e in errors if "404" not in e and "Failed to load" not in e], f"실패해도 에러 화면 없이 타이틀 ({[e for e in errors if '404' not in e][:2]})")
    b.close()
    # loader script missing: all box cars, the game still plays
    b, page, errors = open_page(pw, {"width": 1280, "height": 800}, gfx={"mode": "low"}, block="**/GLTFLoader.js")
    check(page.evaluate("__game.carKind('c01')") == "box", "GLTFLoader 없음 → 상자 차")
    start(page, 0); page.keyboard.down("ArrowUp"); page.wait_for_timeout(1500); page.keyboard.up("ArrowUp")
    check(page.evaluate("__game.drive().s") > 5 and page.evaluate("__game.playerKind()") == "box", "로더 없이도 달림")
    b.close()


def quality(pw):
    print("[그래픽 품질 설정]")
    b, page, errors = open_page(pw, {"width": 844, "height": 390}, touch=True, gfx="{broken")
    g = page.evaluate("__game.gfx()")
    check(g["mode"] == "auto" and g["auto"] == "", "망가진 품질 저장 → 자동(아직 안 잼)")
    check(page.evaluate("[__game.autoPick(30), __game.autoPick(54.9), __game.autoPick(55), __game.autoPick(120)]") == ["low", "low", "high", "high"], "자동 판단: 55fps 미만이면 낮음")
    sv = page.evaluate(f"localStorage.getItem('{KEY}')")
    page.evaluate("__game.gfxJudge(31)")
    g = page.evaluate("__game.gfx()")
    check(g["auto"] == "low" and g["low"] and g["pr"] == 1, "느림(31fps, 모의) → 낮음 적용, 화질 배율 1")
    check(bool(page.evaluate("__game.toast()")), "낮음으로 바꿨다는 알림이 뜸")
    check(page.evaluate(f"localStorage.getItem('{KEY}')") == sv, "게임 저장(pokju-garage-v2)은 그대로")
    page.evaluate("__game.menu()"); page.click("[data-act=ctl]")
    check(page.is_visible("text=그래픽 품질") and page.is_visible("text=3D 차 모델: Kenney (CC0)"), "설정 화면에 그래픽 품질과 크레딧")
    page.click("[data-act=gfx][data-v=high]")
    check(json.loads(page.evaluate(f"localStorage.getItem('{GKEY}')"))["mode"] == "high", "높음 저장")
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    g = page.evaluate("__game.gfx()")
    check(g["mode"] == "high" and not g["low"] and g["pr"] == 2, f"새로고침 후 높음 복원 (배율 {g['pr']})")
    page.evaluate("__game.menu()"); page.click("[data-act=ctl]"); page.click("[data-act=gfx][data-v=low]")
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    check(page.evaluate("__game.gfx()")["low"], "낮음 저장·복원")
    page.evaluate("localStorage.setItem('pokju-gfx-v1', JSON.stringify({mode:'ultra', auto:'x'}))"); page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    check(page.evaluate("__game.gfx()")["mode"] == "auto", "모르는 값 → 자동")
    check(not errors, f"콘솔 에러 없음 {errors[:3]}")
    b.close()


def desert(pw):
    print("[사막 맵: 실제 입력으로 한 판]")
    global json_all
    b, page, errors = open_page(pw, {"width": 1280, "height": 800}, gfx={"mode": "high"})
    json_all = page.evaluate("__game.all()")
    page.evaluate("__game.loadAll()")
    i = stage_of("race")
    start(page, i)
    g = page.evaluate("__game.gfx()")
    check(g["desert"] and g["shadows"] and g["dust"] > 0 and g["props"] > 300, f"사막: 그림자·먼지·소품 ({g['props']}개)")
    check(all(k == "model" for k in page.evaluate("__game.racerKinds()")), "경쟁 차도 3D 모델")
    page.wait_for_timeout(2500)
    page.screenshot(path=os.path.join(OUT, "사막_주행_태블릿.png"))
    t0 = time.time(); held = None
    page.keyboard.down("ArrowUp")
    while page.evaluate("__game.state") == "play" and time.time() - t0 < 240:  # real keys: hold gas, steer to stay on the road
        x = page.evaluate("__game.drive().x"); want = "ArrowLeft" if x > 2 else "ArrowRight" if x < -2 else None
        if want != held:
            if held: page.keyboard.up(held)
            if want: page.keyboard.down(want)
            held = want
        page.wait_for_timeout(150)
    page.keyboard.up("ArrowUp")
    page.wait_for_function("__game.state === 'result'", timeout=30000)
    check(page.evaluate("__game.state") == "result", f"결승선까지 달려 결과 화면 ({time.time() - t0:.0f}초)")
    check(not errors, f"콘솔 에러 없음 {errors[:3]}")
    b.close()


def screens_perf(pw):
    print("[폰·태블릿 화면 + 성능]")
    for name, vp in [("폰", {"width": 844, "height": 390}), ("태블릿", {"width": 1280, "height": 800})]:
        res = {}
        for q in ("high", "low"):
            b, page, errors = open_page(pw, vp, touch=True, gfx={"mode": q})
            json_all_ = page.evaluate("__game.all()")
            page.evaluate("__game.loadAll()")
            i = next(k for k, s in enumerate(json_all_) if s["region"] == DESERT and s["type"] == "obs")
            start(page, i); page.wait_for_timeout(2500)
            ms = frame_ms(page); info = page.evaluate("__game.rinfo()")
            res[q] = (ms, info)
            check(page.evaluate("__game.colors()") > 8, f"{name} {q}: 3D 그림이 그려짐")
            page.screenshot(path=os.path.join(OUT, f"사막_{name}_{q}.png"))
            if q == "high" and name == "태블릿":
                page.evaluate("__game.hit(25)"); page.wait_for_timeout(200)
                check(page.evaluate("__game.bits()") > 0, "충돌하면 파편이 튐")
                page.screenshot(path=os.path.join(OUT, "충돌_파편.png"))
            check(not errors, f"{name} {q}: 콘솔 에러 없음 {errors[:3]}")
            b.close()
        for q, (ms, info) in res.items():
            print(f"       {name} {q}: 프레임 {ms:.1f}ms, 드로우콜 {info['calls']}, 삼각형 {info['tris']}")
        check(res["low"][1]["tris"] < res["high"][1]["tris"], f"{name}: 낮음이 삼각형 수가 적음")
        check(res["high"][1]["calls"] < 120, f"{name}: 드로우콜 120 미만 ({res['high'][1]['calls']})")


json_all = []
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    srv = server()
    try:
        with sync_playwright() as pw:
            models(pw); quality(pw); desert(pw); screens_perf(pw)
    finally:
        if srv: srv.terminate()
    print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED:\n  " + "\n  ".join(fails))
    sys.exit(1 if fails else 0)

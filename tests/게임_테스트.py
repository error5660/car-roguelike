"""폭주 차고 헤드리스 테스트: python tests/게임_테스트.py
휴대폰/태블릿/노트북 화면에서 게임을 켜고 각 화면을 찍어 확인합니다."""
import os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = r"C:\Users\error\AppData\Local\Temp\playwright-mcp\car-roguelike"
PORT = 8123
URL = f"http://localhost:{PORT}/index.html"
VIEWPORTS = {
    "phone": dict(viewport={"width": 844, "height": 390}, is_mobile=True, has_touch=True, device_scale_factor=2),
    "tablet": dict(viewport={"width": 1180, "height": 820}, is_mobile=True, has_touch=True),
    "laptop": dict(viewport={"width": 1366, "height": 768}),
}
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


def first_index(plan, kind):
    return next(i for i, t in enumerate(plan) if t == kind)


def drive(page, name, touch, secs, steer):
    """Hold accelerate/nitro and weave left/right for a few seconds."""
    if touch:
        for i in range(int(secs * 2)):
            btn = page.locator(f'#touch [data-k="{steer[i % len(steer)]}"]').bounding_box()
            page.mouse.move(btn["x"] + btn["width"] / 2, btn["y"] + btn["height"] / 2)
            page.mouse.down(); page.wait_for_timeout(500); page.mouse.up()
    else:
        page.keyboard.down("ArrowUp")
        for i in range(int(secs * 2)):
            k = {"left": "ArrowLeft", "right": "ArrowRight"}[steer[i % len(steer)]]
            page.keyboard.down(k)
            if i % 3 == 0: page.keyboard.down("Space")
            page.wait_for_timeout(500)
            page.keyboard.up(k); page.keyboard.up("Space")
        page.keyboard.up("ArrowUp")


def run(pw, name, opts):
    print(f"[{name}]")
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    b = pw.chromium.launch(channel="chrome", args=["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"])
    ctx = b.new_context(**opts)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    shot = lambda n: page.screenshot(path=os.path.join(d, n + ".png"))
    g = lambda js: page.evaluate("window.__game." + js)
    touch = opts.get("has_touch", False)

    page.goto(URL); page.evaluate("localStorage.clear()"); page.reload()
    page.wait_for_function("window.__game && window.__game.state === 'title'")
    page.wait_for_timeout(800)
    check(g("colors()") > 8, "canvas renders (title)")
    shot("01_title")

    page.click("text=차고로 가기")
    check(g("state") == "garage", "title -> garage")
    page.wait_for_timeout(400); shot("02_garage_upgrades")
    page.click('[data-act=tab][data-v=skin]'); page.wait_for_timeout(300); shot("03_garage_skins")
    page.click('[data-act=tab][data-v=equip]'); page.wait_for_timeout(300); shot("04_garage_equip")

    page.click("text=주행 시작")
    check(g("state") == "intro", "start run -> stage intro")
    plan = g("info()")["plan"]
    check(len(plan) == 15 and plan[4] == "boss" and plan[14] == "boss", "plan has 15 stages, bosses at 5/10/15")

    for kind in ("race", "obs"):
        g(f"jump({first_index(plan, kind)})")
        page.wait_for_timeout(300); shot(f"05_intro_{kind}")
        page.click("[data-act=go]"); page.wait_for_timeout(3200)
        s0 = g("info()")["s"]
        drive(page, name, touch, 4, ["left", "right", "right", "left"])
        info = g("info()")
        check(info["state"] in ("play", "over") and info["s"] > s0 + 40, f"{kind}: car moved {info['s'] - s0:.0f} units")
        check(g("colors()") > 8, f"canvas renders ({kind})")
        shot(f"06_play_{kind}")

    if name == "laptop":
        page.keyboard.press("Escape"); page.wait_for_timeout(300)
        check(g("info()")["paused"], "Esc pauses"); shot("07_pause")
        page.click("text=계속 달리기")

    g("clear()"); page.wait_for_timeout(300); shot("08_clear")
    page.click("text=강화 카드 고르기"); page.wait_for_timeout(500)
    check(g("state") == "cards", "clear -> card pick"); shot("09_cards")
    page.locator(".card").first.click()
    check(g("state") == "intro", "card pick -> next intro")

    g("jump(4)"); page.wait_for_timeout(300); shot("10_intro_boss")
    page.click("[data-act=go]"); page.wait_for_timeout(3200)
    drive(page, name, touch, 4, ["right", "left"])
    check(g("info()")["type"] == "boss", "boss stage loaded"); shot("11_play_boss")

    g("clear()")
    check(g("info()")["save"]["boss"][0], "boss clear saved")
    page.click("text=강화 카드 고르기"); page.locator(".card").first.click()
    g("fail()"); page.wait_for_timeout(300)
    check(g("state") == "over", "fail -> run over"); shot("12_run_over")
    parts = g("info()")["save"]["parts"]
    check(parts > 0, f"parts banked on run end ({parts})")
    page.click("text=차고로"); page.wait_for_timeout(300)
    check(g("state") == "garage", "run over -> garage"); shot("13_garage_after")
    page.click('[data-act=tab][data-v=skin]'); page.wait_for_timeout(300); shot("14_garage_skins_after")
    page.click('[data-act=tab][data-v=equip]'); page.wait_for_timeout(300); shot("15_garage_equip_after")

    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    check(g("info()")["save"]["parts"] == parts, "parts persist across reload")
    page.evaluate("localStorage.setItem('pokju-garage-v1', '{broken')"); page.reload()
    page.wait_for_function("window.__game && window.__game.state === 'title'")
    check(g("info()")["save"]["parts"] == 0, "corrupt save falls back to defaults")

    if name == "phone":  # held upright: rotate prompt covers the game and pauses it
        g("jump(0)"); page.click("[data-act=go]"); page.wait_for_timeout(500)
        page.set_viewport_size({"width": 390, "height": 844}); page.wait_for_timeout(400)
        check(page.is_visible("#rotate") and g("info()")["paused"], "portrait phone shows rotate prompt and pauses")
        shot("16_portrait_rotate")
        page.set_viewport_size({"width": 844, "height": 390}); page.wait_for_timeout(300)
        check(not page.is_visible("#rotate"), "rotate prompt hides in landscape")

    check(not errors, "no console errors" + ("" if not errors else f": {errors[:3]}"))
    b.close()


if __name__ == "__main__":
    srv = server()
    try:
        with sync_playwright() as pw:
            for n, o in VIEWPORTS.items():
                run(pw, n, o)
    finally:
        if srv: srv.terminate()
    print("\nFAILED: " + "; ".join(fails) if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)

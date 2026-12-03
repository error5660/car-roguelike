"""UI 개편 테스트: python tests/UI개편_테스트.py
1) 폰(844x390)·태블릿(1280x800)·노트북(1366x768)에서 주요 화면 13개를 찍고 글자 12px·터치 44px·가로 넘침·버튼끼리 겹침·화면 밖 잘림 검사
2) 결과 화면 표의 숫자(코인 올라가는 연출이 끝난 뒤)가 실제로 받은 코인과 같은지
3) 콘솔 오류 0
4) 그래픽 '낮음'이면 끝없이 도는 UI 애니메이션(반짝이·고리·빛줄기)이 하나도 없음
스크린샷: C:\\Users\\error\\AppData\\Local\\Temp\\playwright-mcp\\car-roguelike\\UI개편"""
import json, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = r"C:\Users\error\AppData\Local\Temp\playwright-mcp\car-roguelike\UI개편"
PORT = 8123
URL = f"http://localhost:{PORT}/index.html"
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
KEY = "pokju-garage-v2"
VIEWPORTS = {
    "phone": dict(viewport={"width": 844, "height": 390}, is_mobile=True, has_touch=True, device_scale_factor=2),
    "tablet": dict(viewport={"width": 1280, "height": 800}, is_mobile=True, has_touch=True),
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


# small text / small touch targets / sideways overflow (same rules as 게임_테스트) + buttons overlapping each other or cut off at the screen edge
PROBLEMS = """() => {
  const bad = [], vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden' && !el.closest('[hidden]'); };
  const btns = [...document.querySelectorAll('#screen button, #screen input, #skill, #touch button, #pauseBtn')].filter(vis);
  for (const el of btns) if (el.getBoundingClientRect().height < 43.5) bad.push('작은 터치: ' + el.textContent.trim().slice(0, 16));
  for (const el of document.querySelectorAll('#screen *, #hud *, #skill *, #touch *')) if (vis(el) && [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 12) bad.push('작은 글자: ' + el.textContent.trim().slice(0, 16));
  if (document.documentElement.scrollWidth > innerWidth + 1) bad.push('가로로 넘침');
  const s = document.querySelector('#screen'); if (s.scrollWidth > s.clientWidth + 1) bad.push('화면 가로로 넘침 ' + s.scrollWidth);
  // the part of a button actually on screen: cut by any scrolling box it sits in (a tile scrolled under the sheet's edge is hidden, not overlapping)
  const box = el => { let r = el.getBoundingClientRect(), x0 = r.left, y0 = r.top, x1 = r.right, y1 = r.bottom;
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) if (/auto|hidden|scroll/.test(getComputedStyle(p).overflow)) { const c = p.getBoundingClientRect(); x0 = Math.max(x0, c.left); y0 = Math.max(y0, c.top); x1 = Math.min(x1, c.right); y1 = Math.min(y1, c.bottom); }
    return { left: x0, top: y0, right: x1, bottom: y1 }; };
  for (let i = 0; i < btns.length; i++) {
    const a = box(btns[i]), raw = btns[i].getBoundingClientRect();
    if (raw.left < -1 || raw.right > innerWidth + 1) bad.push('화면 밖으로 잘림: ' + btns[i].textContent.trim().slice(0, 12));
    for (let j = i + 1; j < btns.length; j++) {
      if (btns[i].closest('#touch, #skill') && btns[j].closest('#touch, #skill')) continue; // touch layout is checked by C개편_테스트
      const b = box(btns[j]), w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (w > 4 && h > 4) bad.push('버튼 겹침: ' + btns[i].textContent.trim().slice(0, 10) + ' / ' + btns[j].textContent.trim().slice(0, 10));
    }
  }
  return bad;
}"""
# HUD pieces must not sit under the on-screen driving buttons
HUD_HIT = """() => { const r = s => [...document.querySelectorAll(s)].map(e => e.getBoundingClientRect()).filter(b => b.width && b.height);
  const hud = r('#hud .hl, #hud .hc, #goal, #pauseBtn'), btn = r('#touch button, #skill');
  return hud.some(a => btn.some(b => Math.min(a.right, b.right) > Math.max(a.left, b.left) && Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top))); }"""
LOOPS = "document.getAnimations().filter(a => a.playState === 'running' && a.effect && a.effect.getComputedTiming().iterations === Infinity).length"


def open_page(pw, opts, gfx=None):
    b = pw.chromium.launch(channel="chrome", args=ARGS)
    page = b.new_context(**opts).new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL); page.wait_for_function("window.__game && __game.state === 'title'")
    cars = page.evaluate("__game.cars()")
    save = {"coins": 5000, "cars": [{"id": c, "lv": 3, "star": 2, "shards": 1} for c in cars[:7]], "sel": cars[0], "stars": {"0-0": 3, "0-1": 2, "0-2": 1}}
    page.evaluate("([k, s, g]) => { localStorage.clear(); localStorage.setItem(k, JSON.stringify(s)); if (g) localStorage.setItem('pokju-gfx-v1', JSON.stringify(g)); }", [KEY, save, gfx])
    page.reload(); page.wait_for_function("__game.state === 'title'")
    return b, page, errors


def finish_stage(page, i):
    page.evaluate(f"__game.intro({i})"); page.click("[data-act=go]")
    page.wait_for_timeout(3600)  # countdown
    page.evaluate("__game.finish()"); page.wait_for_function("__game.state === 'result'", timeout=15000)


def screens(pw, name, opts):
    print(f"[화면 {name}]")
    b, page, errors = open_page(pw, opts)
    touch = opts.get("has_touch", False)

    def shot(n, what):
        page.wait_for_timeout(800)
        page.screenshot(path=os.path.join(OUT, f"{name}_{n}.png"))
        probs = page.evaluate(PROBLEMS)
        check(not probs, f"{what}: 글자·터치 크기, 넘침, 겹침, 잘림 없음" + ("" if not probs else f" {probs[:4]}"))

    shot("01_타이틀", "타이틀")
    page.click("text=시작하기"); shot("02_메뉴", "메뉴")
    page.click("[data-act=map]"); shot("03_지도", "지도")
    check(page.locator(".node .stars").count() >= 3 and page.locator(".node.boss .crw").count() == 1, "지도: 구간마다 별, 보스 구간에 왕관")
    page.click("[data-act=menu]"); page.click("[data-act=garage]"); shot("04_차고", "차고")
    check(page.locator(".cstats i").count() == 6, "차고: 능력치 막대 6개")
    page.click("[data-act=menu]"); page.click("[data-act=gacha]"); shot("05_뽑기", "뽑기")
    page.click('[data-act=pull][data-v="10"]'); page.wait_for_timeout(300); page.click("[data-act=gskip]"); page.wait_for_timeout(900); shot("06_뽑기요약", "뽑기 요약")
    page.click("text=◀ 뽑기"); page.click("[data-act=menu]"); page.click("[data-act=dex]"); shot("07_도감", "도감")
    page.evaluate("__game.intro(3)"); shot("08_구간소개", "구간 소개")
    page.click("[data-act=go]"); page.wait_for_timeout(4000); shot("09_주행HUD", "주행 HUD")
    if touch:
        check(not page.evaluate(HUD_HIT), "HUD가 터치 버튼과 겹치지 않음")
    page.click("#pauseBtn"); shot("10_일시정지", "일시정지")
    page.click("[data-act=ctl]"); shot("11_설정", "설정")
    page.click("[data-act=ctlback]"); page.click("[data-act=quit]"); page.wait_for_function("__game.state === 'result'")
    check(page.locator(".res.fail").count() == 1 and "실패" in page.inner_text("#screen"), "포기하면 '실패' 결과 카드")
    shot("13_결과_실패", "결과(실패)")

    # result table = coins actually paid (G.last.coins, and the saved coin count)
    c0 = page.evaluate("__game.info().save.coins")
    finish_stage(page, 3)
    page.wait_for_timeout(2200)  # stars pop, coins roll up
    shot("12_결과_성공", "결과(성공)")
    L = page.evaluate("__game.last()"); C = L["coins"]
    rows = page.evaluate("Object.fromEntries([...document.querySelectorAll('.rrow')].map(r => [r.dataset.k, r.querySelector('b').textContent.trim()]))")
    want = {"주운 코인": C["road"], "처음 깬 보너스": C["first"], "다시 깬 보상": C["replay"], "새 별 보너스": C["starB"], f"등급 {L['grade']} 보너스": C["gradeB"]}
    want = {k: str(v) for k, v in want.items() if v}
    got = {k: v for k, v in rows.items() if k not in ("순위", "남은 시간", "합계")}
    check(got == want and rows.get("합계") == str(C["total"]), f"결과 표 숫자 = 실제 보상 {got} 합계 {rows.get('합계')}")
    check(page.evaluate("__game.info().save.coins") - c0 == C["total"], f"합계만큼 코인이 늘어남 (+{C['total']})")
    check(page.locator(".rstars .s-on").count() == L["stars"] and page.locator(".grade").inner_text() == L["grade"], f"별 {L['stars']}개·등급 {L['grade']} 표시")
    check(not errors, "콘솔 오류 없음" + ("" if not errors else f": {errors[:3]}"))
    b.close()


def low_gfx(pw):
    print("[그래픽 낮음: 끝없는 애니메이션 없음]")
    lap = VIEWPORTS["laptop"]
    for mode, want_loops in (("high", True), ("low", False)):
        b, page, errors = open_page(pw, lap, {"mode": mode, "auto": ""})
        page.click("text=시작하기"); page.click("[data-act=map]"); page.wait_for_timeout(500)
        n_map = page.evaluate(LOOPS)
        page.click("[data-act=menu]"); page.click("[data-act=gacha]")
        page.evaluate("() => { const s = JSON.parse(localStorage.getItem('pokju-garage-v2')); s.gacha = { total: 0, pity: 29 }; localStorage.setItem('pokju-garage-v2', JSON.stringify(s)); }")
        page.reload(); page.wait_for_function("__game.state === 'title'"); page.click("text=시작하기"); page.click("[data-act=gacha]")
        page.click('[data-act=pull][data-v="10"]'); page.wait_for_timeout(300); page.click("[data-act=gskip]"); page.wait_for_timeout(1200)
        n_pull = page.evaluate(LOOPS)
        finish_stage(page, 3); page.wait_for_timeout(1500)
        n_res = page.evaluate(LOOPS)
        print(f"       {mode}: 지도 {n_map}, 뽑기 요약 {n_pull}, 결과 {n_res}")
        if want_loops:
            check(n_map > 0 and n_res > 0, "높음: 다음 구간 고리·반짝이가 움직임")
        else:
            check(n_map == 0 and n_pull == 0 and n_res == 0, "낮음: 지도·뽑기 요약·결과에서 무한 애니메이션 0개")
            check(page.evaluate("document.body.classList.contains('lowfx')"), "낮음: body에 lowfx 표시")
        check(not errors, f"콘솔 오류 없음 ({mode})" + ("" if not errors else f": {errors[:3]}"))
        b.close()


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    srv = server()
    try:
        with sync_playwright() as pw:
            for n, o in VIEWPORTS.items():
                screens(pw, n, o)
            low_gfx(pw)
    finally:
        if srv: srv.terminate()
    print("\nFAILED: " + "; ".join(fails) if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)

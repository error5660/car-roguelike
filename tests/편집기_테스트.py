"""편집기 테스트: python tests/편집기_테스트.py
1) 태블릿·노트북·세로 폰에서 편집기 탭마다 화면을 찍고 글자 크기·터치 영역·가로 넘침을 확인
2) 차 고치기·추가 → 미리보기 게임(능력치·도감)에 반영 / 뽑기 확률 검사 / 새 지역·보스 → 미리보기에서 실제로 달려보기 / mp3 올리기 → 게임에서 재생
3) 게시: GitHub API를 가짜 서버로 가로채서 요청 순서·내용, 실패 때 아무것도 안 바뀌는지, 충돌 경고, 되돌리기 확인
실제 GitHub에는 아무것도 보내지 않습니다."""
import base64, json, os, re, socket, struct, subprocess, sys, tempfile, time
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = r"C:\Users\error\AppData\Local\Temp\playwright-mcp\car-roguelike\editor"
PORT = 8123
BASE = f"http://localhost:{PORT}"
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
VIEWPORTS = {
    "tablet": dict(viewport={"width": 1280, "height": 800}, is_mobile=True, has_touch=True),
    "laptop": dict(viewport={"width": 1366, "height": 768}),
    "phone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2),
}
TABS = ["region", "car", "gacha", "price", "map", "music", "publish"]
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


def make_mp3():
    """About 5 seconds of silent MPEG-1 Layer III frames, saved under a Korean file name."""
    path = os.path.join(tempfile.mkdtemp(), "테스트 음악.mp3")
    frame = struct.pack(">I", 0xFFFB9004) + bytes(413)  # 128 kbps, 44.1 kHz, 417-byte frames
    open(path, "wb").write(frame * 200)
    return path


def open_editor(page):
    page.goto(BASE + "/editor/")
    page.wait_for_selector("#view .card, #view .cgrid")


def layout_problems(page):
    return page.evaluate("""() => {
      const bad = [], vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; };
      for (const el of document.querySelectorAll('button, select, a.btn, input:not([type=hidden])')) if (vis(el) && el.getBoundingClientRect().height < 43.5) bad.push('작은 터치: ' + (el.textContent || el.dataset.p || el.type).trim().slice(0, 20));
      for (const el of document.querySelectorAll('body *')) if (vis(el) && el.childNodes.length && [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 12) bad.push('작은 글자: ' + el.textContent.trim().slice(0, 20));
      if (document.documentElement.scrollWidth > innerWidth + 1) bad.push('가로로 넘침 ' + document.documentElement.scrollWidth);
      if (/[{}]\\s*"|"\\s*:/.test(document.body.innerText)) bad.push('코드/JSON 같은 글이 보임');
      return bad;
    }""")


def screenshots(pw, name, opts):
    print(f"[화면 {name}]")
    d = os.path.join(OUT, name); os.makedirs(d, exist_ok=True)
    b = pw.chromium.launch(channel="chrome", args=ARGS)
    page = b.new_context(**opts).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    open_editor(page)
    for i, t in enumerate(TABS):
        page.click(f'[data-a=tab][data-p="{t}"]'); page.wait_for_timeout(250)
        page.screenshot(path=os.path.join(d, f"{i + 1:02d}_{t}.png"), full_page=(name != "phone"))
        probs = layout_problems(page)
        check(not probs, f"{t} 탭: 글자 12px 이상·터치 44px 이상·가로 넘침 없음" + ("" if not probs else f" {probs[:4]}"))
    page.click('[data-a=tab][data-p="car"]'); page.click('.gcard[data-p="cars.0"]'); page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(d, "08_car_edit.png"))
    probs = layout_problems(page)
    check(not probs, "차 편집 창 레이아웃" + ("" if not probs else f" {probs[:4]}"))
    check(not errors, "편집기 오류 없음" + ("" if not errors else f": {errors[:2]}"))
    b.close()


def draft(page):
    return page.evaluate("JSON.parse(localStorage.getItem('car-editor-draft'))")


def open_preview(page, ctx):
    with ctx.expect_page() as pi:
        page.click("[data-a=preview]")
    g = pi.value
    g.wait_for_function("window.__game && window.__game.state === 'title'", timeout=20000)
    return g


class FakeGitHub:
    """Pretends to be api.github.com for the editor; records every call."""

    def __init__(self, text):
        self.ref, self.text, self.files, self.calls, self.blobs, self.fail_patch, self.n = "c1", text, set(), [], {}, False, 0
        self.pending = None

    def handle(self, route):
        req = route.request
        u = urlparse(req.url)
        path = u.path.replace("/repos/error5660/car-roguelike", "")
        q = parse_qs(u.query)
        body = json.loads(req.post_data) if req.post_data else None
        self.calls.append((req.method, path, body, req.headers.get("authorization")))
        ok = lambda data, status=200: route.fulfill(status=status, content_type="application/json", body=json.dumps(data))
        if req.method == "GET" and path == "":
            return ok({"full_name": "error5660/car-roguelike"})
        if req.method == "GET" and path == "/git/ref/heads/main":
            return ok({"object": {"sha": self.ref}})
        if req.method == "GET" and path.startswith("/git/commits/"):
            return ok({"sha": path.split("/")[-1], "tree": {"sha": "tree-" + path.split("/")[-1]}})
        if req.method == "GET" and path == "/contents/data/game.json":
            ref = q.get("ref", [""])[0]
            text = self.old if ref == "old1" else self.text
            return ok({"content": base64.b64encode(text.encode()).decode(), "sha": "x"})
        if req.method == "GET" and path == "/contents/audio":
            return ok([{"path": f} for f in sorted(self.files)]) if self.files else ok({"message": "Not Found"}, 404)
        if req.method == "GET" and path == "/commits":
            return ok([{"sha": self.ref, "commit": {"message": "지금 버전", "author": {"date": "2026-12-03T01:00:00Z"}}},
                       {"sha": "old1", "commit": {"message": "예전 버전\n\n자세히", "author": {"date": "2026-12-01T01:00:00Z"}}}])
        if req.method == "POST" and path == "/git/blobs":
            self.n += 1; sha = f"blob{self.n}"; self.blobs[sha] = base64.b64decode(body["content"]); return ok({"sha": sha}, 201)
        if req.method == "POST" and path == "/git/trees":
            self.n += 1; self.tree = body; return ok({"sha": f"tree{self.n}"}, 201)
        if req.method == "POST" and path == "/git/commits":
            self.n += 1; self.commit = body; return ok({"sha": f"c{self.n}"}, 201)
        if req.method == "PATCH" and path == "/git/refs/heads/main":
            if self.fail_patch:
                return ok({"message": "Update is not a fast forward"}, 422)
            self.ref = body["sha"]
            for e in self.tree["tree"]:
                if e["path"] == "data/game.json": self.text = self.blobs[e["sha"]].decode()
                elif e["sha"] is None: self.files.discard(e["path"])
                else: self.files.add(e["path"])
            return ok({"object": {"sha": self.ref}})
        return ok({"message": "unexpected"}, 500)


def flows(pw):
    print("[편집 → 미리보기 → 게시 흐름 (태블릿 1280x800)]")
    d = os.path.join(OUT, "flows"); os.makedirs(d, exist_ok=True)
    b = pw.chromium.launch(channel="chrome", args=ARGS)
    ctx = b.new_context(**VIEWPORTS["tablet"])
    page = ctx.new_page()
    errors, leaks = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    ctx.on("request", lambda r: leaks.append(r.url) if r.headers.get("authorization") and urlparse(r.url).hostname != "api.github.com" else None)
    base_text = open(os.path.join(ROOT, "data", "game.json"), encoding="utf-8").read()
    first_name = json.loads(base_text)["cars"][0]["nm"]  # names come from game.json (the editor may have renamed cars)
    gh = FakeGitHub(base_text); gh.old = base_text
    gh.files = {t["file"] for t in json.loads(base_text)["music"]["tracks"]}  # songs already published live in the repo
    ctx.route("https://api.github.com/**", gh.handle)
    open_editor(page)

    # 1) car name + speed -> preview; new car -> preview dex
    page.click('[data-a=tab][data-p="car"]'); page.click('.gcard[data-p="cars.0"]')
    page.fill('input[data-p="cars.0.nm"]', "번개 카")
    page.fill('input[type=number][data-p="cars.0.st.spd"]', "200")
    page.select_option('select[data-p="cars.0.skill.type"]', "magnet")
    check(page.is_visible('input[type=number][data-p="cars.0.skill.heal"]') and draft(page)["cars"][0]["skill"]["pow"] == 5, "스킬 종류를 바꾸면 그 스킬의 칸이 나옴")
    page.select_option('select[data-p="cars.0.skill.type"]', "boost")
    page.click("[data-a=close]")
    check("번개 카" in page.inner_text(".cgrid"), "차 목록에 새 이름이 보임")
    check("바뀐 항목" in page.inner_text("#chg"), "바뀐 항목 수 표시: " + page.inner_text("#chg"))
    page.click('[data-a=add][data-p="cars"]')
    page.fill('input[data-p="cars.12.nm"]', "테스트 카"); page.select_option('select[data-p="cars.12.rar"]', "3")
    page.screenshot(path=os.path.join(d, "01_car_edited.png"))
    page.click("[data-a=close]")
    g = open_preview(page, ctx)
    check(abs(g.evaluate("__game.stats().top") - 50) < 1e-9, "미리보기 게임에서 바뀐 속도(200km/h)가 적용")
    check(g.is_visible("#draftTag"), "미리보기 표시가 보임")
    g.click("text=시작하기"); g.click("[data-act=dex]")
    check(g.locator("#dex .tile").count() == 13 and "(1/13)" in g.inner_text(".chip"), "새로 추가한 차가 미리보기 도감에 나타남 (13대)")
    g.screenshot(path=os.path.join(d, "01b_preview_dex.png"))
    g.close()
    live = ctx.new_page(); live.goto(BASE + "/index.html"); live.wait_for_function("window.__game && window.__game.state === 'title'")
    check(abs(live.evaluate("__game.stats().top") - 34) < 1e-9 and len(live.evaluate("__game.cars()")) == 12, "게시 전에는 진짜 게임이 그대로")
    live.close()

    # undo / redo
    while page.is_enabled("#undo"): page.click("#undo")
    check(draft(page)["cars"][0]["nm"] == first_name and len(draft(page)["cars"]) == 12 and page.inner_text("#chg") == "변경 없음", "실행 취소로 처음 상태로 돌아감")
    while page.is_enabled("#redo"): page.click("#redo")
    check(draft(page)["cars"][0]["nm"] == "번개 카" and draft(page)["cars"][12]["nm"] == "테스트 카", "다시 실행으로 되살아남")

    # gacha rates must add up to 100
    page.click('[data-a=tab][data-p="gacha"]')
    page.fill('input[type=number][data-p="economy.rates.0"]', "50")
    page.click('[data-a=tab][data-p="publish"]')
    check("더하면 100" in page.inner_text("#view"), "확률 합이 100이 아니면 오류")
    page.click('[data-a=tab][data-p="gacha"]'); page.fill('input[type=number][data-p="economy.rates.0"]', "60")
    page.screenshot(path=os.path.join(d, "01c_gacha_tab.png"), full_page=True)

    # 2) new region + boss, custom map -> playable in preview
    page.click('[data-a=tab][data-p="region"]'); page.click('[data-a=add][data-p="regions"]')
    page.fill('input[data-p="regions.3.name"]', "화산")
    page.fill('input[data-p="regions.3.boss.name"]', "용암 트럭")
    page.select_option('select[data-p="regions.3.scenery"]', "desert")
    page.locator('input[data-p="regions.3.sky"]').evaluate("(el) => { el.value = '#ff9a6b'; el.dispatchEvent(new Event('input', { bubbles: true })); }")
    page.screenshot(path=os.path.join(d, "02_new_region.png"), full_page=True)
    page.click('[data-a=tab][data-p="map"]'); page.click('[data-a=mode][data-p="regions.3"][data-v="custom"]')
    page.select_option('select[data-p="regions.3.map.stages.0.type"]', "obs")
    page.fill('input[type=number][data-p="regions.3.map.stages.0.w.rock"]', "4")
    page.screenshot(path=os.path.join(d, "03_custom_map.png"), full_page=True)
    g = open_preview(page, ctx)
    check(g.evaluate("__game.regions()")[-1] == "화산", "미리보기 게임에 새 지역이 있음")
    al = g.evaluate("__game.all()")
    check(len(al) == 20 and [s["region"] for s in al[15:]] == [3] * 5 and [s["type"] for s in al[15:]] == ["obs", "obs", "race", "obs", "boss"], f"새 지역이 구간 5개로 들어감 {[s['type'] for s in al[15:]]}")
    g.evaluate("ids => { const s = JSON.parse(localStorage.getItem('pokju-garage-draft') || '{}'); s.stars = Object.fromEntries(ids.map(i => [i, 1])); localStorage.setItem('pokju-garage-draft', JSON.stringify(s)); }", [s["id"] for s in al[:19]])
    g.reload(); g.wait_for_function("window.__game && window.__game.state === 'title'")
    g.evaluate("__game.intro(15)"); g.wait_for_timeout(300)
    check("4-1" in g.inner_text("#screen"), "새 지역 첫 구간 소개 화면(4-1)")
    g.click("[data-act=go]"); g.wait_for_timeout(3300)
    s0 = g.evaluate("__game.info().s"); g.keyboard.down("ArrowUp"); g.wait_for_timeout(2500); g.keyboard.up("ArrowUp")
    i2 = g.evaluate("__game.info()")
    check(i2["region"] == 3 and i2["s"] > s0 + 30 and g.evaluate("__game.colors()") > 8, f"새 지역에서 실제로 달림 ({i2['s'] - s0:.0f})")
    g.screenshot(path=os.path.join(d, "04_new_region_play.png"))
    g.evaluate("__game.intro(19)"); g.wait_for_timeout(300)
    check("용암 트럭" in g.inner_text("#screen"), "새 보스 이름이 보스전 소개에 나옴")
    g.click("[data-act=go]"); g.wait_for_timeout(3300)
    check(g.evaluate("__game.info().type") == "boss", "새 보스전 시작")
    g.screenshot(path=os.path.join(d, "05_new_boss_play.png"))
    g.close()

    # 3) mp3 upload -> assign -> plays in preview game
    page.click('[data-a=tab][data-p="music"]')
    n0 = page.locator(".track").count()  # the game may already have published songs; the new one is added last
    page.set_input_files("#file", make_mp3())
    page.wait_for_function(f"document.querySelectorAll('.track').length > {n0}")
    t = draft(page)["music"]["tracks"][-1]
    check(re.fullmatch(r"audio/[a-z0-9-]+\.mp3", t["file"]) is not None and t["name"] == "테스트 음악", f"한글 파일명은 안전한 이름으로, 화면엔 한국어 이름 ({t['file']})")
    check(t["dur"] >= 4 and "0:05" in page.locator(".track").last.inner_text(), "길이·용량 표시: " + page.locator(".track small").last.inner_text())
    for sel in ("music.title", "music.garage", "regions.0.music.normal"):
        page.select_option(f'select[data-p="{sel}"]', t["file"])
    page.click('.track [data-a=play]'); page.wait_for_timeout(800)
    check(page.inner_text('.track [data-a=play]') == "■", "미리듣기 버튼이 재생 중 표시로 바뀜")
    page.screenshot(path=os.path.join(d, "06_music.png"), full_page=True)
    page.click('.track [data-a=play]')
    g = open_preview(page, ctx)
    check(g.is_visible(".vol"), "음악이 있으면 타이틀에 음량 조절이 보임")
    g.mouse.click(5, 5); g.wait_for_timeout(1800)
    a = g.evaluate("__game.audio()")
    check(a is not None and not a["paused"] and a["time"] > 0.3 and a["src"] == t["file"], f"게임에서 타이틀 음악이 재생됨 {a}")
    g.click("[data-act=mute]"); g.wait_for_timeout(200)
    check(g.evaluate("JSON.parse(localStorage.getItem('pokju-garage-draft')).audio.muted") is True, "음소거가 저장됨")
    g.click("[data-act=mute]")
    g.close()

    # 4) validation blocks publishing
    page.click('[data-a=tab][data-p="car"]'); page.click('.gcard[data-p="cars.1"]')
    page.fill('input[data-p="cars.1.nm"]', ""); page.click("[data-a=close]")
    page.click('[data-a=tab][data-p="publish"]')
    check("이름이 비어 있어요" in page.inner_text("#view"), "빈 이름이 오류로 보임")
    page.evaluate("localStorage.setItem('car-editor-token', 'test-token-not-real')"); page.click('[data-a=tab][data-p="publish"]')
    check(page.is_disabled("[data-a=publish]"), "오류가 있으면 게시 버튼이 잠김")
    page.screenshot(path=os.path.join(d, "07_validation.png"), full_page=True)
    page.click('[data-a=tab][data-p="car"]'); page.click('.gcard[data-p="cars.1"]')
    page.fill('input[data-p="cars.1.nm"]', "파란 파도"); page.click("[data-a=close]")

    # 5) publish against the fake GitHub
    page.click('[data-a=tab][data-p="publish"]')
    page.click("[data-a=checktoken]"); page.wait_for_timeout(300)
    check("연결됐어요" in page.inner_text("#toast"), "토큰 확인")
    gh.fail_patch = True; gh.calls.clear()
    page.click("[data-a=publish]"); page.wait_for_selector("#ask:not([hidden]) #aok")
    summary = page.inner_text("#abody")
    check("차량" in summary and "지역" in summary and "음악 올리기: 테스트 음악" in summary, "게시 전 확인창에 변경 요약")
    page.screenshot(path=os.path.join(d, "08_publish_confirm.png"))
    page.click("#aok"); page.wait_for_selector("#attl:has-text('게시하지 못했어요')", timeout=15000)
    order = [(m, p) for m, p, _, _ in gh.calls]
    want = [("GET", "/git/ref/heads/main"), ("GET", "/git/commits/c1"), ("GET", "/contents/data/game.json"), ("GET", "/contents/audio"),
            ("POST", "/git/blobs"), ("POST", "/git/blobs"), ("POST", "/git/trees"), ("POST", "/git/commits"), ("PATCH", "/git/refs/heads/main")]
    check(order == want, f"요청 순서 blob→tree→commit→ref {order}")
    pushed = json.loads(gh.blobs["blob1"].decode())
    check(pushed["cars"][0]["nm"] == "번개 카" and pushed["regions"][3]["name"] == "화산", "올린 game.json 내용이 초안과 같음")
    check(gh.blobs["blob2"][:4] == struct.pack(">I", 0xFFFB9004), "mp3 파일 내용이 그대로 올라감")
    paths = sorted(e["path"] for e in gh.tree["tree"])
    check(paths == sorted(["data/game.json", t["file"]]) and gh.tree["base_tree"] == "tree-c1", f"한 커밋에 바뀐 파일만 {paths}")
    check(gh.commit["parents"] == ["c1"] and gh.commit["message"].rstrip().endswith("Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"), "커밋: 부모 1개, 한국어 메시지 + Co-Authored-By 줄")
    check(gh.ref == "c1" and gh.text == base_text, "마지막 단계 실패 → 저장소는 그대로 (반쯤 올라간 것 없음)")
    check("바뀐 항목" in page.inner_text("#chg"), "실패해도 초안이 그대로 남음")
    page.screenshot(path=os.path.join(d, "09_publish_failed.png"))
    page.click("#ano")
    check(all(h == "Bearer test-token-not-real" for _, _, _, h in gh.calls), "모든 GitHub 요청에 토큰 사용")

    gh.fail_patch = False; gh.calls.clear()
    page.click("[data-a=publish]"); page.click("#aok")
    page.wait_for_selector("#attl:has-text('게시했어요')", timeout=15000)
    check(gh.ref != "c1" and json.loads(gh.text)["cars"][0]["nm"] == "번개 카" and t["file"] in gh.files, "게시 성공 → 가짜 저장소에 반영")
    page.screenshot(path=os.path.join(d, "10_published.png"))
    page.click("#ano")
    check(page.inner_text("#chg") == "변경 없음", "게시 후 변경 없음 표시")

    # conflict: someone else published meanwhile
    page.click('[data-a=tab][data-p="car"]'); page.click('.gcard[data-p="cars.2"]')
    page.fill('input[data-p="cars.2.nm"]', "끈끈 버기"); page.click("[data-a=close]")
    page.click('[data-a=tab][data-p="publish"]')
    gh.text = gh.text.replace(json.loads(base_text)["cars"][2]["nm"], "다른 기기 수정"); gh.calls.clear()
    page.click("[data-a=publish]"); page.click("#aok")
    page.wait_for_selector("#attl:has-text('다른 곳에서 먼저 바뀌었어요')", timeout=15000)
    page.screenshot(path=os.path.join(d, "11_conflict.png"))
    page.click("#ano"); page.wait_for_timeout(300)
    check(not any(m == "POST" for m, *_ in gh.calls), "충돌을 알리고 취소하면 아무것도 올리지 않음")

    # restore an older version (new commit)
    page.click("[data-a=history]"); page.wait_for_selector(".hist")
    check("예전 버전" in page.inner_text(".hist"), "최근 게시 기록 목록")
    gh.calls.clear()
    page.click('[data-a=restore][data-p="1"]'); page.wait_for_selector("#attl:has-text('되돌릴까요')")
    page.screenshot(path=os.path.join(d, "12_restore_confirm.png"))
    page.click("#aok"); page.wait_for_selector("#attl:has-text('게시했어요')", timeout=15000)
    check(gh.text == base_text and gh.calls[-1][0] == "PATCH", "되돌리기가 새 커밋으로 올라감")
    page.click("#ano")
    check(draft(page)["cars"][0]["nm"] == first_name, "되돌린 뒤 편집기도 그 버전으로")
    page.screenshot(path=os.path.join(d, "13_after_restore.png"), full_page=True)

    check(not leaks, "토큰이 api.github.com 밖으로 나가지 않음" + ("" if not leaks else f" {leaks[:2]}"))
    check(not errors, "편집기 오류 없음" + ("" if not errors else f": {errors[:2]}"))
    b.close()


if __name__ == "__main__":
    srv = server()
    try:
        with sync_playwright() as pw:
            for n, o in VIEWPORTS.items():
                screenshots(pw, n, o)
            flows(pw)
    finally:
        if srv: srv.terminate()
    print("\nFAILED: " + "; ".join(fails) if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)
